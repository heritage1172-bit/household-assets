"""快照计算共享工具 — 日交易汇总、现金流、累计收益、merge_asof 工具"""

import pandas as pd


# ---------------------------------------------------------------------------
# 日交易汇总
# ---------------------------------------------------------------------------

def build_total_fee_by_date(records_agg, group_keys, date_col):
    return (
        records_agg.groupby(group_keys + [date_col], as_index=False)['手续费']
        .sum()
        .rename(columns={'手续费': '总手续费'})
    )


def build_daily_trade_summary(trade_agg, group_keys, date_col):
    amount_pivot = trade_agg.pivot_table(
        index=group_keys + [date_col],
        columns='操作',
        values='金额',
        fill_value=0.0
    ).reset_index()
    amount_pivot['买入金额'] = amount_pivot.get('买入', 0.0)
    amount_pivot['卖出金额'] = amount_pivot.get('卖出', 0.0)
    amount_pivot['分红金额'] = amount_pivot.get('现金分红', 0.0)

    total_fee_by_date = build_total_fee_by_date(trade_agg, group_keys, date_col)
    return pd.merge(
        amount_pivot[group_keys + [date_col, '买入金额', '卖出金额', '分红金额']],
        total_fee_by_date,
        on=group_keys + [date_col],
        how='left'
    ).fillna(0.0)


def calculate_trade_cashflows(trade_df):
    cashflow_df = trade_df.copy()
    cashflow_df['现金流'] = -cashflow_df['手续费'].fillna(0)

    buy_mask = cashflow_df['操作'] == '买入'
    cashflow_df.loc[buy_mask, '现金流'] -= cashflow_df.loc[buy_mask, '金额'].fillna(0)

    income_mask = cashflow_df['操作'].isin(['卖出', '现金分红'])
    cashflow_df.loc[income_mask, '现金流'] += cashflow_df.loc[income_mask, '金额'].fillna(0)

    return cashflow_df[cashflow_df['现金流'] != 0].copy()


# ---------------------------------------------------------------------------
# merge_asof 工具
# ---------------------------------------------------------------------------

def safe_merge_asof_by_currency(left_df, right_df, on='日期', by='币种',
                                direction='backward', default_rate=1.0):
    """安全的 merge_asof，按币种分组处理，避免 pandas 2.2 by 列不含匹配组时报错"""
    result_parts = []
    for currency, group in left_df.groupby(by):
        rate_subset = right_df[right_df[by] == currency].sort_values(on)
        if rate_subset.empty:
            group = group.copy()
            group[on] = pd.to_datetime(group[on], errors='coerce')
            group['汇率'] = default_rate
            result_parts.append(group)
        else:
            group = group.sort_values(on)
            rate_subset = rate_subset[[on, '汇率']]
            merged = pd.merge_asof(group, rate_subset, on=on, direction=direction)
            result_parts.append(merged)
    if not result_parts:
        return left_df
    return pd.concat(result_parts, ignore_index=True)


# ---------------------------------------------------------------------------
# 累计收益计算
# ---------------------------------------------------------------------------

