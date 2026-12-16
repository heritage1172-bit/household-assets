import time
import logging
import pandas as pd
from datetime import timedelta, datetime
import os
import sys
import tushare as ts
import akshare as ak
from sqlalchemy import create_engine, text
from concurrent.futures import ThreadPoolExecutor, as_completed

# 配置日志：仅在终端显示，时间精确到秒，不写入文件
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',  # 时间格式精确到秒
    handlers=[
        logging.StreamHandler()  # 仅保留终端输出，移除文件写入
    ]
)

# 配置参数
CONFIG = {
    'tushare': {
        'sleep_time': 0.75,  # 普通接口的等待时间
        'us_hk_sleep_time': 10,  # 美股港股接口的等待时间（10秒）
        'us_sleep_time': 3,  # 美股akshare调用后的等待时间（秒）
        'batch_size': 1000,
        'max_retries': 3,  # 普通接口的重试次数
        'retry_delay': 5,  # 普通接口的重试延迟
        'circuit_breaker_threshold': 3,  # 同类接口连续失败N次后跳过
    },
    'special_category_defaults': {
        '投顾': 1.0,
        '理财': 1.0,
        'P2P': 1.0,
        '借贷': 1.0,
        '港股基金': 1.0,
        '美股基金': 1.0,
    },
    'initial_start_date': '2000-01-01'
}

# Tushare token 从环境变量读取，必须设置
TUSHARE_TOKEN = os.environ.get('TUSHARE_API_TOKEN')
if not TUSHARE_TOKEN:
    logging.error("TUSHARE_API_TOKEN 环境变量未设置，程序退出")
    sys.exit(1)

# 市场接口配置映射
MARKET_INTERFACE_MAP = {
    '基金': {
        'api': 'fund_nav',
        'date_field': 'nav_date',
        'value_field': 'unit_nav',
        'extra_processing': lambda df: df.sort_values(by='update_flag', ascending=False)
        .drop_duplicates(subset=['nav_date'], keep='first')
    },
    'ETF': {
        'api': 'fund_daily',
        'date_field': 'trade_date',
        'value_field': 'close'
    },
    '股票': {
        'api': 'daily',
        'date_field': 'trade_date',
        'value_field': 'close'
    },
    '可转债': {
        'api': 'cb_daily',
        'date_field': 'trade_date',
        'value_field': 'close'
    },
    '美股': {
        'api': 'us_daily',
        'date_field': 'trade_date',
        'value_field': 'close',
        'rate_limited': True,  # 标记为有频率限制的接口
        'use_akshare': True    # 使用akshare接口
    },
    '港股': {
        'api': 'hk_daily',
        'date_field': 'trade_date',
        'value_field': 'close',
        'rate_limited': True,  # 标记为有频率限制的接口
        'use_akshare': True    # 使用akshare接口
    },
    '汇率': {
        'api': 'fx_daily',
        'date_field': 'trade_date',
        'value_field': 'ask_close'
    },
    '黄金': {
        'api': 'sge_daily',
        'date_field': 'trade_date',
        'value_field': 'close'
    }
}

# 特殊处理的资产类别
SPECIAL_CATEGORIES = ['投顾', '理财', 'P2P', '借贷', '港股基金', '美股基金']

# 记录程序开始时间
start_time = time.time()
logging.info("---净值同步程序开始运行---")

# 全局变量用于跟踪接口调用时间
api_call_timestamps = {
    'us_daily': [],
    'hk_daily': []
}

# Circuit breaker: 按类别跟踪连续失败次数
_consecutive_failures: dict[str, int] = {}


def connect_to_database():
    """使用BATCH_DB_URL环境变量建立数据库连接"""
    try:
        db_url = os.environ.get('BATCH_DB_URL')
        if not db_url:
            logging.error("BATCH_DB_URL 环境变量未设置，程序退出")
            return None

        engine = create_engine(db_url)
        with engine.connect():
            pass
        return engine
    except Exception as e:
        logging.error(f"数据库连接失败: {str(e)}，程序退出")
        return None


