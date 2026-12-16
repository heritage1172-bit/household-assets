"""Core dashboard endpoints — init data, investment holdings query, daily profit."""

from datetime import date as date_type
from typing import Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Request

from db.connection import get_db_connection
from auth.jwt import get_current_username, get_user_permissions
from routes.auth import map_external_role
from routes.holdings_common import (
    get_user_ratios,
    apply_ratios_to_records,
    build_ratio_where,
    safe_float,
    validate_date_format,
    get_table_name,
    normalize_field_names,
)
from models.schemas import FilterParams, DateRangeParam

import logging

logger = logging.getLogger(__name__)
router = APIRouter()


def calc_total_income_for_combination(cursor, date: str, account: str = None, holder: str = None,
                                       table_name: str = 'daily_asset_snapshots',
                                       extra_where: str = "", extra_params: list = None) -> float:
    if table_name == 'daily_asset_snapshots_rmb':
        daily_income_field = '日收益(人民币)'
    else:
        daily_income_field = '日收益(本币)'

    params = [date]
    account_holder_where = ""
    if account:
        account_holder_where += " AND 账户 = %s"
        params.append(account)
    if holder:
        account_holder_where += " AND 持有人 = %s"
        params.append(holder)
    params.extend(extra_params or [])
    cursor.execute(
        f"SELECT COALESCE(SUM(`{daily_income_field}`), 0) AS total_income "
        f"FROM {table_name} WHERE 日期 <= %s"
        f"{account_holder_where}"
        f"{extra_where}",
        params
    )
    return safe_float(cursor.fetchone()["total_income"])


def calc_total_income_by_currency(cursor, date: str, account: str = None, holder: str = None,
                                   extra_where: str = "", extra_params: list = None) -> dict:
    params = [date]
    account_holder_where = ""
    if account:
        account_holder_where += " AND 账户 = %s"
        params.append(account)
    if holder:
        account_holder_where += " AND 持有人 = %s"
        params.append(holder)
    params.extend(extra_params or [])
    cursor.execute(
        "SELECT 币种, COALESCE(SUM(`日收益(本币)`), 0) AS total_income "
        "FROM daily_asset_snapshots WHERE 日期 <= %s "
        f"{account_holder_where}"
        f"{extra_where} GROUP BY 币种",
        params
    )
    result = {}
    for row in cursor.fetchall():
        result[row['币种']] = safe_float(row['total_income'])
    return result


def _get_daily_income_field(table_name: str) -> str:
    """根据表名返回日收益字段名"""
    return '日收益(人民币)' if table_name == 'daily_asset_snapshots_rmb' else '日收益(本币)'


def _batch_calc_total_income(cursor, params, user_ratios: dict, is_admin: bool,
                              table_name: str, extra_where: str, extra_params: list,
                              ref_date: str = None) -> float:
    """批量查询累计收益（消除 N+1），单次 GROUP BY 查询替代循环"""
    daily_income_field = _get_daily_income_field(table_name)
    date_for_income = ref_date or params.date

    # Admin 且无账户/持有人筛选：直接聚合
    if is_admin and not user_ratios:
        if params.account and params.holder:
            return calc_total_income_for_combination(
                cursor, date_for_income, params.account, params.holder,
                table_name, extra_where, extra_params
            )
        return calc_total_income_for_combination(
            cursor, date_for_income, params.account or None, params.holder or None,
            table_name, extra_where, extra_params
        )

    if not user_ratios:
        return 0.0

    # 过滤出有效的 ratio keys
    filtered_keys = {}
    for key, coeff in user_ratios.items():
        parts = key.split("|", 1)
        ratio_account, ratio_holder = parts[0], parts[1]
        if params.account and params.account != ratio_account:
            continue
        if params.holder and params.holder != ratio_holder:
            continue
        filtered_keys[key] = coeff

    if not filtered_keys:
        return 0.0

    # 如果只有一个 key 且指定了账户和持有人，直接调用原函数
    if len(filtered_keys) == 1 and params.account and params.holder:
        key = list(filtered_keys.keys())[0]
        coeff = filtered_keys[key]
        parts = key.split("|", 1)
        return calc_total_income_for_combination(
            cursor, date_for_income, parts[0], parts[1],
            table_name, extra_where, extra_params
        ) * coeff

    # 批量查询：一次 GROUP BY
    keys = list(filtered_keys.keys())
    placeholders = ', '.join(['(%s, %s)'] * len(keys))
    flat_params = [date_for_income]
    for key in keys:
        account, holder = key.split("|", 1)
        flat_params.extend([account, holder])
    flat_params.extend(extra_params or [])

    cursor.execute(f"""
        SELECT 账户, 持有人, COALESCE(SUM(`{daily_income_field}`), 0) AS total_income
        FROM {table_name}
        WHERE 日期 <= %s
        AND (账户, 持有人) IN ({placeholders})
        {extra_where}
        GROUP BY 账户, 持有人
    """, flat_params)

    total = 0.0
    for row in cursor.fetchall():
        key = f"{row['账户']}|{row['持有人']}"
        coeff = filtered_keys.get(key, 1.0)
        total += safe_float(row['total_income']) * coeff
    return total


