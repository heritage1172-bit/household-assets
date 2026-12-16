"""迁移 asset_codes 表字段：市场 → 净值类别 + 新增资产市场

1. 将「市场」字段重命名为「净值类别」(净值计算日历类别)
2. 新增「资产市场」字段 (资产真实投资市场)
3. 将现有净值类别值复制到资产市场作为初始值
"""

import os
from datetime import datetime
from pathlib import Path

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

missing = [k for k, v in DB_CONFIG.items() if not v]
if missing:
    raise ValueError(f"缺少数据库环境变量: {', '.join(missing)}")

def run():
    conn = None
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor(dictionary=True)
        now = lambda: datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        print(f"[{now()}] 连接数据库成功: {DB_CONFIG['host']}/{DB_CONFIG['database']}")

        # 1. 检查当前表结构
        cursor.execute("DESCRIBE asset_codes")
        columns = {row['Field']: row for row in cursor.fetchall()}

        if '市场' not in columns:
            print(f"[{now()}] 「市场」字段不存在，可能已迁移过。检查当前状态...")
            if '净值类别' in columns:
                print(f"[{now()}] 「净值类别」已存在，跳过重命名步骤。")
            if '资产市场' in columns:
                print(f"[{now()}] 「资产市场」已存在，跳过新增步骤。")
                return
            # 如果市场不存在但净值类别也不存在，有问题
            if '净值类别' not in columns:
                raise ValueError("「市场」字段不存在且「净值类别」也不存在，无法继续。")
        else:
            # 2. 重命名：市场 → 净值类别
            print(f"[{now()}] 步骤 1/3: 重命名「市场」→「净值类别」...")
            cursor.execute("""
                ALTER TABLE asset_codes
                CHANGE COLUMN 市场 净值类别 VARCHAR(100)
                DEFAULT NULL COMMENT '净值计算日历类别(A股/港股/美股)'
            """)
            conn.commit()
            print(f"[{now()}] 完成：市场 → 净值类别")

        # 3. 新增资产市场字段
        cursor.execute("DESCRIBE asset_codes")
        columns_after = {row['Field']: row for row in cursor.fetchall()}

        if '资产市场' not in columns_after:
            print(f"[{now()}] 步骤 2/3: 新增「资产市场」字段...")
            cursor.execute("""
                ALTER TABLE asset_codes
                ADD COLUMN 资产市场 VARCHAR(100)
                DEFAULT NULL COMMENT '资产真实投资市场(A股/港股/美股)'
                AFTER 净值类别
            """)
            conn.commit()
            print(f"[{now()}] 完成：新增资产市场字段")
        else:
            print(f"[{now()}] 「资产市场」字段已存在，跳过新增。")

        # 4. 数据迁移：将净值类别的值复制到资产市场
        print(f"[{now()}] 步骤 3/3: 复制净值类别 → 资产市场...")
        cursor.execute("""
            UPDATE asset_codes
            SET 资产市场 = 净值类别
            WHERE 资产市场 IS NULL AND 净值类别 IS NOT NULL
        """)
        affected = cursor.rowcount
        conn.commit()
        print(f"[{now()}] 完成：已更新 {affected} 条记录")

        # 5. 验证
        cursor.execute("""
            SELECT 净值类别, 资产市场, COUNT(*) as cnt
            FROM asset_codes
            GROUP BY 净值类别, 资产市场
            ORDER BY 净值类别
        """)
        print(f"\n[{now()}] === 迁移后数据验证 ===")
        print(f"{'净值类别':<12} {'资产市场':<12} {'数量':>6}")
        print("-" * 34)
        for row in cursor.fetchall():
            nc = row['净值类别'] or '(空)'
            am = row['资产市场'] or '(空)'
            print(f"{nc:<12} {am:<12} {row['cnt']:>6}")

        # 检查是否有资产市场为空的记录
        cursor.execute("SELECT COUNT(*) as cnt FROM asset_codes WHERE 资产市场 IS NULL")
        null_count = cursor.fetchone()['cnt']
        if null_count > 0:
            print(f"\n⚠ 警告：{null_count} 条记录的资产市场为空，将在市场模式统计中归入「其他」")

        print(f"\n[{now()}] 迁移完成！")

    except Exception as e:
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 迁移失败: {e}")
        raise
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()

if __name__ == '__main__':
    run()
