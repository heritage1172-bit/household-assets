#!/usr/bin/env python3
"""为 household_assets 数据库添加性能索引 — 2026-06-11"""

import os
import sys
import mysql.connector
from mysql.connector import errorcode

REQUIRED_DB_ENV_VARS = {
    "host": "Web_DB_HOST",
    "user": "Web_DB_USER",
    "password": "Web_DB_PASS",
    "database": "Web_DB_NAME",
}


def get_db_config():
    """从环境变量读取数据库配置，缺少任一项时拒绝继续。"""
    missing = [
        env_name
        for env_name in REQUIRED_DB_ENV_VARS.values()
        if not os.environ.get(env_name)
    ]
    if missing:
        raise RuntimeError(f"缺少必需环境变量: {', '.join(missing)}")
    return {
        key: os.environ[env_name]
        for key, env_name in REQUIRED_DB_ENV_VARS.items()
    }

# 索引定义：(表名, 索引名, 列定义)
INDEXES_P0 = [
    # daily_asset_snapshots
    ("daily_asset_snapshots", "idx_date", "(`日期`)"),
    ("daily_asset_snapshots", "idx_account_holder", "(`账户`, `持有人`)"),
    # daily_asset_snapshots_rmb
    ("daily_asset_snapshots_rmb", "idx_date", "(`日期`)"),
    ("daily_asset_snapshots_rmb", "idx_account_holder", "(`账户`, `持有人`)"),
]

INDEXES_P1 = [
    # daily_asset_snapshots
    ("daily_asset_snapshots", "idx_code", "(`代码`)"),
    ("daily_asset_snapshots", "idx_portfolio_type", "(`投资类型`)"),
    ("daily_asset_snapshots", "idx_portfolio_subtype", "(`投资子类型`)"),
    # daily_asset_snapshots_rmb
    ("daily_asset_snapshots_rmb", "idx_code", "(`代码`)"),
    ("daily_asset_snapshots_rmb", "idx_portfolio_type", "(`投资类型`)"),
    ("daily_asset_snapshots_rmb", "idx_portfolio_subtype", "(`投资子类型`)"),
    # asset_transactions
    ("asset_transactions", "idx_date", "(`日期`)"),
    # user_account_bindings
    ("user_account_bindings", "idx_user_date", "(`用户`, `生效日期`, `失效日期`)"),
]

INDEXES_P2 = [
    # daily_asset_snapshots
    ("daily_asset_snapshots", "idx_date_account_holder", "(`日期`, `账户`, `持有人`)"),
    # daily_asset_snapshots_rmb
    ("daily_asset_snapshots_rmb", "idx_date_account_holder", "(`日期`, `账户`, `持有人`)"),
    # account_capital_flows
    ("account_capital_flows", "idx_account_holder_currency", "(`账户`, `持有人`, `币种`)"),
    ("account_capital_flows", "idx_date", "(`日期`)"),
    # exchange_rate
    ("exchange_rate", "idx_currency_date", "(`币种`, `日期`)"),
    # asset_transactions
    ("asset_transactions", "idx_account_holder_date", "(`账户`, `持有人`, `日期`)"),
]

ALL_INDEXES = INDEXES_P0 + INDEXES_P1 + INDEXES_P2


def check_existing_indexes(cursor, database, table, index_name):
    """检查索引是否已存在"""
    cursor.execute(
        "SELECT COUNT(*) FROM information_schema.STATISTICS "
        "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s AND INDEX_NAME = %s",
        (database, table, index_name)
    )
    return cursor.fetchone()[0] > 0


def main():
    conn = None
    cursor = None
    try:
        db_config = get_db_config()
        conn = mysql.connector.connect(**db_config)
        cursor = conn.cursor()
        print(f"已连接数据库: {db_config['database']}@{db_config['host']}")

        # 检查已存在的索引
        existing = set()
        for table, index_name, _ in ALL_INDEXES:
            if check_existing_indexes(
                cursor, db_config["database"], table, index_name
            ):
                existing.add((table, index_name))

        if existing:
            print(f"\n已存在 {len(existing)} 个索引，将跳过：")
            for t, i in sorted(existing):
                print(f"  ✓ {t}.{i}")

        # 按优先级执行
        phases = [("P0", INDEXES_P0), ("P1", INDEXES_P1), ("P2", INDEXES_P2)]
        added_total = 0

        for phase_name, indexes in phases:
            to_add = [(t, i, c) for t, i, c in indexes if (t, i) not in existing]
            if not to_add:
                print(f"\n--- {phase_name}: 全部已存在，跳过 ---")
                continue

            print(f"\n--- {phase_name}: 创建 {len(to_add)} 个索引 ---")
            for table, index_name, column_def in to_add:
                sql = f"ALTER TABLE `{table}` ADD INDEX `{index_name}` {column_def}"
                try:
                    cursor.execute(sql)
                    conn.commit()
                    added_total += 1
                    print(f"  ✓ {table}.{index_name} {column_def}")
                except mysql.connector.Error as e:
                    print(f"  ✗ {table}.{index_name} 失败: {e}")

        print(f"\n总计新增 {added_total} 个索引。")

        # 验证：显示所有表的关键索引
        print("\n--- 验证：当前索引列表 ---")
        for table in sorted(set(t for t, _, _ in ALL_INDEXES)):
            cursor.execute(
                "SELECT INDEX_NAME, GROUP_CONCAT(COLUMN_NAME ORDER BY SEQ_IN_INDEX) AS columns "
                "FROM information_schema.STATISTICS "
                "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s "
                "GROUP BY INDEX_NAME ORDER BY INDEX_NAME",
                (db_config["database"], table)
            )
            indexes = cursor.fetchall()
            print(f"\n  [{table}]")
            for idx_name, columns in indexes:
                print(f"    {idx_name}: ({columns})")

    except RuntimeError as exc:
        print(f"配置错误: {exc}", file=sys.stderr)
        sys.exit(1)
    except mysql.connector.Error as exc:
        print(f"数据库错误: {exc}", file=sys.stderr)
        sys.exit(1)
    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()
            print("\n连接已关闭。")


if __name__ == "__main__":
    main()