def _batch_calc_income_by_currency(cursor, params, user_ratios: dict, is_admin: bool,
                                    table_name: str, extra_where: str, extra_params: list,
                                    ref_date: str = None) -> dict:
    """批量查询按币种累计收益（消除 N+1），单次 GROUP BY 查询替代循环"""
    # 仅本币表支持按币种分组
    if table_name != 'daily_asset_snapshots':
        return {}

    date_for_income = ref_date or params.date

    # Admin 且无比率限制
    if is_admin and not user_ratios:
        return calc_total_income_by_currency(
            cursor, date_for_income, params.account or None, params.holder or None,
            extra_where, extra_params
        )

    if not user_ratios:
        return {}

    # 过滤出有效的 ratio keys
    filtered_keys = {}
    for key, coeff in user_ratios.items():
        parts = key.split("|", 1)
        ratio_account, ratio_holder = parts[0], parts[1]
        if params.account and params.account != ratio_account:
            continue
        if params.holder and params.holder != ratio_holder:
            continue
        filtered_keys[key] = coeff

    if not filtered_keys:
        return {}

    # 如果只有一个 key 且指定了账户和持有人
    if len(filtered_keys) == 1 and params.account and params.holder:
        key = list(filtered_keys.keys())[0]
        coeff = filtered_keys[key]
        parts = key.split("|", 1)
        raw = calc_total_income_by_currency(
            cursor, date_for_income, parts[0], parts[1],
            extra_where, extra_params
        )
        return {cur: val * coeff for cur, val in raw.items()}

    # 批量查询
    keys = list(filtered_keys.keys())
    placeholders = ', '.join(['(%s, %s)'] * len(keys))
    flat_params = [date_for_income]
    for key in keys:
        account, holder = key.split("|", 1)
        flat_params.extend([account, holder])
    flat_params.extend(extra_params or [])

    cursor.execute(f"""
        SELECT 币种, 账户, 持有人, COALESCE(SUM(`日收益(本币)`), 0) AS total_income
        FROM daily_asset_snapshots
        WHERE 日期 <= %s
        AND (账户, 持有人) IN ({placeholders})
        {extra_where}
        GROUP BY 币种, 账户, 持有人
    """, flat_params)

    result = {}
    for row in cursor.fetchall():
        key = f"{row['账户']}|{row['持有人']}"
        coeff = filtered_keys.get(key, 1.0)
        curr = row['币种']
        result[curr] = result.get(curr, 0.0) + safe_float(row['total_income']) * coeff
    return result


