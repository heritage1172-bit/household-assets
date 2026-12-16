#!/usr/bin/env python
"""同步交易快照 — 编排入口

依次运行三个处理阶段：
1. Phase 1 (snapshot_phase1): 持仓数量计算 — 日期展开、前向填充、写入 daily_asset_snapshots
2. Phase 2 本币 (snapshot_phase2): 净值查找 → 日收益 → 累计收益 → XIRR → 写入
3. Phase 2 人民币 (snapshot_phase2): 汇率转换 → 人民币收益 → XIRR → 写入 daily_asset_snapshots_rmb
"""

import os
import sys
import time
import re
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

# 内部模块
from snapshot_phase1 import run_phase1
from snapshot_phase2 import run_phase2_local, run_phase2_rmb

# ==================== 基础配置 ====================

dotenv_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.env')
load_dotenv(dotenv_path)

BATCH_DB_URL = os.environ.get("BATCH_DB_URL")
if not BATCH_DB_URL:
    print("错误: BATCH_DB_URL 环境变量未设置")
    sys.exit(1)

engine = create_engine(BATCH_DB_URL, pool_pre_ping=True)

# 数据库连接测试
try:
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 数据库连接测试成功")
except Exception as e:
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 数据库连接测试失败: {e}")
    sys.exit(1)

start_time = time.time()
print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ---sync_snapshots运行开始---")

# ==================== 共享常量 ====================

GROUP_KEYS = ['账户', '持有人', '代码', '清仓次数']
DATE_COL = '日期'

# ==================== 数据库写入工具 ====================


def batch_insert_with_duplicate_update(df, table_name, conn, batch_size=10000):
    """带重复键更新的分批插入函数"""
    if df.empty:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 没有数据需要插入")
        return

    total_records = len(df)
    total_batches = (total_records + batch_size - 1) // batch_size

    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 开始插入/更新 {total_records} 条记录，分为 {total_batches} 批次")

    for i in range(0, total_records, batch_size):
        batch_df = df.iloc[i:i + batch_size]
        batch_num = i // batch_size + 1

        try:
            columns = batch_df.columns.tolist()
            columns_str = ', '.join([f"`{col}`" for col in columns])

            # 列名可能含括号等 SQLAlchemy bind parameter 非法字符，需清理
            col_keys = {col: re.sub(r'\W+', '_', col) for col in columns}

            values_list = []
            for j in range(len(batch_df)):
                placeholders = ', '.join([f":{col_keys[col]}_{j}" for col in columns])
                values_list.append(f"({placeholders})")

            values_str = ', '.join(values_list)

            # ON DUPLICATE KEY UPDATE: 以(账户, 持有人, 代码, 日期)为唯一键
            update_clause = ', '.join(
                [f"`{col}` = VALUES(`{col}`)" for col in columns if col not in ['账户', '持有人', '代码', '日期']])

            sql = f"""
                INSERT INTO {table_name} ({columns_str})
                VALUES {values_str}
                ON DUPLICATE KEY UPDATE {update_clause}
            """

            params = {}
            for j, (_, row) in enumerate(batch_df.iterrows()):
                for col in columns:
                    value = row[col]
                    if pd.isna(value):
                        value = None
                    params[f"{col_keys[col]}_{j}"] = value

            conn.execute(text(sql), params)
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 第{batch_num}/{total_batches}批处理完成，{len(batch_df)}条记录")

        except Exception as e:
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 第{batch_num}批处理失败: {e}")
            raise


# ==================== 加载共享数据 ====================

print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 加载共享数据表...")

with engine.connect() as conn:
    nav_df = pd.read_sql("SELECT * FROM daily_nav", conn)
    exchange_rate_df = pd.read_sql("SELECT * FROM exchange_rate", conn)
    trade_df = pd.read_sql("""
        SELECT 账户, 持有人, 代码, 日期, 清仓次数, 币种, 操作, 金额, 手续费, 价格, 数量
        FROM asset_transactions
    """, conn)

print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 共享数据加载完成")

# 转换外部数据日期格式
nav_df['日期'] = pd.to_datetime(nav_df['日期'], errors='coerce')
trade_df['日期'] = pd.to_datetime(trade_df['日期'], errors='coerce')
exchange_rate_df['日期'] = pd.to_datetime(exchange_rate_df['日期'], errors='coerce')
nav_df['代码'] = nav_df['代码'].astype(str)
trade_df['代码'] = trade_df['代码'].astype(str)

# 计算每只代码在 daily_nav 中的最大日期（用于判断快照日期是否超出可用净值范围）
nav_max_dates = nav_df.groupby('代码')['日期'].max()


# ==================== Phase 1: 持仓数量计算 ====================

run_phase1(engine, batch_insert_with_duplicate_update)


# ==================== Phase 2: 本币价值计算 ====================

run_phase2_local(engine, nav_df, trade_df, exchange_rate_df,
                 nav_max_dates, batch_insert_with_duplicate_update)


# ==================== Phase 2 (续): 人民币值计算 ====================

run_phase2_rmb(engine, nav_df, trade_df, exchange_rate_df,
               nav_max_dates, batch_insert_with_duplicate_update)


# ==================== 结束 ====================

end_time = time.time()
elapsed_time = end_time - start_time
elapsed_str = str(timedelta(seconds=int(elapsed_time)))
print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] ---sync_snapshots运行结束，耗时: {elapsed_str}---")
