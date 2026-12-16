"""数据检查端点 — 校验快照表累计收益与交易记录的一致性"""

from typing import Dict, Any

from fastapi import APIRouter, Request

from db.connection import get_db_connection
from auth.jwt import require_admin

import logging

logger = logging.getLogger(__name__)
router = APIRouter()


def _fetch_snapshot_targets(cursor, table_name: str) -> list:
    """获取快照表中每个 (账户, 持有人, 代码) 的清仓次数最大且日期最大的记录。"""
    cursor.execute(f"""
        SELECT s.*
        FROM {table_name} s
        INNER JOIN (
            SELECT 账户, 持有人, 代码, MAX(清仓次数) as max_cc
            FROM {table_name}
            GROUP BY 账户, 持有人, 代码
        ) g1 ON s.账户 = g1.账户 AND s.持有人 = g1.持有人
             AND s.代码 = g1.代码 AND s.清仓次数 = g1.max_cc
        INNER JOIN (
            SELECT 账户, 持有人, 代码, 清仓次数, MAX(日期) as max_date
            FROM {table_name}
            GROUP BY 账户, 持有人, 代码, 清仓次数
        ) g2 ON s.账户 = g2.账户 AND s.持有人 = g2.持有人
             AND s.代码 = g2.代码 AND s.清仓次数 = g2.清仓次数
             AND s.日期 = g2.max_date
    """)
    return cursor.fetchall()


def _fetch_trans_returns_base(cursor) -> dict:
    """按 (账户, 持有人, 代码, 清仓次数) 汇总交易记录本币累计收益。"""
    cursor.execute("""
        SELECT 账户, 持有人, 代码, 清仓次数,
            COALESCE(SUM(CASE WHEN 操作 = '卖出' THEN 金额 ELSE 0 END), 0) +
            COALESCE(SUM(CASE WHEN 操作 = '现金分红' THEN 金额 ELSE 0 END), 0) -
            COALESCE(SUM(CASE WHEN 操作 = '买入' THEN 金额 ELSE 0 END), 0) -
            COALESCE(SUM(COALESCE(手续费, 0)), 0) as trans_return
        FROM asset_transactions
        GROUP BY 账户, 持有人, 代码, 清仓次数
    """)
    result = {}
    for row in cursor.fetchall():
        key = (row["账户"], row["持有人"], row["代码"], row["清仓次数"])
        result[key] = float(row["trans_return"] or 0)
    return result


def _fetch_trans_returns_rmb(cursor) -> dict:
    """按 (账户, 持有人, 代码, 清仓次数) 汇总交易记录人民币累计收益。

    汇率匹配使用 backward asof 策略：取 ≤ 交易日期的最新汇率，
    与快照计算脚本 safe_merge_asof_by_currency 行为一致。
    """
    cursor.execute("""
        SELECT t.账户, t.持有人, t.代码, t.清仓次数,
            COALESCE(SUM(CASE WHEN t.操作 = '卖出'
                THEN t.金额 * COALESCE(e.汇率, 1) ELSE 0 END), 0) +
            COALESCE(SUM(CASE WHEN t.操作 = '现金分红'
                THEN t.金额 * COALESCE(e.汇率, 1) ELSE 0 END), 0) -
            COALESCE(SUM(CASE WHEN t.操作 = '买入'
                THEN t.金额 * COALESCE(e.汇率, 1) ELSE 0 END), 0) -
            COALESCE(SUM(COALESCE(t.手续费, 0) * COALESCE(e.汇率, 1)), 0) as trans_return_rmb
        FROM asset_transactions t
        LEFT JOIN exchange_rate e ON t.币种 = e.币种
            AND e.日期 = (
                SELECT MAX(e2.日期) FROM exchange_rate e2
                WHERE e2.币种 = t.币种 AND e2.日期 <= t.日期
            )
        GROUP BY t.账户, t.持有人, t.代码, t.清仓次数
    """)
    result = {}
    for row in cursor.fetchall():
        key = (row["账户"], row["持有人"], row["代码"], row["清仓次数"])
        result[key] = float(row["trans_return_rmb"] or 0)
    return result


def _build_check_results(snapshots: list, trans_returns: dict,
                         cum_return_field: str, calc_amount_field: str) -> list:
    """对比快照累计收益与交易记录计算的累计收益，返回差异列表。"""
    results = []
    for s in snapshots:
        key = (s["账户"], s["持有人"], s["代码"], s["清仓次数"])
        trans_ret = trans_returns.get(key, 0)
        calc_amount = float(s.get(calc_amount_field) or 0)
        snapshot_cum = float(s.get(cum_return_field) or 0)

        trans_cum = calc_amount + trans_ret
        diff = round(snapshot_cum - trans_cum, 2)

        if abs(diff) > 0.005:
            results.append({
                "账户": s["账户"],
                "持有人": s["持有人"],
                "代码": s["代码"],
                "名称": s.get("名称", ""),
                "清仓次数": s["清仓次数"],
                "快照累计收益": round(snapshot_cum, 2),
                "记录表累计收益": round(trans_cum, 2),
                "差异": diff,
            })

    results.sort(key=lambda r: abs(r["差异"]), reverse=True)
    return results


@router.post("/api/admin/data-check", summary="数据检查",
             description="校验本币快照表和人民币快照表的累计收益与交易记录计算值是否一致")
def run_data_check(request: Request) -> Dict[str, Any]:
    require_admin(request)
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # --- 本币表检查 ---
        base_snapshots = _fetch_snapshot_targets(cursor, "daily_asset_snapshots")
        base_trans = _fetch_trans_returns_base(cursor)
        base_results = _build_check_results(
            base_snapshots, base_trans,
            cum_return_field="累计收益(本币)",
            calc_amount_field="计算金额(本币)"
        )

        # --- 人民币表检查 ---
        rmb_snapshots = _fetch_snapshot_targets(cursor, "daily_asset_snapshots_rmb")
        rmb_trans = _fetch_trans_returns_rmb(cursor)
        rmb_results = _build_check_results(
            rmb_snapshots, rmb_trans,
            cum_return_field="累计收益(人民币)",
            calc_amount_field="计算金额(人民币)"
        )

        return {
            "success": True,
            "code": 200,
            "message": f"数据检查完成，本币差异{len(base_results)}条，人民币差异{len(rmb_results)}条",
            "data": {
                "base_currency": {
                    "total_checked": len(base_snapshots),
                    "discrepancies": len(base_results),
                    "items": base_results,
                },
                "rmb": {
                    "total_checked": len(rmb_snapshots),
                    "discrepancies": len(rmb_results),
                    "items": rmb_results,
                },
            }
        }
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()