@router.get("/api/init", summary="初始化数据", description="获取下拉框初始化数据（账户、持有人及最大日期）")
def get_init_data(request: Request, currency: Optional[str] = None) -> Dict[str, Any]:
    conn = None
    try:
        username = get_current_username(request)
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        table_name = get_table_name(currency)
        perms = get_user_permissions(username)
        is_admin = perms.get("type") == "all"
        ratio_where, ratio_params = "", []
        if not is_admin:
            user_ratios = get_user_ratios(conn, username, date_type.today().isoformat())
            ratio_where, ratio_params = build_ratio_where(user_ratios)

        # 优化：将 6 个 DISTINCT + 1 个 MAX 合并为 1 次查询
        cursor.execute(f"SET SESSION group_concat_max_len = 1048576")
        cursor.execute(f"""
            SELECT
                GROUP_CONCAT(DISTINCT 账户 ORDER BY 账户 SEPARATOR '||') AS accounts,
                GROUP_CONCAT(DISTINCT 持有人 ORDER BY 持有人 SEPARATOR '||') AS holders,
                GROUP_CONCAT(DISTINCT 名称 ORDER BY 名称 SEPARATOR '||') AS names,
                GROUP_CONCAT(DISTINCT 投资类型 ORDER BY 投资类型 SEPARATOR '||') AS portfolio_types,
                GROUP_CONCAT(DISTINCT 投资子类型 ORDER BY 投资子类型 SEPARATOR '||') AS portfolio_subtypes,
                GROUP_CONCAT(DISTINCT 币种 ORDER BY 币种 SEPARATOR '||') AS currencies,
                GROUP_CONCAT(DISTINCT 日期 ORDER BY 日期 DESC SEPARATOR '||') AS available_dates,
                MAX(日期) AS max_date
            FROM {table_name}
            WHERE 1=1 {ratio_where}
        """, ratio_params)
        row = cursor.fetchone()

        def split_or_empty(val):
            return val.split('||') if val else []

        result = {
            "accounts": split_or_empty(row['accounts']) if row else [],
            "holders": split_or_empty(row['holders']) if row else [],
            "names": split_or_empty(row['names']) if row else [],
            "portfolio_types": split_or_empty(row['portfolio_types']) if row else [],
            "portfolio_subtypes": split_or_empty(row['portfolio_subtypes']) if row else [],
            "currencies": split_or_empty(row['currencies']) if row else [],
            "max_date": row['max_date'] if row and row['max_date'] else None,
            "available_dates": split_or_empty(row['available_dates']) if row else [],
        }

        result["user_role"] = map_external_role(perms.get("role", "member"))
        result["user_permissions"] = []

        logger.info(f"初始化数据获取成功：用户{username}，最大日期{result['max_date']}，表{table_name}")
        return {
            "success": True,
            "code": 200,
            "message": "初始化数据获取成功",
            "data": result
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.post("/api/data", summary="投资明细查询",
             description="根据指定日期及其他条件筛选投资明细数据，并返回统计信息")
def get_investment_data(params: FilterParams, request: Request) -> Dict[str, Any]:
    def sum_field(data_list, field):
        return sum(safe_float(item.get(field)) for item in data_list)

    conn = None
    try:
        if params.date and not validate_date_format(params.date):
            raise HTTPException(status_code=400, detail=f"日期格式错误：{params.date}")
        if params.start_date and not validate_date_format(params.start_date):
            raise HTTPException(status_code=400, detail=f"开始日期格式错误：{params.start_date}")
        if params.end_date and not validate_date_format(params.end_date):
            raise HTTPException(status_code=400, detail=f"结束日期格式错误：{params.end_date}")

        username = get_current_username(request)
        perms = get_user_permissions(username)

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        table_name = get_table_name(params.currency)

        query = f"SELECT s.*, a.资产细分, a.资产配置 FROM {table_name} s LEFT JOIN asset_codes a ON s.代码 = a.代码 WHERE 1=1"
        query_params = []

        # 日期筛选：优先使用 start_date/end_date（范围查询），其次使用 date（精确匹配，向后兼容）
        has_range = params.start_date or params.end_date
        if not has_range and not params.date:
            return {
                "success": True,
                "code": 200,
                "message": "请选择查询日期",
                "data": [],
                "statistics": {
                    "total_records": 0, "total_amount": 0, "holding_profit": 0,
                    "daily_profit_sum": 0, "daily_return_rate": 0.0, "total_income": 0
                }
            }

        # 确定 user_ratios 参考日期：范围查询用 end_date（或 start_date），精确查询用 date
        ratio_ref_date = (params.end_date or params.start_date) if has_range else params.date
        user_ratios = get_user_ratios(conn, username, ratio_ref_date)

        if has_range:
            if params.start_date:
                query += " AND 日期 >= %s"
                query_params.append(params.start_date)
            if params.end_date:
                query += " AND 日期 <= %s"
                query_params.append(params.end_date)
        else:
            query += " AND 日期 = %s"
            query_params.append(params.date)

        filters = [
            ("account", "s.账户 = %s"),
            ("holder", "s.持有人 = %s"),
            ("name", "s.名称 LIKE %s"),
            ("portfolioType", "s.投资类型 = %s"),
            ("portfolioSubtype", "s.投资子类型 = %s"),
            ("currencyFilter", "s.币种 = %s")
        ]
        for param_name, condition in filters:
            value = getattr(params, param_name)
            if value:
                query += f" AND {condition}"
                query_params.append(f"%{value}%" if param_name == "name" else value)

        is_admin = perms.get("type") == "all"
        if not is_admin:
            if user_ratios:
                placeholders = []
                for key in user_ratios:
                    account, holder = key.split("|", 1)
                    placeholders.append("(%s, %s)")
                    query_params.extend([account, holder])
                query += f" AND (账户, 持有人) IN ({', '.join(placeholders)})"
            else:
                query += " AND 1=0"

        logger.info(f"[DEBUG] 查询表: {table_name}, 币种: {params.currency}, SQL: {query[:100]}...")
        cursor.execute(query, query_params)
        data = cursor.fetchall()
        logger.info(f"[DEBUG] 查询结果: {len(data)} 条记录")

        if data:
            logger.info(f"[DEBUG] 第一条记录原始字段: {list(data[0].keys())}")

        data = normalize_field_names(data, table_name)

        if data:
            logger.info(f"[DEBUG] 第一条记录映射后字段: {list(data[0].keys())}")
            logger.info(f"[DEBUG] 计算金额值: {data[0].get('计算金额')}")

        data = [
            {**item, "年化收益率": item.get("年化收益率") or 0}
            for item in data
        ]

        if user_ratios:
            data = apply_ratios_to_records(data, user_ratios)

        # 短债/现金归属现金：仅当 excludeShortDebt=True 时才从持仓中分离
        position_data = []
        short_debt_data = []
        if params.excludeShortDebt:
            for item in data:
                asset_detail = item.get('资产细分', '')
                asset_allocation = item.get('资产配置', '')
                # 短债和现金类资产均归属现金，不计入持仓标的
                if asset_detail in ('短债', '现金') or asset_allocation == '现金':
                    short_debt_data.append(item)
                else:
                    position_data.append(item)
        else:
            position_data = data

        short_debt_total = sum_field(short_debt_data, "计算金额")
        short_debt_by_currency = {}
        if table_name == 'daily_asset_snapshots':
            from collections import defaultdict as _dd
            _sd_curr = _dd(float)
            for item in short_debt_data:
                curr = item.get('币种', '未知')
                _sd_curr[curr] += safe_float(item.get('计算金额'))
            short_debt_by_currency = {k: round(v, 0) for k, v in _sd_curr.items()}

        # 后续统计均基于去除短债/现金后的持仓数据
        total_records = len(position_data)
        total_amount = sum_field(position_data, "计算金额")
        holding_profit = sum_field(position_data, "累计收益")
        daily_profit_sum = sum_field(position_data, "日收益")

        extra_where = ""
        extra_params = []
        income_filters = [
            ("name", "名称 LIKE %s"),
            ("portfolioType", "投资类型 = %s"),
            ("portfolioSubtype", "投资子类型 = %s"),
            ("currencyFilter", "币种 = %s"),
        ]
        for param_name, condition in income_filters:
            value = getattr(params, param_name)
            if value:
                extra_where += f" AND {condition}"
                extra_params.append(f"%{value}%" if param_name == "name" else value)

        # 累计收益参考日期：范围查询取 end_date 或 start_date，精确查询取 date
        income_ref_date = (params.end_date or params.start_date) if has_range else params.date

        # 批量查询累计收益（消除 N+1 循环）
        total_income = _batch_calc_total_income(
            cursor, params, user_ratios, is_admin, table_name,
            extra_where, extra_params, income_ref_date
        )

        logger.info(f"[DEBUG] total_income计算结果: {total_income}, extra_where: '{extra_where}', extra_params: {extra_params}, table: {table_name}")

        daily_return_rate = 0.0
        if total_amount and (total_amount - daily_profit_sum) != 0:
            daily_return_rate = (daily_profit_sum / (total_amount - daily_profit_sum)) * 100

        currency_stats = {}
        if table_name == 'daily_asset_snapshots':
            from collections import defaultdict
            cstats = defaultdict(lambda: {
                'total_amount': 0.0,
                'daily_profit': 0.0,
                'holding_profit': 0.0,
            })
            for item in position_data:
                currency = item.get('币种', '未知')
                cstats[currency]['total_amount'] += safe_float(item.get('计算金额'))
                cstats[currency]['daily_profit'] += safe_float(item.get('日收益'))
                cstats[currency]['holding_profit'] += safe_float(item.get('累计收益'))

            # 批量查询按币种累计收益（消除 N+1 循环）
            per_currency_income = _batch_calc_income_by_currency(
                cursor, params, user_ratios, is_admin, table_name,
                extra_where, extra_params, income_ref_date
            )

            for currency, vals in cstats.items():
                c_total = vals['total_amount']
                c_daily = vals['daily_profit']
                c_rate = 0.0
                if c_total > 0 and (c_total - c_daily) != 0:
                    c_rate = round((c_daily / (c_total - c_daily)) * 100, 2)
                currency_stats[currency] = {
                    'total_amount': round(vals['total_amount'], 0),
                    'daily_profit': round(vals['daily_profit'], 0),
                    'holding_profit': round(vals['holding_profit'], 0),
                    'total_income': round(per_currency_income.get(currency, 0.0), 0),
                    'daily_return_rate': c_rate,
                }

        return {
            "success": True,
            "code": 200,
            "message": f"查询成功，共{total_records}条记录",
            "data": position_data,
            "statistics": {
                "total_records": total_records,
                "total_amount": round(total_amount, 0),
                "holding_profit": round(holding_profit, 0),
                "daily_profit_sum": round(daily_profit_sum, 0),
                "daily_return_rate": round(daily_return_rate, 2),
                "total_income": round(total_income, 0),
                "currency_stats": currency_stats,
                "short_debt_total": round(short_debt_total, 0),
                "short_debt_by_currency": short_debt_by_currency
            }
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


@router.post("/api/daily-收益", summary="日收益统计",
             description="获取符合条件的最近20条交易日的每日收益总和（用于柱状图展示）")
def get_daily_收益(params: DateRangeParam, request: Request) -> Dict[str, Any]:
    conn = None
    try:
        username = get_current_username(request)
        perms = get_user_permissions(username)

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        table_name = get_table_name(params.currency)

        query_dates = """
            SELECT 日期
            FROM (
                SELECT 日期, COUNT(DISTINCT 市场) AS market_count
                FROM trade_date
                WHERE 市场 IN ('A股', '港股', '美股')
                GROUP BY 日期
                HAVING market_count = 3
            ) AS valid_dates
            ORDER BY 日期 DESC
            LIMIT 20
        """
        cursor.execute(query_dates)
        valid_dates = cursor.fetchall()

        if not valid_dates:
            raise HTTPException(status_code=404, detail="未找到符合条件的交易日数据")

        date_list = [item["日期"] for item in valid_dates]
        date_list.sort()

        placeholders = ", ".join(["%s"] * len(date_list))

        type_where = ""
        type_params = []
        if params.portfolioType:
            type_where += " AND 投资类型 = %s"
            type_params.append(params.portfolioType)
        if params.portfolioSubtype:
            type_where += " AND 投资子类型 = %s"
            type_params.append(params.portfolioSubtype)

        daily_income_field = '日收益(人民币)' if table_name == 'daily_asset_snapshots_rmb' else '日收益'

        end_date_ref = params.end_date if params.end_date else date_type.today().isoformat()
        user_ratios = get_user_ratios(conn, username, end_date_ref)

        is_admin = perms.get("type") == "all"
        ratio_where = ""
        ratio_params = []
        if not is_admin:
            if user_ratios:
                ratio_placeholders = []
                for key in user_ratios:
                    account, holder = key.split("|", 1)
                    ratio_placeholders.append("(%s, %s)")
                    ratio_params.extend([account, holder])
                ratio_where = f" AND (账户, 持有人) IN ({', '.join(ratio_placeholders)})"
            else:
                ratio_where = " AND 1=0"

        query_profit = f"""
            SELECT 日期, 账户, 持有人, SUM(`{daily_income_field}`) AS 收益
            FROM {table_name}
            WHERE 日期 IN ({placeholders}){ratio_where}
            GROUP BY 日期, 账户, 持有人
            ORDER BY 日期 ASC
        """ + type_where
        cursor.execute(query_profit, date_list + ratio_params + type_params)
        raw_rows = cursor.fetchall()

        profit_map = {}
        for row in raw_rows:
            date_val = row["日期"]
            key = f"{row['账户']}|{row['持有人']}"
            coeff = user_ratios.get(key, 1.0)
            profit = float(row["收益"]) * coeff
            profit_map[date_val] = profit_map.get(date_val, 0) + profit

        result = [
            {"date": date, "收益": round(profit_map.get(date, 0))}
            for date in date_list
        ]

        return {
            "success": True,
            "code": 200,
            "message": "日收益数据获取成功",
            "data": result
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()