# 添加接口调用时间控制函数
def control_api_rate(api_name, max_calls_per_minute=2):
    """控制接口调用频率"""
    current_time = time.time()

    # 清理1分钟前的调用记录
    api_call_timestamps[api_name] = [
        timestamp for timestamp in api_call_timestamps[api_name]
        if current_time - timestamp < 60
    ]

    # 如果达到频率限制，等待
    if len(api_call_timestamps[api_name]) >= max_calls_per_minute:
        wait_time = 60 - (current_time - api_call_timestamps[api_name][0]) + 1
        logging.warning(f"接口 {api_name} 达到频率限制，等待 {wait_time:.1f} 秒")
        time.sleep(wait_time)

        # 再次清理调用记录
        api_call_timestamps[api_name] = [
            timestamp for timestamp in api_call_timestamps[api_name]
            if time.time() - timestamp < 60
        ]

    # 记录当前调用时间
    api_call_timestamps[api_name].append(time.time())


def get_max_date_for_code(engine, code):
    """获取指定代码在daily_nav表中的最大日期"""
    try:
        with engine.connect() as conn:
            result = conn.execute(
                text("SELECT MAX(日期) FROM daily_nav WHERE 代码 = :code"),
                {"code": code}
            ).fetchone()
        return result[0] if result and result[0] else None
    except Exception as e:
        logging.error(f"获取代码 {code} 历史最大日期失败: {str(e)}")
        return None


def get_ts_code(engine, code):
    """从asset_codes获取TS代码"""
    try:
        with engine.connect() as conn:
            result = conn.execute(
                text("SELECT `TS代码` FROM asset_codes WHERE 代码 = :code"),
                {"code": code}
            ).fetchone()
        return result[0] if result else None
    except Exception as e:
        logging.error(f"获取代码 {code} 对应TS代码失败: {str(e)}")
        return None


def get_ak_code(engine, code):
    """从asset_codes获取AK代码"""
    try:
        with engine.connect() as conn:
            result = conn.execute(
                text("SELECT `AK代码` FROM asset_codes WHERE 代码 = :code"),
                {"code": code}
            ).fetchone()
        return result[0] if result else None
    except Exception as e:
        logging.error(f"获取代码 {code} 对应AK代码失败: {str(e)}")
        return None


def get_ts_category(engine, code):
    """从asset_codes获取TS类别"""
    try:
        with engine.connect() as conn:
            result = conn.execute(
                text("SELECT `TS类别` FROM asset_codes WHERE 代码 = :code"),
                {"code": code}
            ).fetchone()
        return result[0] if result else None
    except Exception as e:
        logging.error(f"获取代码 {code} 对应TS类别失败: {str(e)}")
        return None


def get_holding_periods(engine):
    """从asset_transactions获取各代码的持有周期"""
    query = text("""
        SELECT 代码, 清仓次数,
               MIN(日期) AS 开始日期,
               CASE WHEN 清仓次数 = 0 THEN CURDATE()
                    ELSE MAX(日期)
               END AS 结束日期
        FROM asset_transactions
        GROUP BY 代码, 清仓次数
    """)
    with engine.connect() as conn:
        result = conn.execute(query).fetchall()

    # 按代码聚合全域范围
    periods = {}
    for row in result:
        code = row[0]
        start = row[2]
        end = row[3]
        if code not in periods:
            periods[code] = {"start": start, "end": end}
        else:
            periods[code]["start"] = min(periods[code]["start"], start)
            periods[code]["end"] = max(periods[code]["end"], end)
    return periods