def compute_cumulative_return(snapshot_df, trade_df, group_keys, date_col,
                              merge_cols, amount_col, col_suffix):
    """计算累计收益并附加到快照 DataFrame。

    流程：交易数据透视 → cumsum 累计买入/卖出/分红/手续费 →
          按累计收益公式计算「累计收益{col_suffix}」列。

    Parameters
    ----------
    snapshot_df : DataFrame
        快照主表，需含 group_keys、date_col、amount_col、_to_write 列。
    trade_df : DataFrame
        交易记录（已是目标币种），含 group_keys、date_col、操作、金额、手续费。
    group_keys : list
        分组键列表。
    date_col : str
        日期列名。
    merge_cols : list
        合并键 = group_keys + [date_col]。
    amount_col : str
        计算金额列名，如 '计算金额(本币)' 或 '计算金额(人民币)'。
    col_suffix : str
        列名后缀，如 '(本币)' 或 '(人民币)'，中间列和返回列均使用此后缀。

    Returns
    -------
    DataFrame
        更新后的 snapshot_df（中间累计列已移除）。
    """
    return_col = f'累计收益{col_suffix}'
    cum_buy_col = f'累计买入金额{col_suffix}'
    cum_sell_col = f'累计卖出金额{col_suffix}'
    cum_div_col = f'累计现金分红金额{col_suffix}'
    cum_fee_col = f'累计手续费金额{col_suffix}'

    # 初始化累计收益列
    if return_col in snapshot_df.columns:
        snapshot_df[return_col] = snapshot_df[return_col].fillna(0.0)
    else:
        snapshot_df[return_col] = 0.0

    # 重新聚合交易数据（累计收益需要完整的交易日期，不只是有持仓的日期）
    records_agg = trade_df.groupby(group_keys + [date_col, '操作']).agg({
        '金额': 'sum',
        '手续费': 'sum'
    }).reset_index().fillna(0.0)

    # 透视表：金额
    amount_pivot = records_agg.pivot_table(
        index=group_keys + [date_col],
        columns='操作',
        values='金额',
        fill_value=0.0
    ).reset_index()
    amount_pivot['买入'] = amount_pivot.get('买入', 0.0)
    amount_pivot['卖出'] = amount_pivot.get('卖出', 0.0)
    amount_pivot['现金分红'] = amount_pivot.get('现金分红', 0.0)

    total_fee_by_date = build_total_fee_by_date(records_agg, group_keys, date_col)

    # 合并金额和手续费
    records_calc = pd.merge(
        amount_pivot,
        total_fee_by_date,
        on=group_keys + [date_col],
        how='left'
    ).fillna(0.0)

    # 生成【交易表+主表】的完整日期并集
    full_date_list = []
    for gp_key, gb in snapshot_df.groupby(group_keys):
        group_info = gb[group_keys].drop_duplicates().iloc[0]

        filter_trade = (
            (records_calc['账户'] == group_info['账户']) &
            (records_calc['持有人'] == group_info['持有人']) &
            (records_calc['代码'] == group_info['代码']) &
            (records_calc['清仓次数'] == group_info['清仓次数'])
        )

        trade_dates = records_calc[filter_trade]['日期'].dropna().unique()
        main_dates = gb['日期'].dropna().unique()
        all_dates = pd.Series(list(set(trade_dates) | set(main_dates))).dropna().sort_values().tolist()

        date_df = pd.DataFrame({'日期': all_dates})
        date_df['账户'] = group_info['账户']
        date_df['持有人'] = group_info['持有人']
        date_df['代码'] = group_info['代码']
        date_df['清仓次数'] = group_info['清仓次数']
        full_date_list.append(date_df)

    full_date_df = pd.concat(full_date_list, ignore_index=True)

    # 关联交易数据
    records_calc = pd.merge(full_date_df, records_calc, on=group_keys + [date_col], how='left').fillna(0.0)
    records_calc = records_calc.sort_values(group_keys + [date_col], ascending=True)

    # 计算累计金额
    records_calc[cum_buy_col] = records_calc.groupby(group_keys)['买入'].cumsum().round(2)
    records_calc[cum_sell_col] = records_calc.groupby(group_keys)['卖出'].cumsum().round(2)
    records_calc[cum_div_col] = records_calc.groupby(group_keys)['现金分红'].cumsum().round(2)
    records_calc[cum_fee_col] = records_calc.groupby(group_keys)['总手续费'].cumsum().round(2)

    # 匹配回主表
    snapshot_df = pd.merge(
        snapshot_df,
        records_calc[merge_cols + [cum_buy_col, cum_sell_col, cum_div_col, cum_fee_col]],
        on=merge_cols,
        how='left'
    )

    fill_cols = [cum_buy_col, cum_sell_col, cum_div_col, cum_fee_col]
    for col in fill_cols:
        if col in snapshot_df.columns:
            snapshot_df[col] = snapshot_df[col].fillna(0.0)

    # 累计收益公式
    snapshot_df[return_col] = (
        snapshot_df[amount_col] +
        snapshot_df[cum_sell_col] +
        snapshot_df[cum_div_col] -
        snapshot_df[cum_buy_col] -
        snapshot_df[cum_fee_col]
    )

    snapshot_df.drop(columns=fill_cols, inplace=True)
    return snapshot_df
