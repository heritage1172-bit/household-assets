"""Phase 1: 持仓数量计算 — 日期展开、前向填充、增量写入 daily_asset_snapshots"""

import pandas as pd
from datetime import datetime


def _get_actual_end(clear_count, market, market_max_cache, common_max):
    """计算分组的实际结束日期。

    clear_count=0 表示当前未清仓轮次，扩展到市场最新交易日；
    clear_count!=0 表示已清仓轮次，使用最后交易日期即可。
    """
    if clear_count != 0:
        return None  # 已清仓轮次：使用原始结束日期
    if market:
        if market == '港股':
            qm = '港股'
        elif market == '美股':
            qm = '美股'
        else:
            qm = 'A股'
        return market_max_cache.get(qm)
    return common_max


def run_phase1(engine, batch_insert_fn):
    """Phase 1: 持仓数量计算。

    从 asset_transactions 读取交易记录，按 (账户, 持有人, 代码, 清仓次数) 分组，
    将每组展开到每个交易日，前向填充持仓数量，增量写入 daily_asset_snapshots 表。

    Parameters
    ----------
    engine : sqlalchemy.Engine
        数据库引擎。
    batch_insert_fn : callable
        批量插入函数，签名为 (df, table_name, conn, batch_size=10000)。

    Returns
    -------
    int
        写入的新记录数（0 表示无新数据）。
    """
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ==================== Phase 1: 持仓数量计算 ====================")

    with engine.connect() as conn:
        investment_records_df = pd.read_sql(
            'SELECT 账户, 持有人, 代码, 名称, 日期, 清仓次数, 持仓数量, 投资类型, 投资子类型, 币种 FROM asset_transactions',
            conn
        )
        asset_codes_df = pd.read_sql('SELECT 代码, 净值类别 FROM asset_codes', conn)
        market_calendar_df = pd.read_sql('SELECT * FROM market_calendar', conn)
        existing_snapshots_df = pd.read_sql(
            "SELECT 账户, 持有人, 代码, 清仓次数, 日期, 名称, 数量, 投资类型, 投资子类型, 币种 FROM daily_asset_snapshots",
            conn
        )

    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Phase 1 数据读取完成")

    # 确保日期列是datetime类型
    investment_records_df['日期'] = pd.to_datetime(investment_records_df['日期'], errors='coerce')
    market_calendar_df['日期'] = pd.to_datetime(market_calendar_df['日期'], errors='coerce')

    # 预构建各市场的完整交易日列表
    market_date_lists = {}
    for market_name in ['A股', '港股', '美股']:
        dates = market_calendar_df[market_calendar_df['市场'] == market_name]['日期'].sort_values()
        market_date_lists[market_name] = dates

    # 预计算各市场最大交易日
    market_max_cache = {}
    for mkt_name, mkt_dates in market_date_lists.items():
        market_max_cache[mkt_name] = mkt_dates.max() if not mkt_dates.empty else None
    _common_dates = market_calendar_df[market_calendar_df['共同交易日'] == 1]['日期']
    common_max = _common_dates.max() if not _common_dates.empty else None

    # 按(账户, 持有人, 代码, 清仓次数)分组
    grouped_records = investment_records_df.groupby(['账户', '持有人', '代码', '清仓次数']).agg({
        '日期': ['min', 'max'],
        '名称': 'first',
        '投资类型': 'first',
        '投资子类型': 'first',
        '币种': 'first'
    }).reset_index()
    grouped_records.columns = ['账户', '持有人', '代码', '清仓次数', '开始日期', '结束日期', '名称', '投资类型', '投资子类型', '币种']

    # 合并市场信息
    grouped_records = pd.merge(grouped_records, asset_codes_df, on='代码', how='left')

    # ==================== 增量过滤 ====================
    total_groups = len(grouped_records)
    context_rows = []

    if not existing_snapshots_df.empty:
        existing_snapshots_df['日期'] = pd.to_datetime(existing_snapshots_df['日期'])
        existing_max = existing_snapshots_df.groupby(['账户', '持有人', '代码', '清仓次数'])['日期'].max().reset_index()
        existing_max.rename(columns={'日期': '快照最大日期'}, inplace=True)

        grouped_records = grouped_records.merge(existing_max, on=['账户', '持有人', '代码', '清仓次数'], how='left')

        need_mask = pd.Series(False, index=grouped_records.index)

        for idx, row in grouped_records.iterrows():
            snap_max = row.get('快照最大日期')
            market = row['净值类别'] if pd.notna(row.get('净值类别')) else None

            actual_end = _get_actual_end(row['清仓次数'], market, market_max_cache, common_max)
            effective_end = actual_end if actual_end is not None else row['结束日期']

            if pd.isna(snap_max):
                need_mask[idx] = True
            elif effective_end > snap_max:
                need_mask[idx] = True
                last_row = existing_snapshots_df[
                    (existing_snapshots_df['账户'] == row['账户']) &
                    (existing_snapshots_df['持有人'] == row['持有人']) &
                    (existing_snapshots_df['代码'] == row['代码']) &
                    (existing_snapshots_df['清仓次数'] == row['清仓次数']) &
                    (existing_snapshots_df['日期'] == snap_max)
                ]
                if not last_row.empty:
                    context_rows.append(last_row.iloc[0].to_dict())
                grouped_records.at[idx, '开始日期'] = snap_max
                grouped_records.at[idx, '结束日期'] = effective_end

        skipped = total_groups - need_mask.sum()
        grouped_records = grouped_records[need_mask].reset_index(drop=True)
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 增量过滤: 跳过 {skipped} 个无需更新的分组，需处理 {len(grouped_records)} 个分组")
    else:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 无已有快照，{total_groups} 个分组全量处理")

    # 如果所有分组都已是最新，跳过后续处理
    if grouped_records.empty:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 所有分组已是最新，Phase 1 无需处理，跳过写入")
        return 0

    # ==================== 日期展开 ====================
    expanded_groups = []

    for _, row in grouped_records.iterrows():
        account = row['账户']
        holder = row['持有人']
        code = row['代码']
        name = row['名称']
        start_date = row['开始日期']
        end_date = row['结束日期']
        clear_count = row['清仓次数']
        market = row['净值类别'] if pd.notna(row.get('净值类别')) else None
        invest_type = row['投资类型']
        invest_subtype = row['投资子类型']
        currency = row['币种']

        actual_end = _get_actual_end(clear_count, market, market_max_cache, common_max)
        if actual_end is not None:
            end_date = actual_end

        expanded_groups.append({
            '账户': account, '持有人': holder, '代码': code, '名称': name,
            '清仓次数': clear_count, '开始日期': start_date, '结束日期': end_date,
            '净值类别': market, '投资类型': invest_type, '投资子类型': invest_subtype, '币种': currency
        })

    expanded_df = pd.DataFrame(expanded_groups)

    # 将每个组的起止日期展开到具体交易日（explode 向量化展开）
    def expand_dates(row):
        market = row['净值类别']
        if market == '港股':
            market_filter = '港股'
        elif market == '美股':
            market_filter = '美股'
        else:
            market_filter = 'A股'
        dates = market_date_lists.get(market_filter, market_date_lists['A股'])
        return dates[(dates >= row['开始日期']) & (dates <= row['结束日期'])].tolist()

    expanded_df['日期列表'] = expanded_df.apply(expand_dates, axis=1)
    expanded_df = expanded_df[expanded_df['日期列表'].apply(len) > 0]
    detailed_df = expanded_df.explode('日期列表', ignore_index=True)
    detailed_df = detailed_df.rename(columns={'日期列表': '日期'})
    detailed_df = detailed_df.drop(columns=['开始日期', '结束日期', '净值类别'])
    detailed_df = detailed_df.sort_values(['账户', '持有人', '代码', '日期']).reset_index(drop=True)

    # 添加数量列，默认空值
    detailed_df['数量'] = pd.NA

    # 将交易记录中的持仓数量合并到展开的日期中
    investment_records_df['日期'] = pd.to_datetime(investment_records_df['日期'], errors='coerce')
    detailed_df['日期'] = pd.to_datetime(detailed_df['日期'], errors='coerce')

    merged_update_df = pd.merge(
        detailed_df,
        investment_records_df[['账户', '持有人', '代码', '日期', '持仓数量']],
        on=['账户', '持有人', '代码', '日期'],
        how='left'
    )
    merged_update_df['数量'] = merged_update_df['持仓数量'].fillna(merged_update_df['数量'])
    detailed_df = merged_update_df.drop(columns=['持仓数量'])

    # ==================== ffill 上下文 ====================
    if context_rows:
        context_df = pd.DataFrame(context_rows)
        context_df['日期'] = pd.to_datetime(context_df['日期'])
        context_df = context_df[['代码', '账户', '持有人', '日期', '名称', '数量', '清仓次数', '投资类型', '投资子类型', '币种']].copy()
        context_df['_context'] = True
        detailed_df['_context'] = False
        detailed_df = pd.concat([context_df, detailed_df], ignore_index=True)
        detailed_df = detailed_df.sort_values(['账户', '持有人', '代码', '日期']).reset_index(drop=True)
        detailed_df = detailed_df.drop_duplicates(
            subset=['账户', '持有人', '代码', '清仓次数', '日期'], keep='first'
        )
    else:
        detailed_df['_context'] = False

    # 按账户、持有人、代码分组，对数量进行前向填充
    detailed_df = detailed_df.sort_values(['账户', '持有人', '代码', '日期']).reset_index(drop=True)
    groups = detailed_df.groupby(['账户', '持有人', '代码'])
    filled_quantities = []
    for _, group in groups:
        quantity_series = group['数量'].ffill().fillna(0)
        filled_quantities.append(quantity_series)
    detailed_df['数量'] = pd.concat(filled_quantities).reset_index(drop=True)

    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 日期扩充完成，共处理 {len(detailed_df)} 条记录")

    # ==================== 写入 daily_asset_snapshots ====================
    write_detail_df = detailed_df[detailed_df['_context'] == False].drop(columns=['_context']).copy()
    columns_to_write = ['代码', '账户', '持有人', '日期', '名称', '数量', '清仓次数', '投资类型', '投资子类型', '币种']
    write_df = write_detail_df[columns_to_write].copy()
    write_df['数量'] = write_df['数量'].astype(float)

    # 增量：过滤已存在的行
    with engine.connect() as conn:
        existing_phase1 = pd.read_sql("SELECT 账户, 持有人, 代码, 日期 FROM daily_asset_snapshots", conn)
    existing_phase1['日期'] = pd.to_datetime(existing_phase1['日期'])
    existing_phase1['_ex'] = True
    write_merged = write_df.merge(existing_phase1, on=['账户', '持有人', '代码', '日期'], how='left')
    new_write_df = write_merged[write_merged['_ex'].isna()].drop(columns=['_ex']).copy()

    if new_write_df.empty:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 没有新行需要写入")
        return 0

    try:
        with engine.connect() as conn:
            with conn.begin():
                batch_insert_fn(new_write_df, 'daily_asset_snapshots', conn, batch_size=10000)
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Phase 1 写入完成，共写入/更新 {len(new_write_df)} 条新记录到 daily_asset_snapshots 表")
        return len(new_write_df)
    except Exception as e:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Phase 1 数据写入失败: {e}")
        raise
