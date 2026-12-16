import pandas as pd

from scripts.snapshot_calculations import build_daily_trade_summary, build_total_fee_by_date, calculate_trade_cashflows


GROUP_KEYS = ["账户", "持有人", "代码", "清仓次数"]
DATE_COL = "日期"


def test_build_total_fee_by_date_sums_fee_from_every_operation():
    records_agg = pd.DataFrame([
        {"账户": "招商银行", "持有人": "胡向东", "代码": "TEST", "清仓次数": 0, "日期": pd.Timestamp("2026-05-20"), "操作": "买入", "手续费": 1.0},
        {"账户": "招商银行", "持有人": "胡向东", "代码": "TEST", "清仓次数": 0, "日期": pd.Timestamp("2026-05-20"), "操作": "卖出", "手续费": 2.0},
        {"账户": "招商银行", "持有人": "胡向东", "代码": "TEST", "清仓次数": 0, "日期": pd.Timestamp("2026-05-20"), "操作": "现金分红", "手续费": 3.0},
        {"账户": "招商银行", "持有人": "胡向东", "代码": "TEST", "清仓次数": 0, "日期": pd.Timestamp("2026-05-20"), "操作": "其它", "手续费": 4.0},
    ])

    result = build_total_fee_by_date(records_agg, GROUP_KEYS, DATE_COL)

    assert len(result) == 1
    assert result.iloc[0]["总手续费"] == 10.0

def test_build_daily_trade_summary_exposes_total_fee_from_every_operation():
    trade_agg = pd.DataFrame([
        {"账户": "招商银行", "持有人": "胡向东", "代码": "TEST", "清仓次数": 0, "日期": pd.Timestamp("2026-05-20"), "操作": "买入", "金额": 100.0, "手续费": 1.0},
        {"账户": "招商银行", "持有人": "胡向东", "代码": "TEST", "清仓次数": 0, "日期": pd.Timestamp("2026-05-20"), "操作": "卖出", "金额": 60.0, "手续费": 2.0},
        {"账户": "招商银行", "持有人": "胡向东", "代码": "TEST", "清仓次数": 0, "日期": pd.Timestamp("2026-05-20"), "操作": "现金分红", "金额": 10.0, "手续费": 3.0},
    ])

    result = build_daily_trade_summary(trade_agg, GROUP_KEYS, DATE_COL)

    row = result.iloc[0]
    assert row["买入金额"] == 100.0
    assert row["卖出金额"] == 60.0
    assert row["分红金额"] == 10.0
    assert row["总手续费"] == 6.0


def test_calculate_trade_cashflows_deducts_fee_from_every_operation():
    trades = pd.DataFrame([
        {"操作": "买入", "金额": 100.0, "手续费": 1.0},
        {"操作": "卖出", "金额": 100.0, "手续费": 2.0},
        {"操作": "现金分红", "金额": 10.0, "手续费": 3.0},
        {"操作": "其它", "金额": 999.0, "手续费": 4.0},
    ])

    result = calculate_trade_cashflows(trades)

    assert result["现金流"].tolist() == [-101.0, 98.0, 7.0, -4.0]
