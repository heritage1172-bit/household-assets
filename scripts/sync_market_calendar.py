"""同步交易日历 — 从 tushare 并行拉取 A股/美股/港股日历，增量写入 market_calendar 表。"""
import os, sys
import pandas as pd
import tushare as ts
from sqlalchemy import create_engine, text
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

print("---sync_market_calendar运行开始---")

BATCH_DB_URL = os.environ.get("BATCH_DB_URL")
TUSHARE_TOKEN = os.environ.get("TUSHARE_API_TOKEN")
if not TUSHARE_TOKEN:
    print("错误: TUSHARE_API_TOKEN 环境变量未设置")
    sys.exit(1)

if not BATCH_DB_URL:
    print("错误: BATCH_DB_URL 环境变量未设置")
    sys.exit(1)

engine = create_engine(BATCH_DB_URL)
pro = ts.pro_api(TUSHARE_TOKEN)

end_date = datetime.now().strftime("%Y%m%d")

markets = [
    {'market': 'A股', 'exchange': '', 'start_date': '20070417', 'api': 'trade_cal'},
    {'market': '美股', 'exchange': '', 'start_date': '20241127', 'api': 'us_tradecal'},
    {'market': '港股', 'exchange': '', 'start_date': '20251125', 'api': 'hk_tradecal'},
]


def fetch_market(m):
    """拉取单个市场的交易日历，返回 DataFrame [市场, 日期]。"""
    market = m['market']
    api_method = getattr(pro, m['api'])
    df = api_method(exchange=m['exchange'], start_date=m['start_date'], end_date=end_date)
    open_dates = df[df['is_open'] == 1]['cal_date']
    dates = pd.to_datetime(open_dates)
    result = pd.DataFrame({'市场': market, '日期': dates.dt.strftime('%Y-%m-%d')})
    print(f"{market}: {len(result)} 个交易日")
    return result


# 并行拉取三个市场日历
all_frames = []
with ThreadPoolExecutor(max_workers=3) as executor:
    futures = {executor.submit(fetch_market, m): m['market'] for m in markets}
    for f in as_completed(futures):
        market = futures[f]
        try:
            all_frames.append(f.result())
        except Exception as e:
            print(f"{market} 获取失败: {e}")

if not all_frames:
    print("无交易日历数据，退出")
    sys.exit(0)

df_new = pd.concat(all_frames, ignore_index=True)
df_new = df_new.drop_duplicates(subset=['市场', '日期'])

# 查询数据库中已有记录
existing_set = set()
with engine.connect() as conn:
    rows = conn.execute(text("SELECT 日期, 市场 FROM market_calendar")).fetchall()
    for r in rows:
        existing_set.add((r[0].strftime('%Y-%m-%d') if hasattr(r[0], 'strftime') else str(r[0]), r[1]))

# 只保留新增的
df_new['_key'] = df_new.apply(lambda row: (row['日期'], row['市场']), axis=1)
df_insert = df_new[~df_new['_key'].isin(existing_set)].drop(columns=['_key'])

if df_insert.empty:
    print("没有新的交易日需要写入")
    print("---sync_market_calendar运行结束---")
    sys.exit(0)

print(f"新增: {len(df_insert)} 条")

# 标记共同交易日：基于全量数据重新计算（新数据 + 旧数据）
all_dates = pd.concat([
    df_insert[['市场', '日期']],
    pd.DataFrame([{'市场': m, '日期': d} for d, m in existing_set])
], ignore_index=True)

date_market_counts = all_dates.groupby('日期')['市场'].nunique()
common_dates = date_market_counts[date_market_counts >= 3].index
df_insert['共同交易日'] = df_insert['日期'].isin(common_dates).astype(int)

# 检查：新增日期是否让某些老记录变成了共同交易日
new_dates_set = set(df_insert['日期'].unique())
affected_common_dates = [d for d in common_dates if d in new_dates_set]

# 批量写入新增记录
with engine.connect() as conn:
    conn.execute(
        text("INSERT INTO market_calendar (市场, 日期, 共同交易日) VALUES (:market, :date, :common)"),
        [{"market": r['市场'], "date": r['日期'], "common": int(r['共同交易日'])} for _, r in df_insert.iterrows()]
    )
    # 更新受影响的共同交易日标记（新增日期所在天的所有老记录）
    if affected_common_dates:
        conn.execute(
            text("UPDATE market_calendar SET 共同交易日 = 1 WHERE 日期 IN :dates"),
            {"dates": tuple(affected_common_dates)}
        )
    conn.commit()

print(f"成功写入 {len(df_insert)} 条到 market_calendar 表")
if affected_common_dates:
    print(f"更新了 {len(affected_common_dates)} 天的共同交易日标记")
print("---sync_market_calendar运行结束---")