def fetch_and_update_asset_nav(engine, pro, code, ts_code, category, start_date, end_date):
    """通用资产净值获取"""
    try:
        start_date = pd.to_datetime(start_date).date()
        end_date = pd.to_datetime(end_date).date()

        # 特殊类别处理
        if category in SPECIAL_CATEGORIES:
            return handle_special_category(engine, code, category, start_date, end_date)

        # 检查配置
        if category not in MARKET_INTERFACE_MAP:
            return []
        if not ts_code:
            return []

        market_config = MARKET_INTERFACE_MAP[category]

        # Tushare数据源
        if 'api' not in market_config:
            return []

        # Circuit breaker: 同类接口连续失败超过阈值则跳过
        threshold = CONFIG['tushare']['circuit_breaker_threshold']
        if _consecutive_failures.get(category, 0) >= threshold:
            return []

        api_name = market_config['api']
        date_field = market_config['date_field']
        value_field = market_config['value_field']

        # 调用接口
        nav_data = None

        # 使用akshare获取美股和港股数据
        if market_config.get('use_akshare'):
            try:
                # 获取AK代码
                ak_code = get_ak_code(engine, code)
                if not ak_code:
                    logging.error(f"代码 {code} 缺少AK代码，无法获取数据")
                    return []

                # 根据市场类型调用不同的akshare接口
                if category == '美股':
                    # 不进行重试，直接调用接口
                    try:
                        # 获取当前日期
                        current_date = datetime.now().date()

                        # 动态调整日期范围，跳过当前日期
                        adjusted_start_date = start_date
                        adjusted_end_date = end_date

                        if start_date == current_date:
                            adjusted_start_date = current_date + timedelta(days=1)
                            logging.info(
                                f"代码 {code}（{category}）起始日期为当前日期，已跳过，新起始日期：{adjusted_start_date}")
                        if end_date == current_date:
                            adjusted_end_date = current_date - timedelta(days=1)
                            logging.info(
                                f"代码 {code}（{category}）结束日期为当前日期，已跳过，新结束日期：{adjusted_end_date}")

                            # 检查调整后的日期范围是否有效
                        if adjusted_start_date > adjusted_end_date:
                            logging.info(f"代码 {code}（{category}）调整后日期范围无效，跳过查询")
                            return []

                        # 修改为使用stock_us_daily接口
                        nav_data = ak.stock_us_daily(symbol=ak_code, adjust="")
                        # 重命名列以匹配预期格式
                        if not nav_data.empty:
                            nav_data.rename(columns={'date': 'trade_date', 'close': 'close'}, inplace=True)

                        time.sleep(CONFIG['tushare']['us_sleep_time'])
                        _consecutive_failures[category] = 0  # 成功，重置熔断计数

                    except Exception as e:
                        logging.error(f"代码 {code}（{category}）调用akshare接口失败: {str(e)}")
                        _consecutive_failures[category] = _consecutive_failures.get(category, 0) + 1
                        raise  # 直接抛出异常，不进行重试
                elif category == '港股':
                    # 添加重试机制处理连接问题
                    retries = 2
                    delay = 30
                    for attempt in range(retries):
                        try:
                            # 获取当前时间
                            now = datetime.now()
                            current_date = now.date()
                            current_hour = now.hour

                            # 动态调整日期范围，跳过当前日期（如果当前时间早于17:00）
                            adjusted_start_date = start_date
                            adjusted_end_date = end_date

                            if current_hour < 17 and (start_date == current_date or end_date == current_date):
                                if start_date == current_date:
                                    adjusted_start_date = current_date + timedelta(days=1)
                                    logging.info(
                                        f"代码 {code}（{category}）起始日期为当前日期且当前时间早于17:00，已跳过，新起始日期：{adjusted_start_date}")
                                if end_date == current_date:
                                    adjusted_end_date = current_date - timedelta(days=1)
                                    logging.info(
                                        f"代码 {code}（{category}）结束日期为当前日期且当前时间早于17:00，已跳过，新结束日期：{adjusted_end_date}")

                                    # 检查调整后的日期范围是否有效
                                if adjusted_start_date > adjusted_end_date:
                                    logging.info(f"代码 {code}（{category}）调整后日期范围无效，跳过查询")
                                    return []
                            # 在调用前添加延迟，防止高频访问
                            time.sleep(CONFIG['tushare']['us_hk_sleep_time'])
                            nav_data = ak.stock_hk_daily(symbol=ak_code, adjust="qfq")
                            # 重命名列以匹配预期格式
                            if not nav_data.empty:
                                nav_data.rename(columns={'date': 'trade_date', 'close': 'close'}, inplace=True)
                            _consecutive_failures[category] = 0  # 成功，重置熔断计数
                            break  # 成功则跳出重试循环
                        except Exception as e:
                            if attempt < retries - 1:
                                logging.warning(f"代码 {code}（{category}）调用akshare接口失败 (尝试 {attempt+1}/{retries}): {str(e)}")
                                time.sleep(delay)
                            else:
                                _consecutive_failures[category] = _consecutive_failures.get(category, 0) + 1
                                raise  # 最后一次尝试仍然失败，则抛出异常
            except Exception as e:
                logging.error(f"代码 {code}（{category}）调用akshare接口失败: {str(e)}")
                # 美股不进行重试，直接返回空列表；港股继续使用外层重试机制
                if category == '美股':
                    return []  # 美股直接返回，不进行重试
                else:
                    raise  # 港股继续使用外层重试机制
        # 对于其他港美股接口(使用Tushare) - 不使用重试逻辑
        elif market_config.get('rate_limited'):
            try:
                control_api_rate(api_name)
                api_method = getattr(pro, api_name)

                if api_name == 'us_daily':
                    nav_data = api_method(
                        ts_code=str(ts_code),
                        start_date=start_date.strftime('%Y%m%d'),
                        end_date=end_date.strftime('%Y%m%d')
                    )
                elif api_name == 'hk_daily':
                    nav_data = api_method(
                        ts_code=str(ts_code),
                        start_date=start_date.strftime('%Y%m%d'),
                        end_date=end_date.strftime('%Y%m%d')
                    )
            except Exception as e:
                logging.error(f"代码 {code}（{category}）调用接口失败: {str(e)}")
                _consecutive_failures[category] = _consecutive_failures.get(category, 0) + 1
                return []
        # 其他接口保留重试逻辑
        else:
            retries = 0
            while retries < CONFIG['tushare']['max_retries']:
                try:
                    time.sleep(CONFIG['tushare']['sleep_time'])
                    api_method = getattr(pro, api_name)
                    nav_data = api_method(
                        ts_code=str(ts_code),
                        start_date=start_date.strftime('%Y%m%d'),
                        end_date=end_date.strftime('%Y%m%d')
                    )
                    _consecutive_failures[category] = 0  # 成功，重置熔断计数
                    break
                except Exception as e:
                    retries += 1
                    if retries == CONFIG['tushare']['max_retries']:
                        logging.error(f"代码 {code}（{category}）调用接口失败: {str(e)}")
                        _consecutive_failures[category] = _consecutive_failures.get(category, 0) + 1
                        return []
                    time.sleep(CONFIG['tushare']['retry_delay'])

        if nav_data is None or nav_data.empty:
            return []

        # 处理数据
        # 如果是akshare数据
        if market_config.get('use_akshare'):
            if not nav_data.empty:
                nav_data[date_field] = pd.to_datetime(nav_data[date_field]).dt.date
                date_mask = (nav_data[date_field] >= start_date) & (nav_data[date_field] <= end_date)
                nav_data = nav_data[date_mask]
                # 确保数据按照日期排序
                nav_data = nav_data.sort_values(by=date_field)
        else:
            # 处理Tushare数据
            nav_data[date_field] = pd.to_datetime(nav_data[date_field], format='%Y%m%d').dt.date
            date_mask = (nav_data[date_field] >= start_date) & (nav_data[date_field] <= end_date)
            nav_data = nav_data[date_mask]
            if 'extra_processing' in market_config:
                nav_data = market_config['extra_processing'](nav_data)

        # 对黄金类别进行特殊处理，将净值乘以0.99
        nav_list = []
        for _, row in nav_data.iterrows():
            nav_value = row[value_field]
            # 如果是黄金类别，将净值乘以0.99
            if category == '黄金':
                nav_value = nav_value * 1
            nav_list.append({
                '代码': code,
                '日期': row[date_field],
                '净值': nav_value
            })
        return nav_list
    except Exception as e:
        logging.error(f"处理代码 {code} 失败: {str(e)}")
        return []


