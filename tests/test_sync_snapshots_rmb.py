import pandas as pd

from scripts.snapshot_rmb import attach_previous_rmb_snapshot_context, select_pending_rmb_snapshots


def test_attach_previous_rmb_snapshot_context_uses_existing_previous_snapshot_for_first_incremental_day():
    current_batch = pd.DataFrame([
        {
            "账户": "招商银行",
            "持有人": "胡向东",
            "代码": "Au99.99",
            "清仓次数": 0,
            "日期": pd.Timestamp("2026-05-18"),
            "计算金额(人民币)": 1098465.17,
        }
    ])
    previous_snapshots = pd.DataFrame([
        {
            "账户": "招商银行",
            "持有人": "胡向东",
            "代码": "Au99.99",
            "清仓次数": 0,
            "日期": pd.Timestamp("2026-05-15"),
            "计算金额(人民币)": 1105409.62,
        }
    ])

    result = attach_previous_rmb_snapshot_context(current_batch, previous_snapshots)

    current_row = result[result["_to_write"]].iloc[0]
    assert current_row["前日计算金额"] == 1105409.62


def test_attach_previous_rmb_snapshot_context_marks_previous_rows_as_context_only():
    current_batch = pd.DataFrame([
        {
            "账户": "招商银行",
            "持有人": "胡向东",
            "代码": "Au99.99",
            "清仓次数": 0,
            "日期": pd.Timestamp("2026-05-18"),
            "计算金额(人民币)": 1098465.17,
        }
    ])
    previous_snapshots = pd.DataFrame([
        {
            "账户": "招商银行",
            "持有人": "胡向东",
            "代码": "Au99.99",
            "清仓次数": 0,
            "日期": pd.Timestamp("2026-05-15"),
            "计算金额(人民币)": 1105409.62,
        }
    ])

    result = attach_previous_rmb_snapshot_context(current_batch, previous_snapshots)

    assert len(result[result["_to_write"]]) == 1
    assert result[~result["_to_write"]].iloc[0]["日期"] == pd.Timestamp("2026-05-15")


def test_select_pending_rmb_snapshots_includes_missing_and_null_rmb_value_rows():
    base_snapshots = pd.DataFrame([
        {
            "账户": "招商银行",
            "持有人": "胡向东",
            "代码": "Au99.99",
            "日期": pd.Timestamp("2026-05-18"),
            "清仓次数": 0,
            "数量": 100.0,
            "计算金额(本币)": 1098465.17,
        },
        {
            "账户": "国泰海通",
            "持有人": "张虹",
            "代码": "513870",
            "日期": pd.Timestamp("2026-05-18"),
            "清仓次数": 0,
            "数量": 1000.0,
            "计算金额(本币)": 915235.20,
        },
        {
            "账户": "老虎证券",
            "持有人": "张虹",
            "代码": "TLT",
            "日期": pd.Timestamp("2026-05-18"),
            "清仓次数": 0,
            "数量": 500.0,
            "计算金额(本币)": 116851.91,
        },
    ])
    rmb_snapshots = pd.DataFrame([
        {
            "账户": "招商银行",
            "持有人": "胡向东",
            "代码": "Au99.99",
            "日期": pd.Timestamp("2026-05-18"),
            "清仓次数": 0,
            "数量": 100.0,
            "净值(人民币)": None,
            "计算金额(人民币)": None,
        },
        {
            "账户": "国泰海通",
            "持有人": "张虹",
            "代码": "513870",
            "日期": pd.Timestamp("2026-05-18"),
            "清仓次数": 0,
            "数量": 1000.0,
            "净值(人民币)": 1.93,
            "计算金额(人民币)": 915235.20,
        },
    ])

    result = select_pending_rmb_snapshots(base_snapshots, rmb_snapshots)

    assert set(result["代码"]) == {"Au99.99", "TLT"}
