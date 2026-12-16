import pandas as pd


RMB_GROUP_KEYS = ['账户', '持有人', '代码', '清仓次数']
RMB_DATE_COL = '日期'
RMB_AMOUNT_COL = '计算金额(人民币)'
RMB_JOIN_KEYS = ['账户', '持有人', '代码', '日期', '清仓次数']


def select_pending_rmb_snapshots(base_df, rmb_df):
    """筛选需要（重新）计算人民币快照的记录。

    触发条件：
    1. base 表有但 RMB 表没有（新增日期/组合）
    2. RMB 表中净值(人民币)为 NULL 或 0（首次计算或异常）
    3. base 表数量与 RMB 表数量不一致（交易导入后持仓变化，RMB 数据变 stale）
    """
    base = base_df[base_df['计算金额(本币)'].notna()].copy()
    rmb = rmb_df.copy()

    # RMB 表为空时，所有 base 记录都需要处理
    rmb_cols = RMB_JOIN_KEYS + ['净值(人民币)', '数量']
    if rmb.empty:
        return base

    merged = base.merge(
        rmb[rmb_cols],
        on=RMB_JOIN_KEYS,
        how='left',
        indicator=True,
        suffixes=('', '_rmb'),
    )

    # 数量不一致 = base 已更新但 RMB 未更新（例如交易导入后持仓变化）
    # 使用 fillna 防止 NULL 值导致比较结果为 pd.NA 而被静默跳过
    stale_quantity = (
        (merged['_merge'] == 'both') &
        merged['净值(人民币)'].notna() &
        (merged['净值(人民币)'] != 0) &
        (merged['数量'].fillna(-1) != merged['数量_rmb'].fillna(-2))
    )

    pending = merged[
        (merged['_merge'] == 'left_only') |
        (merged['净值(人民币)'].isna()) |
        (merged['净值(人民币)'] == 0) |
        stale_quantity
    ].drop(columns=['_merge'])

    # 清理临时列
    extra_cols = [c for c in pending.columns if c.endswith('_rmb')]
    if extra_cols:
        pending = pending.drop(columns=extra_cols)

    return pending


def attach_previous_rmb_snapshot_context(current_df, previous_df, group_keys=None, date_col=RMB_DATE_COL):
    """Append prior RMB snapshots so first incremental rows can see previous amount."""
    group_keys = group_keys or RMB_GROUP_KEYS
    current = current_df.copy()
    current['_to_write'] = True

    if previous_df is not None and not previous_df.empty:
        previous = previous_df.copy()
        previous['_to_write'] = False
        combined = pd.concat([previous, current], ignore_index=True, sort=False)
    else:
        combined = current

    combined[date_col] = pd.to_datetime(combined[date_col], errors='coerce')
    combined = combined[combined[date_col].notna()].reset_index(drop=True)
    combined = combined.sort_values(group_keys + [date_col]).reset_index(drop=True)
    combined['前日计算金额'] = combined.groupby(group_keys)[RMB_AMOUNT_COL].shift(1).fillna(0.0)
    return combined