def handle_special_category(engine, code, category, start_date, end_date):
    """处理特殊类别资产"""
    try:
        # 所有特殊类别资产都使用asset_transactions表中的净值
        return handle_asset_transactions_category(engine, code, start_date, end_date)
    except Exception as e:
        logging.error(f"处理特殊类别代码 {code} 失败: {str(e)}")
        return []


def handle_asset_transactions_category(engine, code, start_date, end_date):
    """处理特殊类别资产，使用asset_transactions表中的净值（批量查询优化版）"""
    try:
        start_str = start_date.strftime('%Y-%m-%d')
        end_str = end_date.strftime('%Y-%m-%d')

        with engine.connect() as conn:
            # 批量查询1: 所有共同交易日
            trade_dates_result = conn.execute(
                text("SELECT 日期 FROM market_calendar WHERE 日期 >= :start AND 日期 <= :end AND 共同交易日 = 1 ORDER BY 日期"),
                {"start": start_str, "end": end_str}
            ).fetchall()
            trade_dates = [row[0] for row in trade_dates_result]
            if not trade_dates:
                return []

            # 批量查询2: 该代码在日期范围内的所有买卖交易
            transactions_result = conn.execute(
                text("SELECT 日期, 价格 FROM asset_transactions WHERE 代码 = :code AND 日期 >= :start AND 日期 <= :end AND 操作 IN ('买入', '卖出') ORDER BY 日期"),
                {"code": code, "start": start_str, "end": end_str}
            ).fetchall()
            tx_map = {}
            for row in transactions_result:
                tx_map[row[0]] = row[1]

            # 批量查询3: 已有的净值记录（用于向前填充）
            nav_result = conn.execute(
                text("SELECT 日期, 净值 FROM daily_nav WHERE 代码 = :code AND 日期 < :end ORDER BY 日期"),
                {"code": code, "end": end_str}
            ).fetchall()
            nav_map = {}
            for row in nav_result:
                nav_map[row[0]] = row[1]

        # 在内存中处理：向前填充净值
        last_nav = 1.0  # 默认净值
        # 从已有净值中找到起始日期之前的最近净值
        for d in sorted(nav_map.keys(), reverse=True):
            if d < start_date:
                last_nav = nav_map[d]
                break
        # 找到起始日期当天或之前的最近净值
        for d in sorted(nav_map.keys(), reverse=True):
            if d <= start_date:
                last_nav = nav_map[d]
                break

        result = []
        for trade_date in trade_dates:
            if trade_date in tx_map:
                last_nav = tx_map[trade_date]
            # 同样检查 nav_map 中是否有当天记录
            if trade_date in nav_map:
                last_nav = nav_map[trade_date]
            result.append({
                '代码': code,
                '日期': trade_date,
                '净值': last_nav
            })

        return result
    except Exception as e:
        logging.error(f"处理特殊类别代码 {code} 失败: {str(e)}")
        return []


