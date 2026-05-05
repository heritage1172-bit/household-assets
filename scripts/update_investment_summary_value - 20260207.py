from datetime import datetime
import pandas as pd
import time
from datetime import timedelta
from sqlalchemy import create_engine, text, MetaData
from sqlalchemy.orm import sessionmaker
import numpy as np
import sys
import os

# 记录程序开始时间
start_time = time.time()
print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ---update_investment_summary_value运行开始---")

# 设置显示所有列（不省略）
pd.set_option('display.max_columns', None)  # 强制显示所有列
# pd.set_option('display.max_rows', None)     # 可选：强制显示所有行（不加的话行太多会省略）
pd.set_option('display.width', None)        # 可选：自适应宽度，防止列内容换行挤压
pd.set_option('display.max_colwidth', None)# 可选：显示单元格完整内容，不截断长文本
# ==============================================

# 从环境变量读取数据库连接信息
db_config = os.environ.get("BATCH_DB_URL")
if not db_config:
    raise ValueError("BATCH_DB_URL environment variable is required")

engine = create_engine(db_config)
metadata = MetaData()

# 尝试连接数据库
try:
    connection = engine.connect()
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 数据库连接测试成功")
    connection.close()
except Exception as e:
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 数据库连接测试失败: {e}")

# 用于记录已处理的代码
processed_codes = set()

