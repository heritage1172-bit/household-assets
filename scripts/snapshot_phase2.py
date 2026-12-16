"""Phase 2: 价值计算 — 本币和人民币两个阶段的循环处理"""

import pandas as pd
from datetime import datetime
from sqlalchemy import text

from snapshot_calculations import (
    build_daily_trade_summary, build_total_fee_by_date,
    calculate_trade_cashflows, safe_merge_asof_by_currency,
    compute_cumulative_return,
)
from snapshot_xirr import build_xirr_cashflow_lists, make_xirr_calculator


# 通用常量
GROUP_KEYS = ['账户', '持有人', '代码', '清仓次数']
DATE_COL = '日期'
MERGE_COLS = GROUP_KEYS + [DATE_COL]


# ============================================================
# Phase 2 本币
# ============================================================

def run_phase2_local(engine, nav_df, trade_df, exchange_rate_df,
                     nav_max_dates, batch_insert_fn):
    """Phase 2 本币：净值查找 → 日收益 → 累计收益 → XIRR → 写入。

    循环处理 daily_asset_snapshots 中净值为 NULL 或 0 的记录，
    每轮处理一部分直到没有待处理记录或超出最大迭代次数。
    """
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ==================== Phase 2: 价值计算 ====================")

    # ---------- 加载外部数据表 ----------
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Phase 2 外部数据读取完成")

    iteration = 0
    codes_without_nav_confirmed = set()
    _processed_beyond_nav = set()

    while True:
        iteration += 1
        if iteration > 1000:
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 超过最大迭代次数(1000)，强制退出循环")
            break
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] --- 第 {iteration} 轮处理 ---")

        with engine.connect() as conn:
            # 1. 加载净值缺失或为0的行
            new_snapshot_df = pd.read_sql("""
                SELECT 代码, 账户, 持有人, 日期, 名称, 数量, 清仓次数, 投资类型, 投资子类型, 币种
                FROM daily_asset_snapshots
                WHERE `净值` IS NULL OR `净值` = 0
            """, conn)

            # 跳过已确认无 NAV 数据源的代码
            if codes_without_nav_confirmed:
                before_skip = len(new_snapshot_df)
                new_snapshot_df = new_snapshot_df[~new_snapshot_df['代码'].isin(codes_without_nav_confirmed)]
                skipped = before_skip - len(new_snapshot_df)
                if skipped > 0:
                    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 跳过 {skipped} 条已确认无净值数据源的记录（{len(codes_without_nav_confirmed)} 个代码）")

            # 跳过超出 daily_nav 范围的已处理记录
            if not new_snapshot_df.empty:
                _beyond_dt = pd.to_datetime(new_snapshot_df[DATE_COL], errors='coerce')
                _beyond_max = new_snapshot_df['代码'].map(nav_max_dates)
                _beyond_mask = _beyond_max.notna() & (_beyond_dt > _beyond_max)
                if _beyond_mask.any():
                    _beyond_keys = set()
                    for _, _br in new_snapshot_df[_beyond_mask].iterrows():
                        _beyond_keys.add((_br['代码'], pd.Timestamp(_br[DATE_COL]).strftime('%Y-%m-%d')))
                    _new_beyond = _beyond_keys - _processed_beyond_nav

                    if not _new_beyond and _beyond_mask.all():
                        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {_beyond_mask.sum()} 条记录"
                              f"均超出 daily_nav 范围且已处理过，退出循环")
                        conn.close()
                        break

                    if _new_beyond:
                        _processed_beyond_nav.update(_new_beyond)

                    _already_mask = _beyond_mask & ~new_snapshot_df.apply(
                        lambda r, _nb=_new_beyond: (r['代码'], pd.Timestamp(r[DATE_COL]).strftime('%Y-%m-%d')) in _nb,
                        axis=1
                    )
                    if _already_mask.any():
                        new_snapshot_df = new_snapshot_df[~_already_mask]
                        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 跳过 {_already_mask.sum()} 条"
                              f"已处理过的超出 daily_nav 范围记录")

            if new_snapshot_df.empty:
                print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 没有需要处理的净值记录，Phase 2（本币）处理完成")
                conn.close()
                break

            # 分批：数据超过10万行时按代码逐个处理
            if len(new_snapshot_df) > 100000:
                first_code = new_snapshot_df['代码'].iloc[0]
                total_remaining = len(new_snapshot_df)
                new_snapshot_df = new_snapshot_df[new_snapshot_df['代码'] == first_code].copy()
                print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 数据量大（{total_remaining}行），分批处理代码 {first_code}，本次处理 {len(new_snapshot_df)} 行")

            # 2. 获取需要处理的唯一分组
            new_groups = new_snapshot_df[['账户', '持有人', '代码', '清仓次数']].drop_duplicates().reset_index(drop=True)

            # 3. 加载前日数据
            pre_snapshot_df = pd.DataFrame()
            if not new_groups.empty:
                group_conditions = [
                    f"(账户='{r['账户']}' AND 持有人='{r['持有人']}' AND 代码='{r['代码']}' AND 清仓次数={r['清仓次数']})"
                    for _, r in new_groups.iterrows()
                ]
                condition_str = " OR ".join(group_conditions)

                pre_snapshot_df = pd.read_sql(f"""
                    SELECT s1.* FROM daily_asset_snapshots s1
                    INNER JOIN (
                        SELECT 账户, 持有人, 代码, 清仓次数, MAX(日期) as max_date
                        FROM daily_asset_snapshots
                        WHERE ({condition_str})
                          AND `净值` IS NOT NULL
                        GROUP BY 账户, 持有人, 代码, 清仓次数
                    ) s2 ON s1.账户 = s2.账户 AND s1.持有人 = s2.持有人
                         AND s1.代码 = s2.代码 AND s1.清仓次数 = s2.清仓次数
                         AND s1.日期 = s2.max_date
                """, conn)

            # 4. 标记本轮待写入的行
            new_snapshot_df['_to_write'] = True
            if not pre_snapshot_df.empty:
                pre_snapshot_df['_to_write'] = False
                snapshot_df = pd.concat([pre_snapshot_df, new_snapshot_df], ignore_index=True)
            else:
                snapshot_df = new_snapshot_df.copy()

        # 转换日期格式
        snapshot_df[DATE_COL] = pd.to_datetime(snapshot_df[DATE_COL], errors='coerce')
        snapshot_df['代码'] = snapshot_df['代码'].astype(str)
        snapshot_df = snapshot_df[snapshot_df[DATE_COL].notna()].reset_index(drop=True)

        # ---------- 净值查找 ----------
        nav_lookup = nav_df[['代码', '日期', '净值']].dropna(subset=['净值']).drop_duplicates(subset=['代码', '日期'])

        # 保存前日数据已有的净值
        pre_净值 = None
        if '_to_write' in snapshot_df.columns and '净值' in snapshot_df.columns:
            pre_mask = snapshot_df['_to_write'] == False
            if pre_mask.any():
                pre_净值 = snapshot_df.loc[pre_mask, ['账户', '持有人', '代码', '日期', '净值']].copy()

        if '净值' in snapshot_df.columns:
            snapshot_df = snapshot_df.drop(columns=['净值'])

        nav_lookup = nav_lookup.sort_values(['代码', '日期']).reset_index(drop=True)
        snapshot_df = snapshot_df.sort_values(['代码', '日期']).reset_index(drop=True)
        snapshot_df = snapshot_df.merge(nav_lookup, on=['代码', '日期'], how='left')

        # 还原前日数据已有的净值
        if pre_净值 is not None:
            snapshot_df = snapshot_df.merge(pre_净值, on=['账户', '持有人', '代码', '日期'], how='left', suffixes=('', '_pre'))
            null_净值 = snapshot_df['净值'].isna()
            snapshot_df.loc[null_净值, '净值'] = snapshot_df.loc[null_净值, '净值_pre']
            snapshot_df = snapshot_df.drop(columns=['净值_pre'])

        # 交易价格填值
        null_after_pre = snapshot_df['净值'].isna()
        if null_after_pre.any():
            trade_price_df = trade_df[trade_df['操作'].isin(['买入', '卖出', '红利再投'])].copy()
            if not trade_price_df.empty:
                price_agg = trade_price_df.groupby(['代码', '日期']).agg(
                    交易金额=('金额', 'sum'),
                    交易数量=('数量', 'sum')
                ).reset_index()
                price_agg['交易均价'] = (price_agg['交易金额'] / price_agg['交易数量']).round(4)
                price_agg['日期'] = pd.to_datetime(price_agg['日期'])

                snapshot_df = snapshot_df.merge(
                    price_agg[['代码', '日期', '交易均价']],
                    on=['代码', '日期'], how='left'
                )
                null_arr = null_after_pre.values
                price_arr = snapshot_df['交易均价'].notna().values
                trade_fill_mask = null_arr & price_arr
                if trade_fill_mask.any():
                    snapshot_df.loc[trade_fill_mask, '净值'] = snapshot_df.loc[trade_fill_mask, '交易均价']
                    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 交易价格填值："
                          f"{trade_fill_mask.sum()} 条记录通过交易均价获得净值")
                snapshot_df = snapshot_df.drop(columns=['交易均价'])

        # ffill 净值
        snapshot_df['净值'] = snapshot_df.groupby('代码')['净值'].transform(lambda x: x.ffill())
        if '_to_write' in snapshot_df.columns:
            still_null_mask = (snapshot_df['_to_write'] == True) & snapshot_df['净值'].isna()
            if still_null_mask.any():
                null_codes = snapshot_df.loc[still_null_mask, '代码'].unique()
                new_no_nav_codes = set(null_codes) - codes_without_nav_confirmed
                if new_no_nav_codes:
                    codes_without_nav_confirmed.update(new_no_nav_codes)
                print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 提示：{still_null_mask.sum()} 条记录无净值数据源"
                      f"（代码 {list(null_codes)}），净值保持 NULL")
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 净值计算完成")

        # ---------- 计算计算净值 ----------
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 开始计算计算净值...")
        snapshot_df = snapshot_df.sort_values(GROUP_KEYS + [DATE_COL]).reset_index(drop=True)
        snapshot_df['计算净值'] = snapshot_df.groupby(GROUP_KEYS)['净值'].ffill()
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 计算净值计算完成")

        # 超出 daily_nav 范围的记录净值保持 NULL（计算净值已填充用于展示）
        if '_to_write' in snapshot_df.columns:
            _rev_dt = snapshot_df[DATE_COL]
            _rev_max = snapshot_df['代码'].map(nav_max_dates)
            _rev_beyond = (snapshot_df['_to_write'] == True) & _rev_max.notna() & (_rev_dt > _rev_max)
            if _rev_beyond.any():
                snapshot_df.loc[_rev_beyond, '净值'] = pd.NA
                print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {_rev_beyond.sum()} 条记录"
                      f"日期超出 daily_nav 范围，净值保持 NULL（计算净值已填充用于展示）")

        # ---------- 计算金额(本币) ----------
        snapshot_df['计算金额(本币)'] = (snapshot_df['数量'].astype(float) * snapshot_df['计算净值']).where(
            snapshot_df['计算净值'].notna(), pd.NA
        ).round(2)
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 计算金额(本币)计算完成")

        # ---------- 日收益(本币) ----------
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 开始计算日收益(本币)...")

        trade_agg = trade_df.groupby(GROUP_KEYS + [DATE_COL, '操作']).agg({
            '金额': 'sum',
            '手续费': 'sum'
        }).reset_index()

        daily_trade_pivot = build_daily_trade_summary(trade_agg, GROUP_KEYS, DATE_COL)

        snapshot_df = pd.merge(
            snapshot_df, daily_trade_pivot,
            on=GROUP_KEYS + [DATE_COL], how='left'
        ).fillna({
            '分红金额': 0.0, '买入金额': 0.0, '卖出金额': 0.0, '总手续费': 0.0
        })

        snapshot_df = snapshot_df.sort_values(GROUP_KEYS + [DATE_COL]).reset_index(drop=True)
        snapshot_df['前日计算金额'] = snapshot_df.groupby(GROUP_KEYS)['计算金额(本币)'].shift(1).fillna(0.0)

        snapshot_df['日收益(本币)'] = (
            snapshot_df['计算金额(本币)'].fillna(0.0) +
            snapshot_df['卖出金额'] +
            snapshot_df['分红金额'] -
            snapshot_df['买入金额'] -
            snapshot_df['总手续费'] -
            snapshot_df['前日计算金额']
        ).round(2)

        temp_cols_base = ['前日计算金额', '分红金额', '买入金额', '总手续费', '卖出金额']
        snapshot_df.drop(columns=[c for c in temp_cols_base if c in snapshot_df.columns], inplace=True)
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 日收益(本币)计算完成")

        # ---------- 累计收益(本币) ----------
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 开始计算累计收益(本币)...")
        snapshot_df = compute_cumulative_return(
            snapshot_df, trade_df, GROUP_KEYS, DATE_COL, MERGE_COLS,
            '计算金额(本币)', '(本币)'
        )
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 累计收益(本币)计算完成")

        # ---------- 年化收益率(本币) ----------
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 开始计算年化收益率(本币)...")

        xirr_trade_df = trade_df.copy()
        xirr_trade_df = calculate_trade_cashflows(xirr_trade_df)
        xirr_lists = build_xirr_cashflow_lists(xirr_trade_df, GROUP_KEYS, DATE_COL)
        calc_xirr = make_xirr_calculator(GROUP_KEYS, DATE_COL, '计算金额(本币)', xirr_lists)

        snapshot_df['年化收益率(本币)'] = snapshot_df.apply(calc_xirr, axis=1) * 100
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 年化收益率(本币)计算完成")

        # ---------- 写入 daily_asset_snapshots ----------
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 开始写入本币值到 daily_asset_snapshots...")

        if '_to_write' in snapshot_df.columns:
            base_write_df = snapshot_df[snapshot_df['_to_write'] == True].drop(columns=['_to_write']).copy()
        else:
            base_write_df = snapshot_df[snapshot_df.columns.difference(['_to_write']).to_list()].copy()

        base_write_cols = [
            '代码', '账户', '持有人', '日期', '名称', '数量', '清仓次数', '投资类型', '投资子类型', '币种',
            '净值', '计算净值', '计算金额(本币)', '日收益(本币)', '累计收益(本币)', '年化收益率(本币)'
        ]
        base_write_df = base_write_df[base_write_cols].copy()

        for col in ['净值', '计算净值', '计算金额(本币)', '日收益(本币)', '累计收益(本币)', '年化收益率(本币)']:
            base_write_df[col] = pd.to_numeric(base_write_df[col], errors='coerce')

        if base_write_df.empty:
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 没有新增的本币值需要写入")
        else:
            try:
                with engine.connect() as conn:
                    with conn.begin():
                        batch_insert_fn(base_write_df, 'daily_asset_snapshots', conn, batch_size=10000)
                print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 本币值写入完成，共 {len(base_write_df)} 条记录")
            except Exception as e:
                print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 本币值写入失败: {e}")
                raise