def _process_code_group(engine, codes_in_group, holding_periods, group_name):
    """处理一组代码（在单个线程中串行执行），返回 (new_data_list, stats)"""
    local_list = []
    stats = {
        'queried': 0,
        'skipped_no_tx': 0,
        'skipped_no_category': 0,
        'skipped_up_to_date': 0,
        'skipped_circuit': 0,
        'failed': 0,
        'group': group_name,
    }

    pro = ts.pro_api(TUSHARE_TOKEN)

    for row in codes_in_group:
        code = row[0]
        ts_code = row[1]
        ts_category = row[2]

        if not ts_category:
            stats['skipped_no_category'] += 1
            continue

        # 汇率代码不依赖 asset_transactions，直接按日期范围拉取
        if ts_category == '汇率':
            max_date = get_max_date_for_code(engine, code)
            if max_date:
                start_date = max_date + timedelta(days=1)
            else:
                start_date = datetime(2020, 1, 1).date()
            end_date = datetime.now().date()
        else:
            if code not in holding_periods:
                stats['skipped_no_tx'] += 1
                continue

            holding_start = holding_periods[code]["start"]
            holding_end = holding_periods[code]["end"]

            max_date = get_max_date_for_code(engine, code)
            if max_date:
                start_date = max(holding_start, max_date + timedelta(days=1))
            else:
                start_date = holding_start

            end_date = holding_end

        if end_date < start_date:
            stats['skipped_up_to_date'] += 1
            continue

        # 检查熔断
        threshold = CONFIG['tushare']['circuit_breaker_threshold']
        if _consecutive_failures.get(ts_category, 0) >= threshold:
            stats['skipped_circuit'] += 1
            continue

        stats['queried'] += 1
        logging.info(f"计划查询代码 {code}（{ts_category}），日期范围: {start_date} 至 {end_date}")

        nav_data = fetch_and_update_asset_nav(
            engine, pro, code, ts_code, ts_category, start_date, end_date
        )
        local_list.extend(nav_data)

    return local_list, stats


