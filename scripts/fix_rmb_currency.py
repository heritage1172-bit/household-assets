"""修复 daily_asset_snapshots_rmb 表的币种字段

当前 daily_asset_snapshots_rmb 表中所有记录的币种都被硬编码为 '人民币'，
但实际应该使用 asset_codes 表中对应代码的币种值。

此脚本将 daily_asset_snapshots_rmb.币种 更新为 asset_codes.币种，
基于 代码 字段进行匹配。
"""

import os
import sys
from datetime import datetime
from pathlib import Path

# 加载 .env 文件
from dotenv import load_dotenv
env_path = Path(__file__).resolve().parent.parent / '.env'
load_dotenv(env_path)

import mysql.connector

DB_CONFIG = {
    'host': os.getenv('Web_DB_HOST'),
    'user': os.getenv('Web_DB_USER'),
    'password': os.getenv('Web_DB_PASS'),
    'database': os.getenv('Web_DB_NAME'),
}

# 验证必需的环境变量
missing = [k for k, v in DB_CONFIG.items() if not v]
if missing:
    print(f"[ERROR] 缺少数据库环境变量: {missing}")
    sys.exit(1)


def timestamp():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def main():
    print(f"[{timestamp()}] ========== 开始修复 daily_asset_snapshots_rmb 币种字段 ==========")

    conn = mysql.connector.connect(**DB_CONFIG)
    cursor = conn.cursor()

    try:
        # 1. 先查看当前币种分布
        print(f"[{timestamp()}] 当前 daily_asset_snapshots_rmb 币种分布：")
        cursor.execute("SELECT 币种, COUNT(*) AS cnt FROM daily_asset_snapshots_rmb GROUP BY 币种")
        for row in cursor.fetchall():
            print(f"    {row[0]}: {row[1]} 条")

        # 2. 查看 asset_codes 中的币种分布（仅限在 rmb 快照表中存在的代码）
        print(f"\n[{timestamp()}] asset_codes 中对应代码的币种分布：")
        cursor.execute("""
            SELECT c.币种, COUNT(DISTINCT r.代码) AS code_cnt, COUNT(*) AS record_cnt
            FROM daily_asset_snapshots_rmb r
            JOIN asset_codes c ON r.代码 = c.代码
            GROUP BY c.币种
        """)
        for row in cursor.fetchall():
            print(f"    {row[0]}: {row[1]} 个代码, {row[2]} 条记录")

        # 3. 检查是否有代码在 asset_codes 中找不到
        cursor.execute("""
            SELECT DISTINCT r.代码, COUNT(*) AS cnt
            FROM daily_asset_snapshots_rmb r
            LEFT JOIN asset_codes c ON r.代码 = c.代码
            WHERE c.代码 IS NULL
            GROUP BY r.代码
        """)
        orphan_codes = cursor.fetchall()
        if orphan_codes:
            print(f"\n[{timestamp()}] ⚠️  以下代码在 asset_codes 中不存在，币种将保持原值：")
            for row in orphan_codes:
                print(f"    代码={row[0]}, 记录数={row[1]}")

        # 4. 执行更新
        print(f"\n[{timestamp()}] 执行币种更新...")
        cursor.execute("""
            UPDATE daily_asset_snapshots_rmb r
            JOIN asset_codes c ON r.代码 = c.代码
            SET r.币种 = c.币种
            WHERE r.币种 != c.币种
        """)
        updated_rows = cursor.rowcount
        conn.commit()
        print(f"[{timestamp()}] ✅ 更新完成，影响 {updated_rows} 条记录")

        # 5. 验证更新结果
        print(f"\n[{timestamp()}] 更新后 daily_asset_snapshots_rmb 币种分布：")
        cursor.execute("SELECT 币种, COUNT(*) AS cnt FROM daily_asset_snapshots_rmb GROUP BY 币种")
        for row in cursor.fetchall():
            print(f"    {row[0]}: {row[1]} 条")

        print(f"\n[{timestamp()}] ========== 修复完成 ==========")

    except Exception as e:
        conn.rollback()
        print(f"[{timestamp()}] ❌ 更新失败: {e}")
        raise
    finally:
        cursor.close()
        conn.close()


if __name__ == '__main__':
    main()