# ============================================================
# Phase 2 人民币
# ============================================================

def run_phase2_rmb(engine, nav_df, trade_df, exchange_rate_df,
                   nav_max_dates, batch_insert_fn):
    """Phase 2 人民币：汇率转换 → 日收益(人民币) → 累计收益(人民币) → XIRR → 写入。

    循环处理 daily_asset_snapshots_rmb 中缺失或净值为 NULL 的记录。
    """
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ==================== 人民币值计算 ====================")

    # ---------- 构建汇率查找表 ----------
    rate_lookup = (exchange_rate_df[['币种', '日期', '汇率']]
                   .dropna(subset=['汇率'])
                   .dropna(subset=['日期'])
                   .drop_duplicates(subset=['币种', '日期'])
                   .sort_values(['币种', '日期'])
                   .reset_index(drop=True))

    rmb_iteration = 0
    _processed_beyond_nav_rmb = set()

    while True:
        rmb_iteration += 1
        if rmb_iteration > 1000:
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 超过最大迭代次数(1000)，强制退出人民币循环")
            break
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] --- 人民币第 {rmb_iteration} 轮处理 ---")

        with engine.connect() as conn:
            rmb_base_df = pd.read_sql("""
                SELECT *
                FROM daily_asset_snapshots
                WHERE `计算金额(本币)` IS NOT NULL
            """, conn)
            existing_rmb_df = pd.read_sql("""
                SELECT `账户`, `持有人`, `代码`, `日期`, `清仓次数`, `净值(人民币)`, `数量`
                FROM daily_asset_snapshots_rmb
            """, conn)

        from snapshot_rmb import select_pending_rmb_snapshots
        rmb_snapshot_df = select_pending_rmb_snapshots(rmb_base_df, existing_rmb_df)

        if rmb_snapshot_df.empty:
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 没有新增的人民币值需要计算，人民币处理完成")
            break

        # 分批
        if len(rmb_snapshot_df) > 100000:
            first_code = rmb_snapshot_df['代码'].iloc[0]
            total_remaining = len(rmb_snapshot_df)
            rmb_snapshot_df = rmb_snapshot_df[rmb_snapshot_df['代码'] == first_code].copy()
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 人民币数据处理量大（{total_remaining}行），分批处理代码 {first_code}，本次处理 {len(rmb_snapshot_df)} 行")

        rmb_snapshot_df[DATE_COL] = pd.to_datetime(rmb_snapshot_df[DATE_COL], errors='coerce')
        rmb_snapshot_df['代码'] = rmb_snapshot_df['代码'].astype(str)
        rmb_snapshot_df = rmb_snapshot_df[rmb_snapshot_df[DATE_COL].notna()].reset_index(drop=True)

        # 跳过超出 daily_nav 范围的已处理记录
        if not rmb_snapshot_df.empty:
            _beyond_dt = pd.to_datetime(rmb_snapshot_df[DATE_COL], errors='coerce')
            _beyond_max = rmb_snapshot_df['代码'].map(nav_max_dates)
            _beyond_mask = _beyond_max.notna() & (_beyond_dt > _beyond_max)
            if _beyond_mask.any():
                _beyond_keys = set()
                for _, _br in rmb_snapshot_df[_beyond_mask].iterrows():
                    _beyond_keys.add((_br['代码'], pd.Timestamp(_br[DATE_COL]).strftime('%Y-%m-%d')))
                _new_beyond = _beyond_keys - _processed_beyond_nav_rmb

                if not _new_beyond and _beyond_mask.all():
                    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {_beyond_mask.sum()} 条人民币记录"
                          f"均超出 daily_nav 范围且已处理过，退出人民币循环")
                    break

                if _new_beyond:
                    _processed_beyond_nav_rmb.update(_new_beyond)

                _already_mask = _beyond_mask & ~rmb_snapshot_df.apply(
                    lambda r, _nb=_new_beyond: (r['代码'], pd.Timestamp(r[DATE_COL]).strftime('%Y-%m-%d')) in _nb,
                    axis=1
                )
                if _already_mask.any():
                    rmb_snapshot_df = rmb_snapshot_df[~_already_mask]
                    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 跳过 {_already_mask.sum()} 条"
                          f"已处理过的超出 daily_nav 范围人民币记录")

        if rmb_snapshot_df.empty:
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 没有新增的人民币值需要计算，人民币处理完成")
            break

        # ---------- 计算汇率 ----------
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 开始计算汇率...")
        rmb_snapshot_df = safe_merge_asof_by_currency(rmb_snapshot_df, rate_lookup)
        rmb_snapshot_df['汇率'] = rmb_snapshot_df['汇率'].fillna(1.0)
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 汇率计算完成")

        # ---------- 计算人民币净值字段 ----------
        rmb_snapshot_df['净值(人民币)'] = (rmb_snapshot_df['净值'].astype(float) * rmb_snapshot_df['汇率']).round(2)
        rmb_snapshot_df['计算净值(人民币)'] = (rmb_snapshot_df['计算净值'].astype(float) * rmb_snapshot_df['汇率']).round(2)
        rmb_snapshot_df['计算金额(人民币)'] = (rmb_snapshot_df['计算金额(本币)'].astype(float) * rmb_snapshot_df['汇率']).round(2)

        # ---------- 补入每组上一条已处理人民币快照 ----------
        from snapshot_rmb import attach_previous_rmb_snapshot_context
        rmb_previous_df = pd.DataFrame()
        rmb_first_dates = rmb_snapshot_df.groupby(GROUP_KEYS, as_index=False)[DATE_COL].min()
        if not rmb_first_dates.empty:
            previous_conditions = []
            previous_params = {}
            for idx, row in rmb_first_dates.iterrows():
                previous_conditions.append(
                    f"(`账户` = :account_{idx} AND `持有人` = :holder_{idx} AND `代码` = :code_{idx} "
                    f"AND `清仓次数` = :clear_count_{idx} AND `日期` < :first_date_{idx})"
                )
                previous_params[f'account_{idx}'] = row['账户']
                previous_params[f'holder_{idx}'] = row['持有人']
                previous_params[f'code_{idx}'] = row['代码']
                previous_params[f'clear_count_{idx}'] = row['清仓次数']
                previous_params[f'first_date_{idx}'] = pd.Timestamp(row[DATE_COL]).to_pydatetime()

            previous_where = ' OR '.join(previous_conditions)
            with engine.connect() as conn:
                rmb_previous_df = pd.read_sql(text(f"""
                    SELECT r1.* FROM daily_asset_snapshots_rmb r1
                    INNER JOIN (
                        SELECT `账户`, `持有人`, `代码`, `清仓次数`, MAX(`日期`) AS max_date
                        FROM daily_asset_snapshots_rmb
                        WHERE {previous_where}
                        GROUP BY `账户`, `持有人`, `代码`, `清仓次数`
                    ) r2 ON r1.`账户` = r2.`账户` AND r1.`持有人` = r2.`持有人`
                         AND r1.`代码` = r2.`代码` AND r1.`清仓次数` = r2.`清仓次数`
                         AND r1.`日期` = r2.max_date
                """), conn, params=previous_params)

        rmb_snapshot_df = attach_previous_rmb_snapshot_context(rmb_snapshot_df, rmb_previous_df, GROUP_KEYS, DATE_COL)

        # ---------- 日收益(人民币) ----------
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 开始计算日收益(人民币)...")

        rmb_trade_df = trade_df.copy()
        rmb_trade_df = safe_merge_asof_by_currency(rmb_trade_df, rate_lookup)
        rmb_trade_df['金额'] = rmb_trade_df['金额'].fillna(0.0) * rmb_trade_df['汇率']
        rmb_trade_df['手续费'] = rmb_trade_df['手续费'].fillna(0.0) * rmb_trade_df['汇率']

        rmb_trade_agg = rmb_trade_df.groupby(GROUP_KEYS + [DATE_COL, '操作']).agg({
            '金额': 'sum',
            '手续费': 'sum'
        }).reset_index()

        rmb_daily_trade = build_daily_trade_summary(rmb_trade_agg, GROUP_KEYS, DATE_COL)

        rmb_snapshot_df = pd.merge(
            rmb_snapshot_df, rmb_daily_trade,
            on=GROUP_KEYS + [DATE_COL], how='left'
        ).fillna({
            '分红金额': 0.0, '买入金额': 0.0, '卖出金额': 0.0, '总手续费': 0.0
        })

        rmb_snapshot_df['日收益(人民币)'] = (
            rmb_snapshot_df['计算金额(人民币)'].fillna(0.0) +
            rmb_snapshot_df['卖出金额'] +
            rmb_snapshot_df['分红金额'] -
            rmb_snapshot_df['买入金额'] -
            rmb_snapshot_df['总手续费'] -
            rmb_snapshot_df['前日计算金额']
        ).round(2)

        temp_cols_rmb = ['前日计算金额', '分红金额', '买入金额', '总手续费', '卖出金额', '汇率']
        rmb_snapshot_df.drop(columns=[c for c in temp_cols_rmb if c in rmb_snapshot_df.columns], inplace=True)
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 日收益(人民币)计算完成")

        # ---------- 累计收益(人民币) ----------
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 开始计算累计收益(人民币)...")
        rmb_snapshot_df = compute_cumulative_return(
            rmb_snapshot_df, rmb_trade_df, GROUP_KEYS, DATE_COL, MERGE_COLS,
            '计算金额(人民币)', '(人民币)'
        )
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 累计收益(人民币)计算完成")

        # ---------- 年化收益率(人民币) ----------
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 开始计算年化收益率(人民币)...")

        rmb_xirr_trade = trade_df.copy()
        rmb_xirr_trade = safe_merge_asof_by_currency(rmb_xirr_trade, rate_lookup)
        rmb_xirr_trade['金额'] = rmb_xirr_trade['金额'].fillna(0.0) * rmb_xirr_trade['汇率']
        rmb_xirr_trade['手续费'] = rmb_xirr_trade['手续费'].fillna(0.0) * rmb_xirr_trade['汇率']
        rmb_xirr_trade = calculate_trade_cashflows(rmb_xirr_trade)

        xirr_rmb_lists = build_xirr_cashflow_lists(rmb_xirr_trade, GROUP_KEYS, DATE_COL)
        calc_xirr_rmb = make_xirr_calculator(GROUP_KEYS, DATE_COL, '计算金额(人民币)', xirr_rmb_lists)

        rmb_snapshot_df['年化收益率'] = rmb_snapshot_df.apply(calc_xirr_rmb, axis=1) * 100
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 年化收益率(人民币)计算完成")

        # 超出 daily_nav 范围的记录净值(人民币)保持 NULL
        if '_to_write' in rmb_snapshot_df.columns:
            _rev_dt = rmb_snapshot_df[DATE_COL]
            _rev_max = rmb_snapshot_df['代码'].map(nav_max_dates)
            _rev_beyond = (rmb_snapshot_df['_to_write'] == True) & _rev_max.notna() & (_rev_dt > _rev_max)
            if _rev_beyond.any():
                rmb_snapshot_df.loc[_rev_beyond, '净值(人民币)'] = pd.NA
                print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {_rev_beyond.sum()} 条人民币记录"
                      f"日期超出 daily_nav 范围，净值(人民币)保持 NULL（计算净值已填充用于展示）")

        # ---------- 写入 daily_asset_snapshots_rmb ----------
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 开始写入人民币值到 daily_asset_snapshots_rmb...")

        rmb_write_cols = [
            '代码', '账户', '持有人', '日期', '名称', '年化收益率', '累计收益(人民币)', '日收益(人民币)',
            '计算金额(人民币)', '数量', '净值(人民币)', '计算净值(人民币)', '清仓次数', '投资类型', '投资子类型', '币种'
        ]

        for col in rmb_write_cols:
            if col not in rmb_snapshot_df.columns:
                rmb_snapshot_df[col] = pd.NA

        rmb_write_df = rmb_snapshot_df[rmb_snapshot_df['_to_write'] == True][rmb_write_cols].copy()

        # 安全网：从 base 表重新读取数量，确保与 daily_asset_snapshots 一致
        # 防止因任何边缘情况导致 rmb 表的数量与 base 表不同步
        rmb_write_keys = rmb_write_df[['账户', '持有人', '代码', '日期', '清仓次数']].copy()
        if not rmb_write_keys.empty:
            conditions = []
            params = {}
            for idx, row in rmb_write_keys.iterrows():
                conditions.append(
                    f"(`账户` = :acc_{idx} AND `持有人` = :hld_{idx} AND "
                    f"`代码` = :code_{idx} AND `日期` = :dt_{idx} AND `清仓次数` = :cc_{idx})"
                )
                params[f'acc_{idx}'] = row['账户']
                params[f'hld_{idx}'] = row['持有人']
                params[f'code_{idx}'] = row['代码']
                params[f'dt_{idx}'] = pd.Timestamp(row['日期']).to_pydatetime()
                params[f'cc_{idx}'] = row['清仓次数']

            with engine.connect() as conn:
                base_qty = pd.read_sql(
                    text(f"""
                        SELECT `账户`, `持有人`, `代码`, `日期`, `清仓次数`, `数量`
                        FROM daily_asset_snapshots
                        WHERE {' OR '.join(conditions)}
                    """),
                    conn, params=params
                )

            if not base_qty.empty:
                base_qty['日期'] = pd.to_datetime(base_qty['日期'])
                rmb_write_df = rmb_write_df.drop(columns=['数量']).merge(
                    base_qty, on=['账户', '持有人', '代码', '日期', '清仓次数'], how='left'
                )

        for col in ['年化收益率', '累计收益(人民币)', '日收益(人民币)', '计算金额(人民币)',
                    '数量', '净值(人民币)', '计算净值(人民币)']:
            rmb_write_df[col] = pd.to_numeric(rmb_write_df[col], errors='coerce')

        try:
            with engine.connect() as conn:
                with conn.begin():
                    batch_insert_fn(rmb_write_df, 'daily_asset_snapshots_rmb', conn, batch_size=10000)
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 人民币值写入完成，共 {len(rmb_write_df)} 条记录")
        except Exception as e:
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 人民币值写入失败: {e}")
            raise