def main():
    # 初始化连接
    engine = connect_to_database()
    if engine is None:
        return 1

    # 1. 计算持有周期
    logging.info("\n=== 开始计算持有周期 ===")
    holding_periods = get_holding_periods(engine)
    logging.info(f"获取到 {len(holding_periods)} 个代码的持有周期")

    # 2. 读取所有资产代码
    logging.info("\n=== 开始读取资产代码 ===")
    with engine.connect() as conn:
        result = conn.execute(text("SELECT 代码, `TS代码`, `TS类别`, `AK代码` FROM asset_codes"))
        all_codes = result.fetchall()
    logging.info(f"读取到 {len(all_codes)} 个资产代码")

    # 3. 按类别分组（不同类别使用不同API，可并行）
    groups: dict[str, list] = {}
    for row in all_codes:
        ts_category = row[2] if row[2] else '特殊类别'
        if ts_category in SPECIAL_CATEGORIES:
            ts_category = '特殊类别'
        if ts_category not in groups:
            groups[ts_category] = []
        groups[ts_category].append(row)

    logging.info(f"代码分组: { {k: len(v) for k, v in groups.items()} }")

    # 4. 并行处理各组
    logging.info("\n=== 开始并行查询净值 ===")
    new_data_list = []
    all_stats = []

    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = {
            executor.submit(_process_code_group, engine, codes, holding_periods, name): name
            for name, codes in groups.items()
        }
        for future in as_completed(futures):
            group_name = futures[future]
            try:
                local_list, stats = future.result()
                new_data_list.extend(local_list)
                all_stats.append(stats)
            except Exception as e:
                logging.error(f"处理分组 {group_name} 失败: {str(e)}")

    # 汇总统计
    total_queried = sum(s['queried'] for s in all_stats)
    total_skipped_up_to_date = sum(s['skipped_up_to_date'] for s in all_stats)
    total_skipped_no_tx = sum(s['skipped_no_tx'] for s in all_stats)
    total_skipped_no_category = sum(s['skipped_no_category'] for s in all_stats)
    total_skipped_circuit = sum(s['skipped_circuit'] for s in all_stats)
    total_failed = sum(s['failed'] for s in all_stats)

    logging.info(
        f"查询完成: 实际查询 {total_queried} 个, "
        f"已最新跳过 {total_skipped_up_to_date} 个, "
        f"无交易记录跳过 {total_skipped_no_tx} 个, "
        f"无类别跳过 {total_skipped_no_category} 个, "
        f"熔断跳过 {total_skipped_circuit} 个"
    )

    # 5. 写入数据库（统一处理所有新数据）
    logging.info(f"\n=== 开始写入数据库 ===")
    if new_data_list:
        try:
            # 数据去重
            new_data_df = pd.DataFrame(new_data_list)
            new_data_df['日期'] = pd.to_datetime(new_data_df['日期']).dt.strftime('%Y-%m-%d')
            new_data_df = new_data_df.drop_duplicates(subset=['代码', '日期'])
            total_unique = len(new_data_df)

            # 过滤已存在数据（仅查询本次涉及的代码）
            dedup_codes = tuple(new_data_df['代码'].unique())
            with engine.connect() as conn:
                if len(dedup_codes) == 1:
                    existing_result = conn.execute(
                        text("SELECT 代码, 日期 FROM daily_nav WHERE 代码 = :code"),
                        {"code": dedup_codes[0]}
                    )
                else:
                    placeholders = ','.join([f":code{i}" for i in range(len(dedup_codes))])
                    existing_result = conn.execute(
                        text(f"SELECT 代码, 日期 FROM daily_nav WHERE 代码 IN ({placeholders})"),
                        {f"code{i}": c for i, c in enumerate(dedup_codes)}
                    )
            existing_df = pd.DataFrame(existing_result.fetchall(), columns=['代码', '日期'])
            if not existing_df.empty:
                merged = new_data_df.merge(
                    existing_df, on=['代码', '日期'], how='left', indicator=True
                )
                new_data_df = merged[merged['_merge'] == 'left_only'].drop('_merge', axis=1)

            # 写入数据
            if not new_data_df.empty:
                total_written = len(new_data_df)
                insert_query = text("""
                    INSERT INTO daily_nav (代码, 日期, 净值)
                    VALUES (:code, :date, :nav)
                    ON DUPLICATE KEY UPDATE 净值=VALUES(净值)
                """)
                with engine.begin() as conn:
                    conn.execute(insert_query, [
                        {"code": row['代码'], "date": row['日期'], "nav": row['净值']}
                        for _, row in new_data_df.iterrows()
                    ])
                logging.info(f"资产净值写入结果：成功写入 {total_written} 条新数据")
            else:
                logging.info("资产净值写入结果：所有数据已存在，无需写入")
        except Exception as e:
            logging.error(f"写入数据库失败: {str(e)}")
    else:
        logging.info("资产净值写入结果：无新数据需要写入")

    # 程序结束
    total_time = str(timedelta(seconds=int(time.time() - start_time)))
    logging.info(f"\n---净值同步程序运行结束，总耗时: {total_time}---")
    return 0


if __name__ == "__main__":
    exit(main())
