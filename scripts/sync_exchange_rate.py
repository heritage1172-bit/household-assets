"""同步汇率数据 — 从 daily_nav 读取美元/港币汇率，写入 exchange_rate 表。"""
import os
import sys
from collections import defaultdict
from sqlalchemy import create_engine, text

BATCH_DB_URL = os.environ.get("BATCH_DB_URL")

if not BATCH_DB_URL:
    print("错误: BATCH_DB_URL 环境变量未设置")
    sys.exit(1)

engine = create_engine(BATCH_DB_URL)

print("---sync_exchange_rate运行开始---")

with engine.connect() as conn:
    # 一次性读取 daily_nav 中所有汇率数据
    result = conn.execute(
        text("SELECT 日期, 代码, 净值 FROM daily_nav WHERE 代码 IN ('USDCNH.FXCM', 'USDHKD.FXCM') ORDER BY 日期")
    )
    nav_rows = result.fetchall()

    # 一次性读取 exchange_rate 中已有数据
    result = conn.execute(
        text("SELECT 日期, 币种, 汇率 FROM exchange_rate ORDER BY 日期")
    )
    existing_rows = result.fetchall()

print(f"daily_nav 汇率记录: {len(nav_rows)} 条")
print(f"exchange_rate 已有记录: {len(existing_rows)} 条")

# 按日期组织 daily_nav 数据
nav_by_date = defaultdict(dict)
for date, code, nav in nav_rows:
    nav_by_date[date][code] = float(nav)

# 按日期组织已有 exchange_rate 数据
existing_by_date = defaultdict(dict)
for date, currency, rate in existing_rows:
    existing_by_date[date][currency] = float(rate)

# 对比差异，只收集需要更新的记录
to_insert = []
for date, nav_map in nav_by_date.items():
    usd_rate = nav_map.get('USDCNH.FXCM')
    usdhkd = nav_map.get('USDHKD.FXCM')

    if not usd_rate:
        continue

    existing = existing_by_date.get(date, {})
    if existing.get('美元') != usd_rate:
        to_insert.append({'date': date, 'currency': '美元', 'rate': usd_rate})

    if usdhkd and usdhkd != 0:
        hkd_rate = round(usd_rate / usdhkd, 4)
        if existing.get('港币') != hkd_rate:
            to_insert.append({'date': date, 'currency': '港币', 'rate': hkd_rate})

print(f"需要更新 {len(to_insert)} 条记录")

if to_insert:
    with engine.connect() as conn:
        stmt = text(
            "INSERT INTO exchange_rate (日期, 币种, 汇率) VALUES (:date, :currency, :rate) "
            "ON DUPLICATE KEY UPDATE 汇率 = VALUES(汇率)"
        )
        batch_size = 500
        for i in range(0, len(to_insert), batch_size):
            batch = to_insert[i:i + batch_size]
            conn.execute(stmt, batch)
        conn.commit()
    print(f"已写入 {len(to_insert)} 条记录")
else:
    print("汇率数据已是最新，无需更新")

with engine.connect() as conn:
    cnt = conn.execute(text("SELECT COUNT(*) FROM exchange_rate")).fetchone()[0]
print(f"exchange_rate 表共 {cnt} 条记录")
print("---sync_exchange_rate运行结束---")