# 循环处理直到所有数据完成
while True:
    # 查询净值为空的行，使用新的连接和会话来避免事务问题
    temp_engine = create_engine(db_config)
    investment_summary_df = pd.read_sql("SELECT * FROM investment_summary WHERE 净值 IS NULL", temp_engine)

    # 检查investment_summary_df是否为空
    if investment_summary_df.empty:
        print(
            f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] investment_summary表中没有需要处理的净值为空的记录，程序终止")
        temp_engine.dispose()
        break

    # 1. 提取【净值为空】数据中的【唯一组合】- 白名单，只查这些组合，绝对精准
    group_keys = ['账户', '持有人', '代码', '清仓次数']
    unique_groups = investment_summary_df[group_keys].drop_duplicates().reset_index(drop=True)

    # 2. 核心SQL【重中之重：加了 净值 IS NOT NULL + 严格组合过滤 + 最大日期】
    # 核心过滤：WHERE t.净值 IS NOT NULL  只查净值非空的数据
    # 精准匹配：只查提取的组合列表，无无关数据
    # 逻辑正确：MAX(t.日期) 取该组合净值非空的最大日期
    pre_investment_summary_sql = f"""
    SELECT main.* 
    FROM investment_summary main
    WHERE EXISTS (
        SELECT 1 FROM (
            SELECT t.账户, t.持有人, t.代码, t.清仓次数, MAX(t.日期) AS max_date
            FROM investment_summary t
            WHERE (t.账户, t.持有人, t.代码, t.清仓次数) IN (
                {','.join([f"('{row['账户']}','{row['持有人']}','{row['代码']}',{row['清仓次数']})" for _, row in unique_groups.iterrows()])}
            ) 
            AND t.净值 IS NOT NULL
            GROUP BY t.账户, t.持有人, t.代码, t.清仓次数
        ) sub
        WHERE main.账户 = sub.账户 
          AND main.持有人 = sub.持有人 
          AND main.代码 = sub.代码 
          AND main.清仓次数 = sub.清仓次数 
          AND main.日期 = sub.max_date
    )
    """

    # 3. 重新读取数据库，拿到精准数据
    pre_investment_summary_df = pd.read_sql(pre_investment_summary_sql, temp_engine)

    # 4. 必加：日期格式强制转换+过滤空日期，根治所有日期报错
    pre_investment_summary_df['日期'] = pd.to_datetime(pre_investment_summary_df['日期'], errors='coerce')
    pre_investment_summary_df = pre_investment_summary_df[pre_investment_summary_df['日期'].notna()].reset_index(drop=True)
    temp_engine.dispose()

    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] investment_summary表读取成功")

    # 读取 net_value 表，代码为 unique_code_list 里的值
    # 获取唯一的代码列表
    unique_code_list = investment_summary_df['代码'].unique().tolist()

    # 增加汇率的代码列表
    unique_code_list = list(set(unique_code_list + ['USDCNH.FXCM', 'USDHKD.FXCM']))

    # 使用字符串格式化构建SQL查询（注意防范SQL注入）
    if unique_code_list:
        # 将代码用单引号包围并用逗号连接
        codes_str = "', '".join(unique_code_list)
        net_value_sql = f"SELECT * FROM net_value WHERE 代码 IN ('{codes_str}')"
        net_value_df = pd.read_sql(net_value_sql, engine)
    else:
        # 如果没有唯一代码，程序中断并提示
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 错误：没有找到代码净值，请检查net_value表数据")
        sys.exit("没有找到代码净值，程序终止")

    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] net_value表读取成功")

    # 读取 investment_records 表
    investment_records_df = pd.read_sql("SELECT * FROM investment_records", engine)
    investment_records_df.drop(columns=['行号', '备注'], inplace=True)

    # 获取唯一组合
    unique_combinations = investment_summary_df[['账户', '持有人', '代码', '清仓次数']].drop_duplicates()

    # 保留investment_records_df中匹配unique_combinations的数据
    investment_records_df = pd.merge(
        investment_records_df,
        unique_combinations,
        on=['账户', '持有人', '代码', '清仓次数'],
        how='inner'  # 只保留两边都有的匹配记录
    )

    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] investment_records表读取成功")

    # 确保代码列是字符串类型
    investment_summary_df['代码'] = investment_summary_df['代码'].astype(str)
    net_value_df['代码'] = net_value_df['代码'].astype(str)
    investment_records_df['代码'] = investment_records_df['代码'].astype(str)

    # 转换日期格式
    investment_summary_df['日期'] = pd.to_datetime(investment_summary_df['日期'], format='%Y%m%d')
    net_value_df['日期'] = pd.to_datetime(net_value_df['日期'], format='%Y%m%d')
    investment_records_df['日期'] = pd.to_datetime(investment_records_df['日期'], format='%Y%m%d')

    # 过滤掉已处理的代码
    if processed_codes:
        investment_summary_df = investment_summary_df[~investment_summary_df['代码'].isin(processed_codes)]

    # 添加处理前提示
    remaining_count = len(investment_summary_df)
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 需要处理的记录总数: {remaining_count}")

    # 如果没有需要处理的数据，退出循环
    if remaining_count == 0:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 所有数据已处理完成")
        break

    # 如果获取到的数据大于100000条，则按代码分组处理
    if len(investment_summary_df) > 100000:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 数据量超过100000条，将按代码分组处理...")

        # 按代码分组，选择第一个代码的所有记录进行处理
        first_code = investment_summary_df['代码'].iloc[0]
        current_batch_df = investment_summary_df[investment_summary_df['代码'] == first_code]
        current_batch_df = current_batch_df.sort_values(by=['账户', '持有人', '代码', '日期'], ascending=True)
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 处理代码 {first_code}，共 {len(current_batch_df)} 条记录")

        # 记录已处理的代码
        processed_codes.add(first_code)
    else:
        # 数据量小于等于10000条，直接处理
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 数据量小于100000条，直接处理所有{len(investment_summary_df)}条数据...")
        current_batch_df = investment_summary_df.sort_values(by=['账户', '持有人', '代码', '日期'], ascending=True).head(100000)

        # 记录已处理的代码，防止无限循环
        processed_codes.update(current_batch_df['代码'].unique())

    # ================= 开始处理净值数据 =================

    # 根据 current_batch_df 的代码和日期在 net_value_df 查找对应的净值
    # 前置1：给净值表 按【代码+日期】构建双层索引 + 排序，做一次预处理，后续所有匹配都是O(1)查询
    net_value_df = net_value_df.copy().sort_values(by=['代码', '日期'])

    # 前置2：构建净值映射字典 {代码: 净值子表}，一次性分组，后续不用反复筛选
    code_net_value_dict = {code: group for code, group in net_value_df.groupby('代码')}

    # 净值匹配函数
    def get_net_value(row):
        code = row['代码']
        curr_date = row['日期']
        # 1. 如果该代码无任何净值数据，直接返回空值
        if code not in code_net_value_dict:
            return pd.NA

        code_df = code_net_value_dict[code]
        # 2. 优先精准匹配【代码+日期】，命中则直接返回净值
        match_mask = (code_df['日期'] == curr_date)
        if match_mask.any():
            return code_df.loc[match_mask, '净值'].iloc[0]

        # 3. 精准匹配失败，执行逻辑：找 小于当前日期的最大日期 + 大于当前日期的最小日期
        prev_mask = code_df['日期'] < curr_date
        next_mask = code_df['日期'] > curr_date
        has_prev = prev_mask.any()
        has_next = next_mask.any()

        # 4. 必须前后都有日期+对应净值都非空，才返回前值
        if has_prev and has_next:
            prev_date = code_df.loc[prev_mask, '日期'].max()
            next_date = code_df.loc[next_mask, '日期'].min()
            prev_val = code_df.loc[code_df['日期'] == prev_date, '净值'].iloc[0]
            next_val = code_df.loc[code_df['日期'] == next_date, '净值'].iloc[0]
            if pd.notna(prev_val) and pd.notna(next_val):
                return prev_val

        # 5. 所有条件都不满足，返回浮点型空值
        return pd.NA

    # 处理主逻辑
    current_batch_df = current_batch_df.copy()

    # 直接应用优化后的函数，结果天生是float64+np.nan，无需二次转换
    current_batch_df['净值'] = current_batch_df.apply(get_net_value, axis=1)

    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 净值处理成功")

    # ================= 结束处理净值数据 =================

    # ================= 开始处理计算净值数据 =================

    # 定义获取计算净值的函数
    def get_cal_net_value(row):
        account = row['账户']
        holder = row['持有人']
        code = row['代码']
        date = row['日期']
        net_value = row['净值']

        # 如果净值不为空，直接返回净值
        if pd.notna(net_value):
            return float(net_value) if net_value is not None else net_value

        if pre_investment_summary_df.empty:
            current_batch_merged_cal_net_value_df = current_batch_df.copy()
        elif current_batch_df.empty:
            current_batch_merged_cal_net_value_df = pre_investment_summary_df.copy()
        else:
            # 确保两个数据框都有数据才进行连接
            current_batch_merged_cal_net_value_df = pd.concat([pre_investment_summary_df, current_batch_df],
                                                              ignore_index=True)

        # 否则，查找往前日期距离最近且净值不为空的记录
        previous_row = current_batch_merged_cal_net_value_df[
            (current_batch_merged_cal_net_value_df['账户'] == account) &
            (current_batch_merged_cal_net_value_df['持有人'] == holder) &
            (current_batch_merged_cal_net_value_df['代码'] == code) &
            (current_batch_merged_cal_net_value_df['日期'] < date) &
            (current_batch_merged_cal_net_value_df['净值'].notna())
        ].sort_values(by='日期', ascending=False)

        # 如果找到符合条件的记录，返回其净值；否则返回 NaN
        if not previous_row.empty:
            val = previous_row.iloc[0]['净值']
            return float(val) if val is not None else val
        else:
            return pd.NA

    # 处理主逻辑
    current_batch_df = current_batch_df.copy()

    # 直接应用优化后的函数，结果天生是float64+np.nan，无需二次转换
    current_batch_df['计算净值'] = current_batch_df.apply(
        lambda row: get_cal_net_value(row),
        axis=1
    )

    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 计算净值处理成功")

    # ================= 结束处理计算净值数据 =================

    # ================= 开始处理计算金额（本币）数据 =================

    # 向量化列运算：计算金额(本币) = 数量 * 计算净值，空值保留pd.NA，保留2位小数
    current_batch_df['计算金额(本币)'] = (current_batch_df['数量'] * current_batch_df['计算净值'] * current_batch_df['计算比例']).where(
        current_batch_df['计算净值'].notna(), pd.NA).round(2)

    # ================= 结束处理计算金额（本币）数据 =================
  
    # ================= 开始处理日收益（本币）数据 =================

    def calculate_daily_income(row):
        # 所有字段纯数值运算，无任何查询，极致高效
        current_amount = row['计算金额(本币)']
        sell_amount = row.get('卖出金额', 0.0)
        dividend_amount = row.get('分红金额', 0.0)
        previous_amount = row['前日计算金额']
        buy_amount = row.get('买入金额', 0.0)
        buy_fee = row.get('买入手续费', 0.0)
        sell_fee = row.get('卖出手续费', 0.0)
        cal_ratio = row.get('计算比例', 1.0)

        # 最终精准公式
        daily_income = (current_amount + (sell_amount + dividend_amount) * cal_ratio -
                        (buy_amount + buy_fee + sell_fee) * cal_ratio - previous_amount)

        # 修改后的返回逻辑：空值返回0.0，非空则四舍五入，全部转为标准float64
        if pd.isna(daily_income):
            return 0.0
        else:
            return round(daily_income, 2)

    # 固定分组关键字段【账户+持有人+代码+清仓次数】- 强绑定，永不串户
    group_keys = ['账户', '持有人', '代码', '清仓次数']
    date_col = '日期'

    # 第一步：合并持仓表，与你的原代码逻辑完全一致，无改动
    if pre_investment_summary_df.empty:
        current_batch_merged_df = current_batch_df.copy()
    elif current_batch_df.empty:
        current_batch_merged_df = pre_investment_summary_df.copy()
    else:
        current_batch_merged_df = pd.concat([pre_investment_summary_df, current_batch_df], ignore_index=True)

    # 基础预处理：统一日期格式（去时分秒），彻底避免日期匹配失败，必须执行
    current_batch_merged_df[date_col] = current_batch_merged_df[date_col].dt.normalize()
    current_batch_df[date_col] = current_batch_df[date_col].dt.normalize()
    investment_records_df[date_col] = investment_records_df[date_col].dt.normalize()

    # 核心步骤1：生成【绝对精准的前日数据】- 持仓表原生计算，这是唯一的标准前日日期
    # 排序→分组→下移，生成的【前日日期/前日计算金额】是100%准确的，是所有前日数据的匹配基准
    current_batch_merged_df = current_batch_merged_df.sort_values(group_keys + [date_col]).reset_index(drop=True)
    current_batch_merged_df['前日日期'] = current_batch_merged_df.groupby(group_keys)[date_col].shift(1)
    current_batch_merged_df['前日计算金额'] = current_batch_merged_df.groupby(group_keys)['计算金额(本币)'].shift(1).fillna(0.0)

    # 把精准的前日数据匹配到主表
    invest_pre_data = current_batch_merged_df[group_keys + [date_col, '前日日期', '前日计算金额']].copy()
    current_batch_df = pd.merge(current_batch_df, invest_pre_data,
                                on=group_keys + [date_col],
                                how='left').fillna({'前日计算金额': 0.0})

    # 核心步骤2：预处理交易记录表 - 聚合所有交易数据，生成【当日交易全量数据】
    records_agg = investment_records_df.groupby(group_keys + [date_col, '操作']).agg(
        金额_sum=('金额', 'sum'),
        手续费_sum=('手续费', 'sum')
    ).reset_index()

    # 透视转列，买入/卖出/分红转成独立列，无数据则填充0
    daily_trade = records_agg.pivot_table(
        index=group_keys + [date_col],
        columns='操作',
        values=['金额_sum', '手续费_sum'],
        fill_value=0.0
    )
    daily_trade.columns = [f'{col[1]}_{col[0]}' for col in daily_trade.columns]
    daily_trade = daily_trade.reset_index()

    # 重命名为业务字段名，简洁无歧义
    daily_trade.rename(columns={
        '现金分红_金额_sum': '分红金额',
        '买入_金额_sum': '买入金额',
        '卖出_金额_sum': '卖出金额',
        '买入_手续费_sum': '买入手续费',
        '卖出_手续费_sum': '卖出手续费'
    }, inplace=True)

    # 匹配当日交易数据到主表
    current_batch_df = pd.merge(current_batch_df, daily_trade,
                                on=group_keys + [date_col],
                                how='left').fillna({
        '分红金额': 0.0, '买入金额': 0.0, '买入手续费': 0.0, '卖出手续费': 0.0
    })

    # 逻辑：基于持仓表已经算好的【前日日期】，去交易表中精准匹配对应日期的卖出金额+手续费
    # 关键点：匹配条件 = 账户+持有人+代码+清仓次数 + 前日日期，四重强校验，日期绝对对齐
    pre_sell_trade = daily_trade[group_keys + [date_col]].copy()

    # 给交易表的卖出数据 重命名日期列为【前日日期】，用于和主表的前日日期做等值匹配
    pre_sell_trade.rename(columns={date_col: '前日日期'}, inplace=True)

    # 精准匹配：主表的【前日日期】 ↔ 交易表的【前日日期】，卖出数据完美对齐
    current_batch_df = pd.merge(
        current_batch_df, pre_sell_trade,
        on=group_keys + ['前日日期'],  # 核心匹配逻辑修改点
        how='left'
    ).fillna({'卖出金额': 0.0, '卖出手续费': 0.0})

    # 重命名精准匹配后的前日卖出字段，区分当日/前日，无任何歧义
    current_batch_df.rename(columns={
        '卖出金额': '卖出金额',
        '卖出手续费': '卖出手续费'
    }, inplace=True)

    # 计算日收益(本币)
    current_batch_df.loc[:, '日收益(本币)'] = current_batch_df.apply(calculate_daily_income, axis=1)

    # 清理临时列，只保留业务核心字段，表结构整洁
    temp_columns = ['前日计算金额', '前日日期', '分红金额', '买入金额', '买入手续费', '卖出手续费', '卖出金额', '卖出手续费', '现金分红_手续费_sum']
    drop_cols = [col for col in temp_columns if col in current_batch_df.columns]
    current_batch_df.drop(columns=drop_cols, inplace=True)

    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 日收益（本币）处理成功")

    # ================ 结束处理日收益（本币）数据 =================

    # ================= 开始处理累计收益（本币）数据 =================

    # 前置准备 & 核心参数配置
    # 1. 按日期升序排序，保证计算顺序正确
    current_batch_df = current_batch_df.sort_values(by='日期', ascending=True).reset_index(drop=True)

    # 2. 给两个表填充默认值，避免NaN干扰计算（仅填充累计收益列的NaN为0，保留0值本身）
    current_batch_df['累计收益(本币)'] = current_batch_df['累计收益(本币)'].fillna(0.0)
    investment_summary_df['累计收益(本币)'] = investment_summary_df['累计收益(本币)'].fillna(0.0)

    # 核心分组关键字段【严格隔离清仓批次，必选】
    group_keys = ['账户', '持有人', '代码', '清仓次数']
    sort_keys = group_keys + ['日期']

    # ========== 强制统一日期格式 + 过滤日期空值 【根治类型冲突报错】 ==========
    # 1. 强制将两个表的日期列转为datetime格式，无法转换的设为NaT，再过滤掉所有空日期
    current_batch_df['日期'] = pd.to_datetime(current_batch_df['日期'], errors='coerce')
    current_batch_df = current_batch_df[current_batch_df['日期'].notna()].reset_index(drop=True)

    # 2. 交易记录表同样处理，重中之重！！！
    investment_records_df['日期'] = pd.to_datetime(investment_records_df['日期'], errors='coerce')
    investment_records_df = investment_records_df[investment_records_df['日期'].notna()].reset_index(drop=True)

    # 步骤1：预处理交易记录表 investment_records_df，聚合原始交易数据
    records_agg = investment_records_df.groupby(group_keys + ['日期', '操作']).agg({
        '金额': 'sum',
        '手续费': 'sum'
    }).reset_index().fillna(0.0)

    # 步骤2：透视表转列 - 买入/卖出/现金分红 金额+手续费转独立列，无操作则为0
    amount_pivot = records_agg.pivot_table(
        index=group_keys + ['日期'],
        columns='操作',
        values='金额',
        fill_value=0.0
    ).reset_index()
    amount_pivot['买入'] = amount_pivot.get('买入', 0.0)
    amount_pivot['卖出'] = amount_pivot.get('卖出', 0.0)
    amount_pivot['现金分红'] = amount_pivot.get('现金分红', 0.0)

    fee_pivot = records_agg.pivot_table(
        index=group_keys + ['日期'],
        columns='操作',
        values='手续费',
        fill_value=0.0
    ).reset_index()
    fee_pivot['买入'] = fee_pivot.get('买入', 0.0)
    fee_pivot['卖出'] = fee_pivot.get('卖出', 0.0)
    fee_pivot['总手续费'] = fee_pivot['买入'] + fee_pivot['卖出']

    # 合并金额+手续费数据
    records_calc = pd.merge(
        amount_pivot,
        fee_pivot[group_keys + ['日期', '总手续费']],
        on=group_keys + ['日期'],
        how='left'
    ).fillna(0.0)

    # 生成【交易表+主表】的完整日期并集
    # 彻底解决：current_batch_df最小日期 > investment_records_df最小日期 导致的前期累计值为0 + 日期筛选失效问题
    full_date_list = []

    # 遍历每一个【账户+持有人+代码+清仓次数】分组
    for gp_key, gb in current_batch_df.groupby(group_keys):
        # 提取当前分组的基础信息
        group_info = gb[group_keys].drop_duplicates().iloc[0]

        # 精准筛选【当前分组】在交易表中的所有数据
        filter_trade = (
                (records_calc['账户'] == group_info['账户']) &
                (records_calc['持有人'] == group_info['持有人']) &
                (records_calc['代码'] == group_info['代码']) &
                (records_calc['清仓次数'] == group_info['清仓次数'])
        )

        # 提取两个表的日期 + 去重 + 过滤空值
        trade_dates = records_calc[filter_trade]['日期'].dropna().unique()
        main_dates = gb['日期'].dropna().unique()

        # 合并两个表的日期 → 日期并集 + 排序 → 得到完整无断层的日期序列
        all_dates = pd.Series(list(set(trade_dates) | set(main_dates))).dropna().sort_values().tolist()

        # 生成该分组的完整日期表
        date_df = pd.DataFrame({'日期': all_dates})
        date_df['账户'] = group_info['账户']
        date_df['持有人'] = group_info['持有人']
        date_df['代码'] = group_info['代码']
        date_df['清仓次数'] = group_info['清仓次数']
        full_date_list.append(date_df)

    # 生成【交易表+主表】的完整日期并集
    full_date_df = pd.concat(full_date_list, ignore_index=True)

    # 左关联交易数据 → 补全所有日期行，无操作则金额/手续费为0
    records_calc = pd.merge(full_date_df, records_calc, on=group_keys + ['日期'], how='left').fillna(0.0)

    # 排序+连续累计求和 【此时排序绝对无报错】
    # 规则：1.有操作 → 累计值=前日值+当日值  2.无操作 → 累计值=前日值  3.历史交易 → 自动带入前期累计值
    records_calc = records_calc.sort_values(sort_keys, ascending=True)
    records_calc['累计买入金额(本币)'] = records_calc.groupby(group_keys)['买入'].cumsum().round(2)
    records_calc['累计卖出金额(本币)'] = records_calc.groupby(group_keys)['卖出'].cumsum().round(2)
    records_calc['累计现金分红金额(本币)'] = records_calc.groupby(group_keys)['现金分红'].cumsum().round(2)
    records_calc['累计手续费金额(本币)'] = records_calc.groupby(group_keys)['总手续费'].cumsum().round(2)

    # 精准匹配回主表，只保留主表需要的日期
    merge_cols = group_keys + ['日期']
    current_batch_df = pd.merge(
        current_batch_df,
        records_calc[merge_cols + ['累计买入金额(本币)', '累计卖出金额(本币)', '累计现金分红金额(本币)',
                                   '累计手续费金额(本币)']],
        on=merge_cols,
        how='left'
    )

    # 仅对交易相关列填充0，保持净值列的原始状态
    fill_columns = [
        '累计买入金额(本币)', '累计卖出金额(本币)', '累计现金分红金额(本币)', '累计手续费金额(本币)'
    ]

    # 确保只填充存在的列
    existing_fill_columns = [col for col in fill_columns if col in current_batch_df.columns]
    current_batch_df[existing_fill_columns] = current_batch_df[existing_fill_columns].fillna(0.0)

    current_batch_df['累计收益(本币)'] = current_batch_df['计算金额(本币)'] + (current_batch_df['累计卖出金额(本币)'] + current_batch_df['累计现金分红金额(本币)']
                                                                               - current_batch_df['累计买入金额(本币)'] - current_batch_df['累计手续费金额(本币)']) * current_batch_df['计算比例']

    current_batch_df.drop(columns=['累计买入金额(本币)', '累计卖出金额(本币)', '累计现金分红金额(本币)', '累计手续费金额(本币)'], inplace=True)

    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 累计收益（本币）处理成功")

    # ================ 结束处理累计收益（本币）数据 =================

    # ================ 准备更新人民币金额 =================

    # 新增：获取汇率函数
    def get_exchange_rate(currency, date):
        # 如果是人民币，汇率为1
        if currency == '人民币':
            return 1.0

        # 如果是美元，查找USDCNH.FXCM的汇率
        elif currency == '美元':
            # 查找指定日期的汇率
            rate_row = net_value_df[(net_value_df['代码'] == 'USDCNH.FXCM') & (net_value_df['日期'] == date)]
            if not rate_row.empty and pd.notna(rate_row['净值'].values[0]):
                return rate_row['净值'].values[0]

            # 如果找不到指定日期的汇率，查找最近日期且值不为空的汇率
            currency_df = net_value_df[net_value_df['代码'] == 'USDCNH.FXCM'].sort_values(by='日期', ascending=False)
            for _, row in currency_df.iterrows():
                if row['日期'] <= date and pd.notna(row['净值']):
                    return row['净值']

            return 1.0  # 默认返回1.0

        # 如果是港币，需要USDHKD.FXCM和USDCNH.FXCM两个汇率
        elif currency == '港币':
            # 查找USDHKD.FXCM汇率
            usdhkd_row = net_value_df[(net_value_df['代码'] == 'USDHKD.FXCM') & (net_value_df['日期'] == date)]
            usdhkd_rate = None
            if not usdhkd_row.empty and pd.notna(usdhkd_row['净值'].values[0]):
                usdhkd_rate = usdhkd_row['净值'].values[0]
            else:
                # 查找最近日期的USDHKD.FXCM汇率
                usdhkd_df = net_value_df[net_value_df['代码'] == 'USDHKD.FXCM'].sort_values(by='日期', ascending=False)
                for _, row in usdhkd_df.iterrows():
                    if row['日期'] <= date and pd.notna(row['净值']):
                        usdhkd_rate = row['净值']
                        break

            # 查找USDCNH.FXCM汇率
            usdcnh_row = net_value_df[(net_value_df['代码'] == 'USDCNH.FXCM') & (net_value_df['日期'] == date)]
            usdcnh_rate = None
            if not usdcnh_row.empty and pd.notna(usdcnh_row['净值'].values[0]):
                usdcnh_rate = usdcnh_row['净值'].values[0]
            else:
                # 查找最近日期的USDCNH.FXCM汇率
                usdcnh_df = net_value_df[net_value_df['代码'] == 'USDCNH.FXCM'].sort_values(by='日期', ascending=False)
                for _, row in usdcnh_df.iterrows():
                    if row['日期'] <= date and pd.notna(row['净值']):
                        usdcnh_rate = row['净值']
                        break

            # 如果两个汇率都找到了，计算港币到人民币的汇率
            if usdhkd_rate is not None and usdcnh_rate is not None:
                return usdcnh_rate / usdhkd_rate
            else:
                return 1.0  # 默认返回1.0

        else:
            return 1.0  # 其他币种默认返回1.0

    # ================= 开始处理计算金额数据 =================

    # 向量化批量获取汇率，一行完成所有行的汇率匹配，效率拉满
    current_batch_df['汇率'] = current_batch_df.apply(lambda x: get_exchange_rate(x['币种'], x['日期']), axis=1)

    # 向量化列运算：计算金额 = 计算金额(本币) * 汇率，空值保留pd.NA，保留2位小数
    current_batch_df['计算金额'] = (current_batch_df['计算金额(本币)'] * current_batch_df['汇率']).where(
        current_batch_df['汇率'].notna(), pd.NA).round(2)

    current_batch_df.drop(columns=['汇率'], inplace=True)

    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 计算金额处理成功")

    # ================= 结束处理计算金额数据 =================

    # ================= 开始处理日收益数据 =================

    def calculate_daily_income_rmb(row):
        # 所有字段纯数值运算，无任何查询，极致高效
        current_amount = row['计算金额']
        sell_amount = row.get('卖出金额_rmb', 0.0)
        dividend_amount = row.get('现金分红金额_rmb', 0.0)
        previous_amount = row['前日计算金额']
        buy_amount = row.get('买入金额_rmb', 0.0)
        buy_fee = row.get('买入手续费_rmb', 0.0)
        sell_fee = row.get('卖出手续费_rmb', 0.0)
        dividend_fee = row.get('现金分红手续费_rmb', 0.0)
        cal_ratio = row.get('计算比例', 1.0)

        # 最终精准公式
        daily_income = (current_amount + (sell_amount + dividend_amount) * cal_ratio -
                        (buy_amount + buy_fee + sell_fee + dividend_fee) * cal_ratio - previous_amount)

        # 修改后的返回逻辑：空值返回0.0，非空则四舍五入，全部转为标准float64
        if pd.isna(daily_income):
            return 0.0
        else:
            return round(daily_income, 2)

    current_batch_df['汇率'] = current_batch_df.apply(lambda x: get_exchange_rate(x['币种'], x['日期']), axis=1)

    # 固定分组关键字段【账户+持有人+代码+清仓次数】- 强绑定，永不串户
    group_keys = ['账户', '持有人', '代码', '清仓次数']
    date_col = '日期'

    # 第一步：合并持仓表，与你的原代码逻辑完全一致，无改动
    if pre_investment_summary_df.empty:
        current_batch_merged_df = current_batch_df.copy()
    elif current_batch_df.empty:
        current_batch_merged_df = pre_investment_summary_df.copy()
    else:
        current_batch_merged_df = pd.concat([pre_investment_summary_df, current_batch_df], ignore_index=True)

    # 基础预处理：统一日期格式（去时分秒），彻底避免日期匹配失败，必须执行
    current_batch_merged_df[date_col] = current_batch_merged_df[date_col].dt.normalize()
    current_batch_df[date_col] = current_batch_df[date_col].dt.normalize()
    investment_records_df[date_col] = investment_records_df[date_col].dt.normalize()

    # 核心步骤1：生成【绝对精准的前日数据】- 持仓表原生计算，这是唯一的标准前日日期
    # 排序→分组→下移，生成的【前日日期/前日计算金额】是100%准确的，是所有前日数据的匹配基准
    current_batch_merged_df = current_batch_merged_df.sort_values(group_keys + [date_col]).reset_index(drop=True)
    current_batch_merged_df['前日日期'] = current_batch_merged_df.groupby(group_keys)[date_col].shift(1)
    current_batch_merged_df['前日计算金额'] = current_batch_merged_df.groupby(group_keys)['计算金额'].shift(
        1).fillna(0.0)

    # 把精准的前日数据匹配到主表
    invest_pre_data = current_batch_merged_df[group_keys + [date_col, '前日日期', '前日计算金额']].copy()
    current_batch_df = pd.merge(current_batch_df, invest_pre_data,
                                on=group_keys + [date_col],
                                how='left').fillna({'前日计算金额': 0.0})

    # 核心步骤2：预处理交易记录表 - 聚合所有交易数据，生成【当日交易全量数据】
    records_agg = investment_records_df.groupby(group_keys + [date_col, '操作']).agg(
        金额_sum=('金额', 'sum'),
        手续费_sum=('手续费', 'sum')
    ).reset_index()

    # 透视转列，买入/卖出/分红转成独立列，无数据则填充0
    daily_trade = records_agg.pivot_table(
        index=group_keys + [date_col],
        columns='操作',
        values=['金额_sum', '手续费_sum'],
        fill_value=0.0
    )
    daily_trade.columns = [f'{col[1]}_{col[0]}' for col in daily_trade.columns]
    daily_trade = daily_trade.reset_index()

    # 重命名为业务字段名，简洁无歧义
    daily_trade.rename(columns={
        '现金分红_金额_sum': '现金分红金额',
        '买入_金额_sum': '买入金额',
        '卖出_金额_sum': '卖出金额',
        '买入_手续费_sum': '买入手续费',
        '卖出_手续费_sum': '卖出手续费',
        '现金分红_手续费_sum': '现金分红手续费'
    }, inplace=True)

    # 匹配当日交易数据到主表
    current_batch_df = pd.merge(current_batch_df, daily_trade,
                                on=group_keys + [date_col],
                                how='left').fillna({
        '现金分红金额': 0.0, '买入金额': 0.0, '买入手续费': 0.0, '卖出手续费': 0.0, '现金分红手续费': 0.0
    })

    # 逻辑：基于持仓表已经算好的【前日日期】，去交易表中精准匹配对应日期的卖出金额+手续费
    # 关键点：匹配条件 = 账户+持有人+代码+清仓次数 + 前日日期，四重强校验，日期绝对对齐
    pre_sell_trade = daily_trade[group_keys + [date_col]].copy()

    # 给交易表的卖出数据 重命名日期列为【前日日期】，用于和主表的前日日期做等值匹配
    pre_sell_trade.rename(columns={date_col: '前日日期'}, inplace=True)

    # 精准匹配：主表的【前日日期】 ↔ 交易表的【前日日期】，卖出数据完美对齐
    current_batch_df = pd.merge(
        current_batch_df, pre_sell_trade,
        on=group_keys + ['前日日期'],  # 核心匹配逻辑修改点
        how='left'
    ).fillna({'卖出金额': 0.0, '卖出手续费': 0.0})

    # 重命名精准匹配后的前日卖出字段，区分当日/前日，无任何歧义
    current_batch_df.rename(columns={
        '卖出金额': '卖出金额',
        '卖出手续费': '卖出手续费'
    }, inplace=True)

    # 检查并计算人民币金额相关字段
    if '买入金额' in current_batch_df.columns and '汇率' in current_batch_df.columns:
        current_batch_df['买入金额_rmb'] = current_batch_df['买入金额'] * current_batch_df['汇率'].fillna(1.0)

    if '卖出金额' in current_batch_df.columns and '汇率' in current_batch_df.columns:
        current_batch_df['卖出金额_rmb'] = current_batch_df['卖出金额'] * current_batch_df['汇率'].fillna(1.0)

    if '现金分红金额' in current_batch_df.columns and '汇率' in current_batch_df.columns:
        current_batch_df['现金分红金额_rmb'] = current_batch_df['现金分红金额'] * current_batch_df['汇率'].fillna(1.0)

    if '买入手续费' in current_batch_df.columns and '汇率' in current_batch_df.columns:
        current_batch_df['买入手续费_rmb'] = current_batch_df['买入手续费'] * current_batch_df['汇率'].fillna(1.0)

    if '卖出手续费' in current_batch_df.columns and '汇率' in current_batch_df.columns:
        current_batch_df['卖出手续费_rmb'] = current_batch_df['卖出手续费'] * current_batch_df['汇率'].fillna(1.0)

    if '现金分红手续费' in current_batch_df.columns and '汇率' in current_batch_df.columns:
        current_batch_df['现金分红手续费_rmb'] = current_batch_df['现金分红手续费'] * current_batch_df['汇率'].fillna(
            1.0)

    # 计算日收益
    current_batch_df.loc[:, '日收益'] = current_batch_df.apply(calculate_daily_income_rmb, axis=1)

    # 清理临时列，只保留业务核心字段，表结构整洁
    temp_columns = ['汇率', '前日日期', '前日计算金额', '买入金额', '买入手续费', '卖出手续费', '卖出金额', '卖出手续费', '现金分红金额', '现金分红手续费',
                    '买入金额_rmb', '买入手续费_rmb', '卖出金额_rmb', '卖出手续费_rmb', '现金分红金额_rmb', '现金分红手续费_rmb']
    drop_cols = [col for col in temp_columns if col in current_batch_df.columns]
    current_batch_df.drop(columns=drop_cols, inplace=True)

    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 日收益处理成功")

    # ================= 结束处理日收益数据 =================

    # ================= 开始处理累计收益数据 =================

    # 前置准备 & 核心参数配置
    # 1. 按日期升序排序，保证计算顺序正确
    current_batch_df = current_batch_df.sort_values(by='日期', ascending=True).reset_index(drop=True)

    # 2. 给表填充默认值，避免NaN干扰计算（仅填充累计收益列的NaN为0，保留0值本身）
    current_batch_df['累计收益'] = current_batch_df['累计收益'].fillna(0.0)

    # 核心分组关键字段【严格隔离清仓批次，必选】
    group_keys = ['账户', '持有人', '代码', '清仓次数']
    sort_keys = group_keys + ['日期']

    # ========== 强制统一日期格式 + 过滤日期空值 【根治类型冲突报错】 ==========
    # 1. 强制将两个表的日期列转为datetime格式，无法转换的设为NaT，再过滤掉所有空日期
    current_batch_df['日期'] = pd.to_datetime(current_batch_df['日期'], errors='coerce')
    current_batch_df = current_batch_df[current_batch_df['日期'].notna()].reset_index(drop=True)

    # 2. 交易记录表同样处理，重中之重！！！
    investment_records_df['日期'] = pd.to_datetime(investment_records_df['日期'], errors='coerce')
    investment_records_df = investment_records_df[investment_records_df['日期'].notna()].reset_index(drop=True)
    # print(investment_records_df.columns)
    # 步骤1：预处理交易记录表 investment_records_df，聚合原始交易数据
    records_agg = investment_records_df.groupby(group_keys + ['日期', '操作', '币种']).agg({
        '金额': 'sum',
        '手续费': 'sum'
    }).reset_index().fillna(0.0)

    # 步骤2：透视表转列 - 买入/卖出/现金分红 金额+手续费转独立列，无操作则为0
    amount_pivot = records_agg.pivot_table(
        index=group_keys + ['日期', '币种'],
        columns='操作',
        values='金额',
        fill_value=0.0
    ).reset_index()
    amount_pivot['买入'] = amount_pivot.get('买入', 0.0)
    amount_pivot['卖出'] = amount_pivot.get('卖出', 0.0)
    amount_pivot['现金分红'] = amount_pivot.get('现金分红', 0.0)

    fee_pivot = records_agg.pivot_table(
        index=group_keys + ['日期', '币种'],
        columns='操作',
        values='手续费',
        fill_value=0.0
    ).reset_index()
    fee_pivot['买入'] = fee_pivot.get('买入', 0.0)
    fee_pivot['卖出'] = fee_pivot.get('卖出', 0.0)
    fee_pivot['现金分红'] = fee_pivot.get('现金分红', 0.0)
    fee_pivot['总手续费'] = fee_pivot['买入'] + fee_pivot['卖出'] + fee_pivot['现金分红']

    # 合并金额+手续费数据
    records_calc = pd.merge(
        amount_pivot,
        fee_pivot[group_keys + ['日期', '总手续费']],
        on=group_keys + ['日期'],
        how='left'
    ).fillna(0.0)

    # 生成【交易表+主表】的完整日期并集
    # 彻底解决：current_batch_df最小日期 > investment_records_df最小日期 导致的前期累计值为0 + 日期筛选失效问题
    full_date_list = []

    # 遍历每一个【账户+持有人+代码+清仓次数】分组
    for gp_key, gb in current_batch_df.groupby(group_keys):
        # 提取当前分组的基础信息
        group_info = gb[group_keys].drop_duplicates().iloc[0]

        # 精准筛选【当前分组】在交易表中的所有数据
        filter_trade = (
                (records_calc['账户'] == group_info['账户']) &
                (records_calc['持有人'] == group_info['持有人']) &
                (records_calc['代码'] == group_info['代码']) &
                (records_calc['清仓次数'] == group_info['清仓次数'])
        )

        # 提取两个表的日期 + 去重 + 过滤空值
        trade_dates = records_calc[filter_trade]['日期'].dropna().unique()
        main_dates = gb['日期'].dropna().unique()

        # 合并两个表的日期 → 日期并集 + 排序 → 得到完整无断层的日期序列
        all_dates = pd.Series(list(set(trade_dates) | set(main_dates))).dropna().sort_values().tolist()

        # 生成该分组的完整日期表
        date_df = pd.DataFrame({'日期': all_dates})
        date_df['账户'] = group_info['账户']
        date_df['持有人'] = group_info['持有人']
        date_df['代码'] = group_info['代码']
        date_df['清仓次数'] = group_info['清仓次数']
        full_date_list.append(date_df)

    # 生成【交易表+主表】的完整日期并集
    full_date_df = pd.concat(full_date_list, ignore_index=True)

    # 左关联交易数据 → 补全所有日期行，无操作则金额/手续费为0
    records_calc = pd.merge(full_date_df, records_calc, on=group_keys + ['日期'], how='left')

    # 对 '币种' 列按 '代码' 分组进行前向填充
    records_calc['币种'] = records_calc.groupby('代码')['币种'].fillna(method='ffill')

    # 对其他列填充 0
    records_calc = records_calc.fillna(0)

    records_calc['汇率'] = records_calc.apply(lambda x: get_exchange_rate(x['币种'], x['日期']), axis=1)

    # 排序+连续累计求和 【此时排序绝对无报错】
    # 规则：1.有操作 → 累计值=前日值+当日值  2.无操作 → 累计值=前日值  3.历史交易 → 自动带入前期累计值
    records_calc['买入金额_rmb'] = records_calc['买入'] * records_calc['汇率']
    records_calc['卖出金额_rmb'] = records_calc['卖出'] * records_calc['汇率']
    records_calc['现金分红金额_rmb'] = records_calc['现金分红'] * records_calc['汇率']
    records_calc['手续费金额_rmb'] = records_calc['总手续费'] * records_calc['汇率']

    records_calc = records_calc.sort_values(sort_keys, ascending=True)
    records_calc['累计买入金额_rmb'] = records_calc.groupby(group_keys)['买入金额_rmb'].cumsum().round(2)
    records_calc['累计卖出金额_rmb'] = records_calc.groupby(group_keys)['卖出金额_rmb'].cumsum().round(2)
    records_calc['累计现金分红金额_rmb'] = records_calc.groupby(group_keys)['现金分红金额_rmb'].cumsum().round(2)
    records_calc['累计手续费金额_rmb'] = records_calc.groupby(group_keys)['手续费金额_rmb'].cumsum().round(2)

    # 精准匹配回主表，只保留主表需要的日期
    merge_cols = group_keys + ['日期']
    current_batch_df = pd.merge(
        current_batch_df,
        records_calc[merge_cols + ['累计买入金额_rmb', '累计卖出金额_rmb', '累计现金分红金额_rmb', '累计手续费金额_rmb']],
        on=merge_cols,
        how='left'
    )

    # 仅对交易相关列填充0，保持净值列的原始状态
    fill_columns = [
        '累计买入金额_rmb', '累计卖出金额_rmb', '累计现金分红金额_rmb', '累计手续费金额_rmb'
    ]

    # 确保只填充存在的列
    existing_fill_columns = [col for col in fill_columns if col in current_batch_df.columns]
    current_batch_df[existing_fill_columns] = current_batch_df[existing_fill_columns].fillna(0.0)

    current_batch_df['累计收益'] = (current_batch_df['计算金额'] + (
                current_batch_df['累计卖出金额_rmb'] + current_batch_df['累计现金分红金额_rmb']
                - current_batch_df['累计买入金额_rmb'] - current_batch_df['累计手续费金额_rmb'])
                                    * current_batch_df['计算比例'])

    current_batch_df.drop(
        columns=['累计买入金额_rmb', '累计卖出金额_rmb', '累计现金分红金额_rmb', '累计手续费金额_rmb'],
        inplace=True)

    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 累计收益处理成功")

    # ================ 结束处理累计收益数据 =================

    # ================= 开始处理年化收益率（本币）和年化收益率数据 =================

    # 固定匹配关键字段
    match_keys = ['账户', '持有人', '代码', '清仓次数']
    date_col = '日期'
    cash_col = '计算金额(本币)'
    cash_col_rmb = '计算金额'
    amt_col = '金额'
    fee_col = '手续费'
    op_col = '操作'
    cal_ratio = '计算比例'

    # 核心绝杀：暴力遍历+无限步长+三重求解（必出结果）
    def npv(rate, cashflows, dates):
        """原生NPV，兼容极端负收益率"""
        if not cashflows or not dates:
            return 0.0
        start_date = dates[0]
        npv_val = 0.0
        for cf, dt in zip(cashflows, dates):
            days_diff = (dt - start_date).days
            # 防止 (1+rate) 为0的数学错误
            denominator = (1 + rate) ** (days_diff / 365.0) if (1 + rate) != 0 else 1e-9
            npv_val += cf / denominator
        return npv_val

    def force_xirr(cashflows, dates, tol=1e-10, max_iter=5000):
        """
        暴力求解XIRR：针对超短周期+极窄负收益区间的终极方案
        核心逻辑：1. 暴力遍历负收益区间 2. 牛顿法精修 3. 二分法兜底
        """
        # 步骤1：暴力遍历负收益区间（步长0.001，覆盖-0.99~0的所有可能值）
        # 这一步是绝杀！直接遍历每一个可能的收益率，步长0.001，确保不跳过任何解
        for rate in [-round(x * 0.001, 3) for x in range(0, 990)]:
            npv_val = npv(rate, cashflows, dates)
            if abs(npv_val) < tol:
                return rate

        # 步骤2：牛顿法精修（针对遍历后接近真实解的值）
        guess_list = [-0.8, -0.75, -0.7, -0.65, -0.6, -0.55, -0.5, -0.45, -0.4]
        for guess in guess_list:
            rate = guess
            for _ in range(max_iter):
                npv_val = npv(rate, cashflows, dates)
                if abs(npv_val) < tol:
                    return rate
                delta = 1e-8
                npv_deriv = (npv(rate + delta, cashflows, dates) - npv_val) / delta
                if npv_deriv == 0 or abs(npv_deriv) < 1e-12:
                    break
                rate -= npv_val / npv_deriv
                # 严格限制区间，防止发散
                if not (-0.99 < rate < 10):
                    break
            if abs(npv(rate, cashflows, dates)) < tol:
                return rate

        # 步骤3：二分法终极兜底（针对所有极端场景）
        low, high = -0.99, 10.0
        for _ in range(max_iter):
            mid = (low + high) / 2
            npv_mid = npv(mid, cashflows, dates)
            if abs(npv_mid) < tol:
                return mid
            if npv_mid * npv(low, cashflows, dates) < 0:
                high = mid
            else:
                low = mid

        return pd.NA

    # 预处理交易表，创建现金流数据
    trade_df = investment_records_df.copy()
    trade_df[date_col] = trade_df[date_col].dt.normalize().dt.date
    trade_df = trade_df[trade_df[op_col].isin(['买入', '卖出', '现金分红'])].copy()

    # 本币现金流计算
    trade_df['现金流'] = 0.0
    trade_df.loc[trade_df[op_col] == '买入', '现金流'] = -(trade_df[amt_col].fillna(0) + trade_df[fee_col].fillna(0)) * trade_df[cal_ratio]
    trade_df.loc[trade_df[op_col] == '卖出', '现金流'] = (trade_df[amt_col].fillna(0) - trade_df[fee_col].fillna(0)) * trade_df[cal_ratio]
    trade_df.loc[trade_df[op_col] == '现金分红', '现金流'] = trade_df[amt_col].fillna(0) * trade_df[cal_ratio]
    trade_df = trade_df[trade_df['现金流'] != 0].copy()

    # 创建本币现金流字典
    trade_df_base = trade_df.copy()
    trade_group_dict_base = {}
    for g_key, g_df in trade_df_base.groupby(match_keys):
        g_df_merge = g_df.groupby(date_col)['现金流'].sum().reset_index()
        g_df_merge = g_df_merge[g_df_merge['现金流'] != 0].sort_values(by=date_col).reset_index(drop=True)
        trade_group_dict_base[g_key] = g_df_merge

    # 创建人民币现金流字典
    trade_df_rmb = trade_df.copy()
    # print(trade_df['日期'].dtypes)
    # print(trade_df_rmb['日期'].dtypes)
    # 修改日期类型，否则计算汇率时报错
    trade_df_rmb['日期'] = pd.to_datetime(trade_df_rmb['日期'], errors='coerce')

    trade_df_rmb['汇率'] = trade_df_rmb.apply(lambda x: get_exchange_rate(x['币种'], x['日期']), axis=1)
    trade_df_rmb['现金流人民币'] = trade_df_rmb['现金流'] * trade_df_rmb['汇率']
    trade_df_rmb = trade_df_rmb.drop(columns=['现金流', '汇率']).rename(columns={'现金流人民币': '现金流'})

    # 再次修改日期类型，否则计算XIRR时报错
    trade_df_rmb['日期'] = trade_df_rmb['日期'].dt.normalize().dt.date

    trade_group_dict_rmb = {}
    for g_key, g_df in trade_df_rmb.groupby(match_keys):
        g_df_merge = g_df.groupby(date_col)['现金流'].sum().reset_index()
        g_df_merge = g_df_merge[g_df_merge['现金流'] != 0].sort_values(by=date_col).reset_index(drop=True)
        trade_group_dict_rmb[g_key] = g_df_merge

    # 定义计算函数（移到外部）
    def calc_xirr_base(row):
        # 本币XIRR计算逻辑
        curr_g_key = (row['账户'], row['持有人'], row['代码'], row['清仓次数'])
        curr_date = row[date_col].normalize().date()
        curr_end_cash = row[cash_col]

        if curr_g_key not in trade_group_dict_base:
            return pd.NA

        g_df = trade_group_dict_base[curr_g_key]
        filter_df = g_df[g_df[date_col] <= curr_date]
        if filter_df.empty:
            return pd.NA

        cashflows = filter_df['现金流'].tolist()
        dates = filter_df[date_col].tolist()

        if pd.notna(curr_end_cash):
            cashflows.append(float(curr_end_cash))
            dates.append(curr_date)
            if len(dates) >= 2 and dates[-1] == dates[-2]:
                cashflows[-2] = cashflows[-2] + cashflows[-1]
                cashflows.pop(-1)
                dates.pop(-1)

        if len(cashflows) < 2:
            return pd.NA

        try:
            xirr_rate = force_xirr(cashflows, dates)
            if pd.notna(xirr_rate) and -0.99 < xirr_rate < 10:
                return round(xirr_rate, 4)
            return pd.NA
        except Exception as e:
            print(f"异常数据：日期={dates} 现金流={cashflows} 异常={e}")
            return pd.NA

    def calc_xirr_rmb(row):
        # 人民币XIRR计算逻辑
        curr_g_key = (row['账户'], row['持有人'], row['代码'], row['清仓次数'])
        curr_date = row[date_col].normalize().date()
        curr_end_cash = row[cash_col_rmb]

        if curr_g_key not in trade_group_dict_rmb:
            return pd.NA

        g_df = trade_group_dict_rmb[curr_g_key]
        filter_df = g_df[g_df[date_col] <= curr_date]
        if filter_df.empty:
            return pd.NA

        cashflows = filter_df['现金流'].tolist()
        dates = filter_df[date_col].tolist()

        if pd.notna(curr_end_cash):
            cashflows.append(float(curr_end_cash))
            dates.append(curr_date)
            if len(dates) >= 2 and dates[-1] == dates[-2]:
                cashflows[-2] = cashflows[-2] + cashflows[-1]
                cashflows.pop(-1)
                dates.pop(-1)

        if len(cashflows) < 2:
            return pd.NA

        try:
            xirr_rate = force_xirr(cashflows, dates)
            if pd.notna(xirr_rate) and -0.99 < xirr_rate < 10:
                return round(xirr_rate, 4)
            return pd.NA
        except Exception as e:
            print(f"异常数据：日期={dates} 现金流={cashflows} 异常={e}")
            return pd.NA

    # 主执行
    current_batch_df[date_col] = pd.to_datetime(current_batch_df[date_col])
    current_batch_df['年化收益率(本币)'] = current_batch_df.apply(lambda row: calc_xirr_base(row), axis=1) * 100
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 年化收益率（本币）处理成功")

    current_batch_df['年化收益率'] = current_batch_df.apply(lambda row: calc_xirr_rmb(row), axis=1) * 100
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 年化收益率处理成功")


    # sys.exit(0)
    # ================= 结束处理年化收益率（本币）和年化收益率数据 =================


    # ================= 开始写入数据库 =================

    # current_batch_df.to_excel('current_batch_df.xlsx', index=False)
    # print(current_batch_df)
    # sys.exit(0)

    # 检查current_batch_df是否为空
    if current_batch_df.empty:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 没有新增数据，跳过写入数据库操作")
    else:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 存在净值为空的行，开始更新，本次处理 {len(current_batch_df)} 条记录...")

        # 批量更新净值数据（使用参数化查询）
        try:
            # 准备批量更新的数据
            update_data = []
            for idx, row in current_batch_df.iterrows():
                # 确保日期为 datetime 类型后再格式化
                date_str = row['日期'].strftime('%Y%m%d') if isinstance(row['日期'], datetime) else row['日期']

                # 定义参数，并处理 nan 值
                params = {
                    'net_value': row['净值'] if not pd.isna(row['净值']) else None,  # 将 nan 替换为 None
                    'code': row['代码'],
                    'date': date_str,  # 使用格式化后的日期字符串
                    'account': row['账户'],
                    'cal_net_value': row['计算净值'] if not pd.isna(row['计算净值']) else None,  # 修改：处理NaN值
                    'cal_sum': row['计算金额(本币)'] if not pd.isna(row['计算金额(本币)']) else None,  # 将 nan 替换为 None
                    'day_return': row['日收益(本币)'] if not pd.isna(row['日收益(本币)']) else None,  # 修改：处理NaN值
                    'all_return': row['累计收益(本币)'] if not pd.isna(row['累计收益(本币)']) else None,  # 修改：处理NaN值
                    'xirr': row['年化收益率(本币)'] if not pd.isna(row['年化收益率(本币)']) else None,
                    'holder': row['持有人'],
                    # 新增字段
                    'cal_amount': row['计算金额'] if not pd.isna(row['计算金额']) else None,
                    'daily_income': row['日收益'] if not pd.isna(row['日收益']) else None,
                    'cumulative_income': row['累计收益'] if not pd.isna(row['累计收益']) else None,
                    # 新增年化收益率字段
                    'annual_return': row['年化收益率'] if not pd.isna(row['年化收益率']) else None
                }
                update_data.append(params)

            # 更新SQL语句以包含XIRR字段，使用反引号包围含有特殊字符的列名
            sql = text("""UPDATE investment_summary 
                        SET 净值 = :net_value,
                            计算净值 = :cal_net_value,
                            `计算金额(本币)` = :cal_sum,
                            `日收益(本币)` = :day_return,
                            `累计收益(本币)` = :all_return,
                            `年化收益率(本币)` = :xirr,
                            `计算金额` = :cal_amount,
                            `日收益` = :daily_income,
                            `累计收益` = :cumulative_income,
                            `年化收益率` = :annual_return
                        WHERE 代码 = :code
                          AND 日期 = :date
                          AND 账户 = :account
                          AND 持有人 = :holder
                        """)

            # 执行更新，每次更新前重新建立连接
            retry_count = 0
            max_retries = 3

            while retry_count < max_retries:
                try:
                    # 重新创建引擎连接以防止连接超时，增加连接参数
                    # 修改：使用新的连接方式避免事务问题
                    batch_engine = create_engine(
                        db_config,
                        pool_recycle=3600,
                        pool_pre_ping=True,
                        connect_args={
                            "connect_timeout": 60,
                            "read_timeout": 60,
                            "write_timeout": 60
                        }
                    )
                    # 使用session来确保事务正确处理
                    Session = sessionmaker(bind=batch_engine)
                    session = Session()

                    try:
                        session.execute(sql, update_data)
                        session.commit()
                        break  # 成功执行则跳出重试循环
                    except Exception as e:
                        session.rollback()
                        raise e
                    finally:
                        session.close()
                        batch_engine.dispose()

                except Exception as e:
                    retry_count += 1
                    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 数据更新第 {retry_count} 次重试失败: {e}")
                    if retry_count >= max_retries:
                        raise  # 达到最大重试次数后抛出异常
                    time.sleep(5)  # 等待5秒后重试

            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 本次处理的 {len(current_batch_df)} 条记录更新完成")

        except Exception as e:
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 更新失败: {e}")
            raise

# 记录程序结束时间
end_time = time.time()

# 计算总耗时
total_time = end_time - start_time

# 将耗时转换为分秒格式，只显示到秒
total_time_str = str(timedelta(seconds=int(total_time)))

# 打印程序运行耗时
print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ---update_investment_summary_value运行结束，耗时: {total_time_str}---")