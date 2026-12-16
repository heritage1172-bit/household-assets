"""统计分析报表端点 — 资产配置比例、收益趋势、年化收益率等。"""

from datetime import datetime, date as date_type
from typing import Dict, Any, List, Optional, Tuple
from fastapi import APIRouter, HTTPException, Request

from db.connection import get_db_connection
from auth.jwt import get_current_username, get_user_permissions
from routes.holdings_common import get_user_ratios, build_ratio_where, build_ratio_join, apply_ratios_to_records, safe_float
from models.schemas import DateParam, AnnualizedReturnParams, PeriodReturnsParams

from utils.xirr_calculator import (
    build_cash_flows, aggregate_cash_flows, compute_xirr_result, compute_annualized_pct,
)

import logging
import bisect
import time

logger = logging.getLogger(__name__)
router = APIRouter()


# ---------------------- 通用辅助函数 ----------------------

def _to_date(d):
    """统一各种日期类型为 date。"""
    if d is None:
        return None
    if isinstance(d, datetime):
        return d.date()
    if isinstance(d, date_type):
        return d
    if isinstance(d, str):
        return datetime.strptime(d, "%Y-%m-%d").date()
    return d


# ---------------------- 资产配置比例 ----------------------


@router.post("/api/reports/allocation", summary="资产配置比例",
             description="获取指定日期各资产配置类别的配置比例（人民币快照 JOIN 资产代码映射），含现金与不含现金两个版本")
def get_allocation(params: DateParam, request: Request) -> Dict[str, Any]:
    conn = None
    try:
        username = get_current_username(request)
        perms = get_user_permissions(username)

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 用户权限筛选
        is_admin = perms.get("type") == "all"
        ratio_where = ""
        ratio_params = []
        ratio_join = ""
        ratio_multiply = "1.0"

        if not is_admin:
            user_ratios = get_user_ratios(conn, username, params.date)
            ratio_where, ratio_params = build_ratio_where(user_ratios, table_alias="s")
            if user_ratios:
                ratio_join, ratio_multiply, ratio_join_params = build_ratio_join(
                    username, params.date, table_alias="s")

        # LEFT JOIN asset_codes 获取资产配置，按资产配置汇总计算金额(人民币)
        # 非管理员用户通过 user_account_bindings LEFT JOIN 乘以持有比例
        query = f"""
            SELECT
                COALESCE(ac.资产配置, '未分类') AS 资产配置,
                ROUND(SUM(s.`计算金额(人民币)` * {ratio_multiply}), 2) AS 总金额
            FROM daily_asset_snapshots_rmb s
            {ratio_join}
            LEFT JOIN asset_codes ac ON ac.代码 = s.代码
            WHERE s.日期 = %s
            AND s.投资类型 = '配置'
            {ratio_where}
            GROUP BY COALESCE(ac.资产配置, '未分类')
            ORDER BY 总金额 DESC
        """

        params_list = (ratio_join_params if not is_admin and user_ratios else []) + [params.date] + ratio_params
        cursor.execute(query, params_list)
        rows = cursor.fetchall()

        if not rows:
            return {
                "success": True,
                "code": 200,
                "message": "所选日期无快照数据",
                "data": []
            }

        # 计算含现金与不含现金两个版本
        total_with_cash = sum(row["总金额"] for row in rows)
        total_without_cash = sum(row["总金额"] for row in rows if row["资产配置"] != "现金")

        allocations_with_cash = []
        allocations_without_cash = []

        for row in rows:
            pct_with_cash = round(row["总金额"] / total_with_cash * 100, 2) if total_with_cash > 0 else 0
            allocations_with_cash.append({
                "资产配置": row["资产配置"],
                "总金额": row["总金额"],
                "占比": pct_with_cash
            })

            if row["资产配置"] != "现金":
                pct_without_cash = round(row["总金额"] / total_without_cash * 100, 2) if total_without_cash > 0 else 0
                allocations_without_cash.append({
                    "资产配置": row["资产配置"],
                    "总金额": row["总金额"],
                    "占比": pct_without_cash
                })

        return {
            "success": True,
            "code": 200,
            "message": "获取配置比例成功",
            "data": {
                "allocations_with_cash": allocations_with_cash,
                "allocations_without_cash": allocations_without_cash,
                "total_amount_with_cash": round(total_with_cash, 2),
                "total_amount_without_cash": round(total_without_cash, 2),
                "date": params.date
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取配置比例失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取配置比例失败: {str(e)}")
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


# ---------------------- 年化收益率（XIRR）— 共用 backend/utils/xirr.py ----------------------


def _build_annualized_filter_where(params: AnnualizedReturnParams) -> tuple:
    """构建年化收益查询的动态 WHERE 条件。

    Returns:
        (where_clause, params_list) — where_clause 以 "AND" 开头
    """
    where_parts = []
    where_params = []

    if params.account:
        where_parts.append(" AND 账户 = %s")
        where_params.append(params.account)
    if params.holder:
        where_parts.append(" AND 持有人 = %s")
        where_params.append(params.holder)
    if params.portfolioType:
        where_parts.append(" AND 投资类型 = %s")
        where_params.append(params.portfolioType)
    if params.portfolioSubtype:
        where_parts.append(" AND 投资子类型 = %s")
        where_params.append(params.portfolioSubtype)
    if params.keyword:
        kw = f"%{params.keyword}%"
        where_parts.append(" AND (代码 LIKE %s OR 名称 LIKE %s)")
        where_params.extend([kw, kw])
    else:
        if params.code:
            where_parts.append(" AND 代码 = %s")
            where_params.append(params.code)
        if params.name:
            where_parts.append(" AND 名称 = %s")
            where_params.append(params.name)

    return "".join(where_parts), where_params


@router.post("/api/reports/annualized-return", summary="年化收益率",
             description="根据筛选条件计算年化收益率（XIRR），支持日期范围和多种筛选维度")
def get_annualized_return(params: AnnualizedReturnParams, request: Request) -> Dict[str, Any]:
    # 本币模式：走独立处理函数
    if params.currency == "本币":
        return _get_annualized_return_local(params, request)

    # 市场模式：走市场分组处理函数
    if params.currency == "市场":
        return _get_annualized_return_market(params, request)

    conn = None
    cursor = None
    try:
        username = get_current_username(request)
        perms = get_user_permissions(username)

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # --- 用户权限筛选 ---
        is_admin = perms.get("type") == "all"
        ratio_where = ""
        ratio_params: list = []
        user_ratios = {}

        if not is_admin:
            today_str = date_type.today().isoformat()
            user_ratios = get_user_ratios(conn, username, today_str)
            ratio_where, ratio_params = build_ratio_where(user_ratios)

        # --- 用户指定的筛选条件 ---
        filter_where, filter_params = _build_annualized_filter_where(params)

        # --- 确定日期范围 ---
        now = datetime.now()
        start_date_input = params.start_date or f"{now.year}-01-01"
        end_date_input = params.end_date or now.strftime("%Y-%m-%d")

        start_date_dt = datetime.strptime(start_date_input, "%Y-%m-%d").date()
        end_date_dt = datetime.strptime(end_date_input, "%Y-%m-%d").date()

        # --- 合并查询 trade_date：一次获取各市场 T-1 和 T 日期 ---
        trade_query = """
            SELECT
                市场,
                MAX(CASE WHEN 日期 < %s THEN 日期 END) as pre_max,
                MAX(CASE WHEN 日期 <= %s THEN 日期 END) as end_max
            FROM trade_date
            WHERE 市场 IN ('A股', '港股', '美股')
            GROUP BY 市场
        """
        cursor.execute(trade_query, (start_date_input, end_date_input))
        market_dates = {row["市场"]: {"pre": row["pre_max"], "end": row["end_max"]}
                        for row in cursor.fetchall()}

        # 补充 pre 缺失的市场（用最早交易日）
        required_markets = {"A股", "港股", "美股"}
        missing_pre = [m for m in required_markets
                       if m not in market_dates or market_dates[m]["pre"] is None]
        if missing_pre:
            fallback_query = """
                SELECT 市场, MIN(日期) as 最小日期
                FROM trade_date
                WHERE 市场 IN ({}) AND 日期 >= %s
                GROUP BY 市场
            """.format(", ".join(["%s"] * len(missing_pre)))
            cursor.execute(fallback_query, tuple(missing_pre) + (start_date_input,))
            for row in cursor.fetchall():
                mkt = row["市场"]
                if mkt not in market_dates:
                    market_dates[mkt] = {"pre": None, "end": None}
                market_dates[mkt]["pre"] = row["最小日期"]

        a_stock_start = market_dates.get("A股", {}).get("pre")
        hk_stock_start = market_dates.get("港股", {}).get("pre")
        us_stock_start = market_dates.get("美股", {}).get("pre")
        a_stock_end = market_dates.get("A股", {}).get("end")
        hk_stock_end = market_dates.get("港股", {}).get("end")
        us_stock_end = market_dates.get("美股", {}).get("end")

        if not any([a_stock_start, hk_stock_start, us_stock_start]):
            return {
                "success": True, "code": 200,
                "message": "所选日期范围内无交易日数据",
                "data": {"xirr": None, "total_return": 0, "cash_flows": []}
            }

        # --- 查询 daily_asset_snapshots_rmb ---
        snapshot_conditions = []
        snapshot_params_list = []
        if a_stock_start and a_stock_end:
            snapshot_conditions.append("(币种 = '人民币' AND (日期 = %s OR 日期 = %s))")
            snapshot_params_list.extend([a_stock_start, a_stock_end])
        if hk_stock_start and hk_stock_end:
            snapshot_conditions.append("(币种 = '港币' AND (日期 = %s OR 日期 = %s))")
            snapshot_params_list.extend([hk_stock_start, hk_stock_end])
        if us_stock_start and us_stock_end:
            snapshot_conditions.append("(币种 = '美元' AND (日期 = %s OR 日期 = %s))")
            snapshot_params_list.extend([us_stock_start, us_stock_end])

        if snapshot_conditions:
            # 用额外括号包裹 OR 条件，确保 filter_where 作用于整体而非仅最后一个 OR 分支
            snapshot_query = f"""
                SELECT 账户, 持有人, 代码, 名称, 日期, `计算金额(人民币)`, 币种, 清仓次数
                FROM daily_asset_snapshots_rmb
                WHERE (({") OR (".join(snapshot_conditions)}))
                {filter_where}
                {ratio_where}
            """
            cursor.execute(snapshot_query, snapshot_params_list + filter_params + ratio_params)
            snapshot_rows = cursor.fetchall()
        else:
            snapshot_rows = []

        # --- 查询 asset_transactions ---
        tx_conditions = []
        tx_params_list = []
        if a_stock_start and a_stock_end:
            tx_conditions.append("(日期 >= %s AND 日期 <= %s)")
            tx_params_list.extend([a_stock_start, a_stock_end])
        if hk_stock_start and hk_stock_end:
            tx_conditions.append("(日期 >= %s AND 日期 <= %s)")
            tx_params_list.extend([hk_stock_start, hk_stock_end])
        if us_stock_start and us_stock_end:
            tx_conditions.append("(日期 >= %s AND 日期 <= %s)")
            tx_params_list.extend([us_stock_start, us_stock_end])

        if tx_conditions:
            # 用额外括号包裹 OR 条件，确保 filter_where 作用于整体而非仅最后一个 OR 分支
            tx_query = f"""
                SELECT 账户, 持有人, 代码, 名称, 日期, 操作, 金额, 手续费, 币种, 清仓次数
                FROM asset_transactions
                WHERE (({") OR (".join(tx_conditions)}))
                {filter_where}
                {ratio_where}
            """
            cursor.execute(tx_query, tx_params_list + filter_params + ratio_params)
            tx_rows = cursor.fetchall()
        else:
            tx_rows = []

        # --- 查询 daily_nav 汇率（合并 USDCNH + USDHKD 起始日期查询）---
        usd_start_date = None
        hkd_start_date = None

        # 一次查询获取两种汇率的有效起始日期
        nav_start_parts = []
        nav_start_params = []
        if us_stock_start:
            nav_start_parts.append("(代码 = 'USDCNH.FXCM' AND 日期 <= %s)")
            nav_start_params.append(us_stock_start)
        if hk_stock_start:
            nav_start_parts.append("(代码 = 'USDHKD.FXCM' AND 日期 <= %s)")
            nav_start_params.append(hk_stock_start)

        if nav_start_parts:
            cursor.execute(
                "SELECT 代码, MAX(日期) as 最大日期 FROM daily_nav WHERE "
                + " OR ".join(nav_start_parts) + " GROUP BY 代码",
                nav_start_params
            )
            for row in cursor.fetchall():
                if row["代码"] == "USDCNH.FXCM":
                    usd_start_date = row["最大日期"]
                elif row["代码"] == "USDHKD.FXCM":
                    hkd_start_date = row["最大日期"]

        # 查询汇率数据
        nav_conditions = []
        nav_params_list = []
        if usd_start_date and us_stock_end:
            nav_conditions.append("(代码 = 'USDCNH.FXCM' AND 日期 BETWEEN %s AND %s)")
            nav_params_list.extend([usd_start_date, us_stock_end])
        if hkd_start_date and hk_stock_end:
            nav_conditions.append("(代码 = 'USDHKD.FXCM' AND 日期 BETWEEN %s AND %s)")
            nav_params_list.extend([hkd_start_date, hk_stock_end])

        nav_records = []
        if nav_conditions:
            nav_query = f"""
                SELECT 代码, 日期, 净值
                FROM daily_nav
                WHERE {" OR ".join(nav_conditions)}
                ORDER BY 日期 ASC
            """
            cursor.execute(nav_query, nav_params_list)
            nav_records = cursor.fetchall()

        cursor.close()
        conn.close()
        conn = None

        # 统一交易日日期
        a_stock_start = _to_date(a_stock_start)
        hk_stock_start = _to_date(hk_stock_start)
        us_stock_start = _to_date(us_stock_start)
        a_stock_end = _to_date(a_stock_end)
        hk_stock_end = _to_date(hk_stock_end)
        us_stock_end = _to_date(us_stock_end)

        # --- 构建汇率映射（按日期） ---
        usd_rates: Dict[str, float] = {}   # date_str -> USDCNH 汇率
        hkd_rates: Dict[str, float] = {}   # date_str -> USDHKD 汇率
        for r in nav_records:
            date_key = r["日期"].strftime("%Y-%m-%d") if isinstance(r["日期"], datetime) else str(r["日期"])
            if r["代码"] == "USDCNH.FXCM":
                usd_rates[date_key] = float(r["净值"])
            elif r["代码"] == "USDHKD.FXCM":
                hkd_rates[date_key] = float(r["净值"])

        # 预构建排序键列表，用于 bisect 加速查找（O(log n) vs 旧 O(n)）
        _usd_keys = sorted(usd_rates.keys())
        _hkd_keys = sorted(hkd_rates.keys())

        def get_rate(date_obj, rate_dict: Dict[str, float], sorted_keys: list) -> float:
            """获取指定日期的汇率，无精确匹配时使用最近历史汇率（二分查找）。"""
            if not rate_dict or not sorted_keys:
                return 1.0
            if isinstance(date_obj, datetime):
                date_str = date_obj.strftime("%Y-%m-%d")
            elif isinstance(date_obj, date_type):
                date_str = date_obj.strftime("%Y-%m-%d")
            else:
                date_str = str(date_obj)
            if date_str in rate_dict:
                return rate_dict[date_str]
            # 二分查找最近的历史汇率
            idx = bisect.bisect_right(sorted_keys, date_str) - 1
            if idx >= 0:
                return rate_dict[sorted_keys[idx]]
            return 1.0

        # --- 合并所有记录 ---
        all_records = []
        for r in snapshot_rows:
            r["操作"] = r.get("操作") or 0  # 快照记录的操作为 0（持仓状态）
            r["金额"] = r.get("金额") or 0
            r["手续费"] = r.get("手续费") or 0
            all_records.append(r)
        for r in tx_rows:
            r["计算金额(人民币)"] = r.get("计算金额(人民币)") or 0
            all_records.append(r)

        # 对非管理员用户应用持有比例（持仓市值、交易金额、手续费均需按比例缩放）
        if not is_admin and user_ratios:
            all_records = apply_ratios_to_records(all_records, user_ratios,
                                                  fields=["计算金额(人民币)", "金额", "手续费"])

        if not all_records:
            return {
                "success": True, "code": 200,
                "message": "所选条件下无数据",
                "data": {"xirr": None, "total_return": 0, "cash_flows": []}
            }

        # --- 构建汇率查找闭包（供共享 XIRR 模块使用）---
        def _exchange_rate_fn(record_date, currency):
            if currency == "人民币":
                return 1.0
            elif currency == "港币":
                usd_rate = get_rate(record_date, usd_rates, _usd_keys)
                hkd_rate = get_rate(record_date, hkd_rates, _hkd_keys)
                return usd_rate / hkd_rate if hkd_rate != 0 else 1.0
            elif currency == "美元":
                return get_rate(record_date, usd_rates, _usd_keys)
            else:
                return 1.0

        # --- 使用共享 XIRR 模块计算现金流和年化收益率 ---
        market_start_dates = {"人民币": a_stock_start, "港币": hk_stock_start, "美元": us_stock_start}
        market_end_dates = {"人民币": a_stock_end, "港币": hk_stock_end, "美元": us_stock_end}

        entries = build_cash_flows(
            records=all_records,
            market_start_dates=market_start_dates,
            market_end_dates=market_end_dates,
            user_start_date=start_date_dt,
            user_end_date=end_date_dt,
            amount_field="计算金额(人民币)",
            exchange_rate_fn=_exchange_rate_fn,
        )

        aggregated = aggregate_cash_flows(entries)

        if len(aggregated) < 2:
            return {
                "success": True, "code": 200,
                "message": "现金流记录不足，无法计算年化收益率",
                "data": {
                    "xirr": None,
                    "total_return": round(sum(v for _, v in aggregated), 2),
                    "cash_flows": [
                        {"date": d.strftime("%Y-%m-%d"), "amount": v}
                        for d, v in aggregated
                    ]
                }
            }

        result = compute_xirr_result(aggregated, start_date_input, end_date_input)
        return {
            "success": True,
            "code": 200,
            "message": "年化收益率计算完成",
            "data": result,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"计算年化收益率失败: {e}")
        raise HTTPException(status_code=500, detail=f"计算年化收益率失败: {str(e)}")
    finally:
        if conn and conn.is_connected():
            try:
                if cursor:
                    cursor.close()
                conn.close()
            except Exception:
                pass


def _get_annualized_return_local(params: AnnualizedReturnParams, request: Request) -> Dict[str, Any]:
    """本币模式年化收益率计算：按人民币/美元/港币分别计算 XIRR，不做币种换算。"""
    conn = None
    cursor = None
    try:
        username = get_current_username(request)
        perms = get_user_permissions(username)

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # --- 用户权限筛选 ---
        is_admin = perms.get("type") == "all"
        ratio_where = ""
        ratio_params: list = []
        user_ratios = {}

        if not is_admin:
            today_str = date_type.today().isoformat()
            user_ratios = get_user_ratios(conn, username, today_str)
            ratio_where, ratio_params = build_ratio_where(user_ratios)

        # --- 用户指定的筛选条件 ---
        filter_where, filter_params = _build_annualized_filter_where(params)

        # --- 确定日期范围 ---
        now = datetime.now()
        start_date_input = params.start_date or f"{now.year}-01-01"
        end_date_input = params.end_date or now.strftime("%Y-%m-%d")

        start_date_dt = datetime.strptime(start_date_input, "%Y-%m-%d").date()
        end_date_dt = datetime.strptime(end_date_input, "%Y-%m-%d").date()

        # --- 查询 trade_date：获取各市场 T-1 和 T 日期 ---
        trade_query = """
            SELECT
                市场,
                MAX(CASE WHEN 日期 < %s THEN 日期 END) as pre_max,
                MAX(CASE WHEN 日期 <= %s THEN 日期 END) as end_max
            FROM trade_date
            WHERE 市场 IN ('A股', '港股', '美股')
            GROUP BY 市场
        """
        cursor.execute(trade_query, (start_date_input, end_date_input))
        market_dates = {row["市场"]: {"pre": row["pre_max"], "end": row["end_max"]}
                        for row in cursor.fetchall()}

        required_markets = {"A股", "港股", "美股"}
        missing_pre = [m for m in required_markets
                       if m not in market_dates or market_dates[m]["pre"] is None]
        if missing_pre:
            fallback_query = """
                SELECT 市场, MIN(日期) as 最小日期
                FROM trade_date
                WHERE 市场 IN ({}) AND 日期 >= %s
                GROUP BY 市场
            """.format(", ".join(["%s"] * len(missing_pre)))
            cursor.execute(fallback_query, tuple(missing_pre) + (start_date_input,))
            for row in cursor.fetchall():
                mkt = row["市场"]
                if mkt not in market_dates:
                    market_dates[mkt] = {"pre": None, "end": None}
                market_dates[mkt]["pre"] = row["最小日期"]

        a_stock_start = market_dates.get("A股", {}).get("pre")
        hk_stock_start = market_dates.get("港股", {}).get("pre")
        us_stock_start = market_dates.get("美股", {}).get("pre")
        a_stock_end = market_dates.get("A股", {}).get("end")
        hk_stock_end = market_dates.get("港股", {}).get("end")
        us_stock_end = market_dates.get("美股", {}).get("end")

        if not any([a_stock_start, hk_stock_start, us_stock_start]):
            return {
                "success": True, "code": 200,
                "message": "所选日期范围内无交易日数据",
                "data": {
                    "currency": "本币",
                    "start_date": start_date_input,
                    "end_date": end_date_input,
                    "results": {
                        "人民币": {"xirr": None, "xirr_pct": None, "total_return": 0, "cash_flows": []},
                        "美元": {"xirr": None, "xirr_pct": None, "total_return": 0, "cash_flows": []},
                        "港币": {"xirr": None, "xirr_pct": None, "total_return": 0, "cash_flows": []},
                    }
                }
            }

        # --- 查询 daily_asset_snapshots（本币表）---
        snapshot_conditions = []
        snapshot_params_list = []
        if a_stock_start and a_stock_end:
            snapshot_conditions.append("(币种 = '人民币' AND (日期 = %s OR 日期 = %s))")
            snapshot_params_list.extend([a_stock_start, a_stock_end])
        if hk_stock_start and hk_stock_end:
            snapshot_conditions.append("(币种 = '港币' AND (日期 = %s OR 日期 = %s))")
            snapshot_params_list.extend([hk_stock_start, hk_stock_end])
        if us_stock_start and us_stock_end:
            snapshot_conditions.append("(币种 = '美元' AND (日期 = %s OR 日期 = %s))")
            snapshot_params_list.extend([us_stock_start, us_stock_end])

        if snapshot_conditions:
            snapshot_query = f"""
                SELECT 账户, 持有人, 代码, 名称, 日期, `计算金额(本币)`, 币种, 清仓次数
                FROM daily_asset_snapshots
                WHERE (({") OR (".join(snapshot_conditions)}))
                {filter_where}
                {ratio_where}
            """
            cursor.execute(snapshot_query, snapshot_params_list + filter_params + ratio_params)
            snapshot_rows = cursor.fetchall()
        else:
            snapshot_rows = []

        # --- 查询 asset_transactions ---
        tx_conditions = []
        tx_params_list = []
        if a_stock_start and a_stock_end:
            tx_conditions.append("(日期 >= %s AND 日期 <= %s)")
            tx_params_list.extend([a_stock_start, a_stock_end])
        if hk_stock_start and hk_stock_end:
            tx_conditions.append("(日期 >= %s AND 日期 <= %s)")
            tx_params_list.extend([hk_stock_start, hk_stock_end])
        if us_stock_start and us_stock_end:
            tx_conditions.append("(日期 >= %s AND 日期 <= %s)")
            tx_params_list.extend([us_stock_start, us_stock_end])

        if tx_conditions:
            tx_query = f"""
                SELECT 账户, 持有人, 代码, 名称, 日期, 操作, 金额, 手续费, 币种, 清仓次数
                FROM asset_transactions
                WHERE (({") OR (".join(tx_conditions)}))
                {filter_where}
                {ratio_where}
            """
            cursor.execute(tx_query, tx_params_list + filter_params + ratio_params)
            tx_rows = cursor.fetchall()
        else:
            tx_rows = []

        cursor.close()
        conn.close()
        conn = None

        # --- 辅助：统一日期为 date 类型 ---
        def _to_date(d):
            if d is None:
                return None
            if isinstance(d, datetime):
                return d.date()
            if isinstance(d, str):
                return datetime.strptime(d, "%Y-%m-%d").date()
            return d

        a_stock_start = _to_date(a_stock_start)
        hk_stock_start = _to_date(hk_stock_start)
        us_stock_start = _to_date(us_stock_start)
        a_stock_end = _to_date(a_stock_end)
        hk_stock_end = _to_date(hk_stock_end)
        us_stock_end = _to_date(us_stock_end)

        # --- 合并所有记录（本币模式：exchange_rate 恒为 1.0）---
        all_records = []
        for r in snapshot_rows:
            r["操作"] = r.get("操作") or 0
            r["金额"] = r.get("金额") or 0
            r["手续费"] = r.get("手续费") or 0
            # 统一字段名，方便后续计算
            r["计算金额(本币)"] = r.get("计算金额(本币)") or 0
            all_records.append(r)
        for r in tx_rows:
            r["计算金额(本币)"] = 0  # 交易记录无此字段
            all_records.append(r)

        # 对非管理员用户应用持有比例
        if not is_admin and user_ratios:
            all_records = apply_ratios_to_records(all_records, user_ratios,
                                                  fields=["计算金额(本币)", "金额", "手续费"])

        if not all_records:
            return {
                "success": True, "code": 200,
                "message": "所选条件下无数据",
                "data": {
                    "currency": "本币",
                    "start_date": start_date_input,
                    "end_date": end_date_input,
                    "results": {
                        "人民币": {"xirr": None, "xirr_pct": None, "total_return": 0, "cash_flows": []},
                        "美元": {"xirr": None, "xirr_pct": None, "total_return": 0, "cash_flows": []},
                        "港币": {"xirr": None, "xirr_pct": None, "total_return": 0, "cash_flows": []},
                    }
                }
            }

        # --- 使用共享 XIRR 模块按币种分别计算（本币模式：汇率为 1.0）---
        market_start_dates = {"人民币": a_stock_start, "港币": hk_stock_start, "美元": us_stock_start}
        market_end_dates = {"人民币": a_stock_end, "港币": hk_stock_end, "美元": us_stock_end}

        results = {}
        for ccy in ["人民币", "美元", "港币"]:
            # 按币种筛选记录
            ccy_records = [r for r in all_records if r.get("币种", "人民币") == ccy]
            if not ccy_records:
                results[ccy] = {
                    "xirr": None, "xirr_pct": None,
                    "total_return": 0, "cash_flows": [],
                }
                continue

            entries = build_cash_flows(
                records=ccy_records,
                market_start_dates=market_start_dates,
                market_end_dates=market_end_dates,
                user_start_date=start_date_dt,
                user_end_date=end_date_dt,
                amount_field="计算金额(本币)",
                exchange_rate_fn=lambda d, c: 1.0,
            )

            aggregated = aggregate_cash_flows(entries)

            if len(aggregated) < 2:
                total_return = round(sum(v for _, v in aggregated), 2)
                results[ccy] = {
                    "xirr": None, "xirr_pct": None,
                    "total_return": total_return,
                    "cash_flows": [
                        {"date": d.strftime("%Y-%m-%d"), "amount": v}
                        for d, v in aggregated
                    ],
                }
                continue

            results[ccy] = compute_xirr_result(aggregated)

        return {
            "success": True,
            "code": 200,
            "message": "年化收益率计算完成（本币）",
            "data": {
                "currency": "本币",
                "start_date": start_date_input,
                "end_date": end_date_input,
                "results": results,
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"计算年化收益率（本币）失败: {e}")
        raise HTTPException(status_code=500, detail=f"计算年化收益率（本币）失败: {str(e)}")
    finally:
        if conn and conn.is_connected():
            try:
                if cursor:
                    cursor.close()
                conn.close()
            except Exception:
                pass


def _get_annualized_return_market(params: AnnualizedReturnParams, request: Request) -> Dict[str, Any]:
    """市场模式年化收益率计算：按资产市场(A股/港股/美股)分组计算 XIRR，统一折人民币。"""
    conn = None
    cursor = None
    try:
        username = get_current_username(request)
        perms = get_user_permissions(username)

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # --- 用户权限筛选 ---
        is_admin = perms.get("type") == "all"
        ratio_where = ""
        ratio_params: list = []
        user_ratios = {}

        if not is_admin:
            today_str = date_type.today().isoformat()
            user_ratios = get_user_ratios(conn, username, today_str)
            ratio_where, ratio_params = build_ratio_where(user_ratios)

        # --- 用户指定的筛选条件 ---
        filter_where, filter_params = _build_annualized_filter_where(params)

        # --- 确定日期范围 ---
        now = datetime.now()
        start_date_input = params.start_date or f"{now.year}-01-01"
        end_date_input = params.end_date or now.strftime("%Y-%m-%d")

        start_date_dt = datetime.strptime(start_date_input, "%Y-%m-%d").date()
        end_date_dt = datetime.strptime(end_date_input, "%Y-%m-%d").date()

        # --- 查询 trade_date：获取各市场 T-1 和 T 日期 ---
        trade_query = """
            SELECT
                市场,
                MAX(CASE WHEN 日期 < %s THEN 日期 END) as pre_max,
                MAX(CASE WHEN 日期 <= %s THEN 日期 END) as end_max
            FROM trade_date
            WHERE 市场 IN ('A股', '港股', '美股')
            GROUP BY 市场
        """
        cursor.execute(trade_query, (start_date_input, end_date_input))
        market_dates = {row["市场"]: {"pre": row["pre_max"], "end": row["end_max"]}
                        for row in cursor.fetchall()}

        required_markets = {"A股", "港股", "美股"}
        missing_pre = [m for m in required_markets
                       if m not in market_dates or market_dates[m]["pre"] is None]
        if missing_pre:
            fallback_query = """
                SELECT 市场, MIN(日期) as 最小日期
                FROM trade_date
                WHERE 市场 IN ({}) AND 日期 >= %s
                GROUP BY 市场
            """.format(", ".join(["%s"] * len(missing_pre)))
            cursor.execute(fallback_query, tuple(missing_pre) + (start_date_input,))
            for row in cursor.fetchall():
                mkt = row["市场"]
                if mkt not in market_dates:
                    market_dates[mkt] = {"pre": None, "end": None}
                market_dates[mkt]["pre"] = row["最小日期"]

        a_stock_start = market_dates.get("A股", {}).get("pre")
        hk_stock_start = market_dates.get("港股", {}).get("pre")
        us_stock_start = market_dates.get("美股", {}).get("pre")
        a_stock_end = market_dates.get("A股", {}).get("end")
        hk_stock_end = market_dates.get("港股", {}).get("end")
        us_stock_end = market_dates.get("美股", {}).get("end")

        if not any([a_stock_start, hk_stock_start, us_stock_start]):
            return {
                "success": True, "code": 200,
                "message": "所选日期范围内无交易日数据",
                "data": {
                    "currency": "市场",
                    "start_date": start_date_input,
                    "end_date": end_date_input,
                    "results": {}
                }
            }

        # 构建市场日期映射（市场名 → 日期）
        market_date_map = {}
        if a_stock_start and a_stock_end:
            market_date_map["A股"] = (a_stock_start, a_stock_end)
        if hk_stock_start and hk_stock_end:
            market_date_map["港股"] = (hk_stock_start, hk_stock_end)
        if us_stock_start and us_stock_end:
            market_date_map["美股"] = (us_stock_start, us_stock_end)

        # --- 查询 asset_codes 获取代码→资产市场映射 ---
        cursor.execute("SELECT 代码, COALESCE(资产市场, '其他') AS 资产市场 FROM asset_codes")
        code_market_map = {row["代码"]: row["资产市场"] for row in cursor.fetchall()}

        # --- 查询 daily_asset_snapshots_rmb（仅起止日期，与 RMB 模式一致）---
        # 收集各市场的起止交易日，去重后仅查询这些日期的快照
        snapshot_dates = set()
        if a_stock_start: snapshot_dates.add(a_stock_start)
        if a_stock_end: snapshot_dates.add(a_stock_end)
        if hk_stock_start: snapshot_dates.add(hk_stock_start)
        if hk_stock_end: snapshot_dates.add(hk_stock_end)
        if us_stock_start: snapshot_dates.add(us_stock_start)
        if us_stock_end: snapshot_dates.add(us_stock_end)

        # 计算整体日期范围（交易查询 + "其他"市场回退使用）
        overall_start = min(d for d in [a_stock_start, hk_stock_start, us_stock_start] if d)
        overall_end = max(d for d in [a_stock_end, hk_stock_end, us_stock_end] if d)

        if snapshot_dates:
            date_list = sorted(snapshot_dates)
            date_placeholders = ", ".join(["%s"] * len(date_list))
            snapshot_query = f"""
                SELECT 账户, 持有人, 代码, 名称, 日期, `计算金额(人民币)`, 币种, 清仓次数
                FROM daily_asset_snapshots_rmb
                WHERE 日期 IN ({date_placeholders})
                {filter_where}
                {ratio_where}
            """
            cursor.execute(snapshot_query, date_list + filter_params + ratio_params)
            snapshot_rows = cursor.fetchall()
        else:
            snapshot_rows = []

        # --- 查询 asset_transactions（覆盖全日期范围）---
        tx_query = f"""
            SELECT 账户, 持有人, 代码, 名称, 日期, 操作, 金额, 手续费, 币种, 清仓次数
            FROM asset_transactions
            WHERE 日期 >= %s AND 日期 <= %s
            {filter_where}
            {ratio_where}
        """
        cursor.execute(tx_query, [overall_start, overall_end] + filter_params + ratio_params)
        tx_rows = cursor.fetchall()

        # --- 查询 daily_nav 汇率 ---
        usd_start_date = None
        hkd_start_date = None

        nav_start_parts = []
        nav_start_params = []
        if us_stock_start:
            nav_start_parts.append("(代码 = 'USDCNH.FXCM' AND 日期 <= %s)")
            nav_start_params.append(us_stock_start)
        if hk_stock_start:
            nav_start_parts.append("(代码 = 'USDHKD.FXCM' AND 日期 <= %s)")
            nav_start_params.append(hk_stock_start)

        if nav_start_parts:
            cursor.execute(
                "SELECT 代码, MAX(日期) as 最大日期 FROM daily_nav WHERE "
                + " OR ".join(nav_start_parts) + " GROUP BY 代码",
                nav_start_params
            )
            for row in cursor.fetchall():
                if row["代码"] == "USDCNH.FXCM":
                    usd_start_date = row["最大日期"]
                elif row["代码"] == "USDHKD.FXCM":
                    hkd_start_date = row["最大日期"]

        nav_conditions = []
        nav_params_list = []
        if usd_start_date and us_stock_end:
            nav_conditions.append("(代码 = 'USDCNH.FXCM' AND 日期 BETWEEN %s AND %s)")
            nav_params_list.extend([usd_start_date, us_stock_end])
        if hkd_start_date and hk_stock_end:
            nav_conditions.append("(代码 = 'USDHKD.FXCM' AND 日期 BETWEEN %s AND %s)")
            nav_params_list.extend([hkd_start_date, hk_stock_end])

        nav_records = []
        if nav_conditions:
            nav_query = f"""
                SELECT 代码, 日期, 净值
                FROM daily_nav
                WHERE {" OR ".join(nav_conditions)}
                ORDER BY 日期 ASC
            """
            cursor.execute(nav_query, nav_params_list)
            nav_records = cursor.fetchall()

        cursor.close()
        conn.close()
        conn = None

        # --- 统一交易日日期 ---
        a_stock_start = _to_date(a_stock_start)
        hk_stock_start = _to_date(hk_stock_start)
        us_stock_start = _to_date(us_stock_start)
        a_stock_end = _to_date(a_stock_end)
        hk_stock_end = _to_date(hk_stock_end)
        us_stock_end = _to_date(us_stock_end)

        # --- 构建汇率映射 ---
        usd_rates: Dict[str, float] = {}
        hkd_rates: Dict[str, float] = {}
        for r in nav_records:
            date_key = r["日期"].strftime("%Y-%m-%d") if isinstance(r["日期"], datetime) else str(r["日期"])
            if r["代码"] == "USDCNH.FXCM":
                usd_rates[date_key] = float(r["净值"])
            elif r["代码"] == "USDHKD.FXCM":
                hkd_rates[date_key] = float(r["净值"])

        _usd_keys = sorted(usd_rates.keys())
        _hkd_keys = sorted(hkd_rates.keys())

        def get_rate(date_obj, rate_dict, sorted_keys):
            if not rate_dict or not sorted_keys:
                return 1.0
            if isinstance(date_obj, datetime):
                date_str = date_obj.strftime("%Y-%m-%d")
            elif isinstance(date_obj, date_type):
                date_str = date_obj.strftime("%Y-%m-%d")
            else:
                date_str = str(date_obj)
            if date_str in rate_dict:
                return rate_dict[date_str]
            idx = bisect.bisect_right(sorted_keys, date_str) - 1
            if idx >= 0:
                return rate_dict[sorted_keys[idx]]
            return 1.0

        def _exchange_rate_fn(record_date, currency):
            if currency == "人民币":
                return 1.0
            elif currency == "港币":
                usd_rate = get_rate(record_date, usd_rates, _usd_keys)
                hkd_rate = get_rate(record_date, hkd_rates, _hkd_keys)
                return usd_rate / hkd_rate if hkd_rate != 0 else 1.0
            elif currency == "美元":
                return get_rate(record_date, usd_rates, _usd_keys)
            else:
                return 1.0

        # --- 合并所有记录并附加资产市场 ---
        all_records = []
        for r in snapshot_rows:
            r["操作"] = r.get("操作") or 0
            r["金额"] = r.get("金额") or 0
            r["手续费"] = r.get("手续费") or 0
            r["资产市场"] = code_market_map.get(r.get("代码", ""), "其他")
            all_records.append(r)
        for r in tx_rows:
            r["计算金额(人民币)"] = r.get("计算金额(人民币)") or 0
            r["资产市场"] = code_market_map.get(r.get("代码", ""), "其他")
            all_records.append(r)

        # 对非管理员用户应用持有比例
        if not is_admin and user_ratios:
            all_records = apply_ratios_to_records(all_records, user_ratios,
                                                  fields=["计算金额(人民币)", "金额", "手续费"])

        if not all_records:
            return {
                "success": True, "code": 200,
                "message": "所选条件下无数据",
                "data": {
                    "currency": "市场",
                    "start_date": start_date_input,
                    "end_date": end_date_input,
                    "results": {}
                }
            }

        # --- 按资产市场分组计算 XIRR ---
        # 市场 → 交易日映射
        market_start_dates_all = {
            "A股": a_stock_start, "港股": hk_stock_start, "美股": us_stock_start, "其他": overall_start
        }
        market_end_dates_all = {
            "A股": a_stock_end, "港股": hk_stock_end, "美股": us_stock_end, "其他": overall_end
        }

        # 收集所有出现的市场
        all_markets = set(r["资产市场"] for r in all_records)

        results = {}
        for mkt in sorted(all_markets):
            mkt_records = [r for r in all_records if r["资产市场"] == mkt]

            # 该市场的交易日
            mkt_start = market_start_dates_all.get(mkt) or _to_date(overall_start)
            mkt_end = market_end_dates_all.get(mkt) or _to_date(overall_end)

            # build_cash_flows 需要的市场日期（key 为市场名）
            market_start_dates = {mkt: mkt_start}
            market_end_dates = {mkt: mkt_end}

            entries = build_cash_flows(
                records=mkt_records,
                market_start_dates=market_start_dates,
                market_end_dates=market_end_dates,
                user_start_date=start_date_dt,
                user_end_date=end_date_dt,
                amount_field="计算金额(人民币)",
                exchange_rate_fn=_exchange_rate_fn,
                lookup_key=mkt,
            )

            aggregated = aggregate_cash_flows(entries)

            if len(aggregated) < 2:
                total_return = round(sum(v for _, v in aggregated), 2)
                results[mkt] = {
                    "xirr": None, "xirr_pct": None,
                    "total_return": total_return,
                    "cash_flows": [
                        {"date": d.strftime("%Y-%m-%d"), "amount": v}
                        for d, v in aggregated
                    ],
                }
                continue

            results[mkt] = compute_xirr_result(aggregated)

        return {
            "success": True,
            "code": 200,
            "message": "年化收益率计算完成（市场）",
            "data": {
                "currency": "市场",
                "start_date": start_date_input,
                "end_date": end_date_input,
                "results": results,
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"计算年化收益率（市场）失败: {e}")
        raise HTTPException(status_code=500, detail=f"计算年化收益率（市场）失败: {str(e)}")
    finally:
        if conn and conn.is_connected():
            try:
                if cursor:
                    cursor.close()
                conn.close()
            except Exception:
                pass


# ---------------------- 周期收益（按年/月/周聚合，XIRR 方法） ----------------------

def _period_returns_core(params: PeriodReturnsParams, request: Request, is_local: bool, is_market: bool = False) -> dict:
    """周期收益查询核心逻辑。

    is_local=True: 本币模式，按币种分别返回
    is_market=True: 市场模式，按资产市场分组，统一折人民币
    默认（都False）: 人民币模式，合并币种返回
    """
    conn = None
    cursor = None
    try:
        t_total = time.time()
        username = get_current_username(request)
        perms = get_user_permissions(username)

        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # --- 权限 ---
        is_admin = perms.get("type") == "all"
        ratio_where = ""
        ratio_params: list = []
        user_ratios = {}

        if not is_admin:
            today_str = date_type.today().isoformat()
            user_ratios = get_user_ratios(conn, username, today_str)
            ratio_where, ratio_params = build_ratio_where(user_ratios)

        # --- 表名和字段名 ---
        if is_local:
            table_name = "daily_asset_snapshots"
            amount_field = "计算金额(本币)"
        else:
            table_name = "daily_asset_snapshots_rmb"
            amount_field = "计算金额(人民币)"

        # --- 市场模式：预加载资产市场映射 ---
        code_market_map = {}
        if is_market:
            cursor.execute("SELECT 代码, COALESCE(资产市场, '其他') AS 资产市场 FROM asset_codes")
            code_market_map = {row["代码"]: row["资产市场"] for row in cursor.fetchall()}

        period = params.period

        # --- 确定查询的日期范围（往前扩展一个周期以获取期初数据）---
        now_date = date_type.today()
        if params.year:
            # 往前扩展以获取上一周期的期末快照作为期初
            if period == "year":
                query_start = f"{params.year - 1}-01-01"
                query_end = min(now_date, date_type(params.year, 12, 31)).strftime("%Y-%m-%d")
            elif period == "month":
                # 从上一月一号开始
                if params.year:
                    query_start = f"{params.year - 1}-12-01" if params.year else f"{now_date.year - 1}-01-01"
                query_end = min(now_date, date_type(params.year, 12, 31)).strftime("%Y-%m-%d")
            else:  # week
                query_start = f"{params.year - 1}-12-01"
                query_end = min(now_date, date_type(params.year, 12, 31)).strftime("%Y-%m-%d")
            display_start_key = str(params.year)  # 用于过滤展示周期
        else:
            # 查询全部历史数据（边界日期优化后数据量可控，无需截断年份）
            query_start = "2000-01-01"
            query_end = now_date.strftime("%Y-%m-%d")
            display_start_key = "2000"  # 展示所有周期

        # --- 可选筛选 ---
        filter_parts = []
        filter_params_list = []
        if params.account:
            filter_parts.append(" AND s.账户 = %s")
            filter_params_list.append(params.account)
        if params.holder:
            filter_parts.append(" AND s.持有人 = %s")
            filter_params_list.append(params.holder)
        if params.portfolioType:
            filter_parts.append(" AND s.投资类型 = %s")
            filter_params_list.append(params.portfolioType)
        if params.portfolioSubtype:
            filter_parts.append(" AND s.投资子类型 = %s")
            filter_params_list.append(params.portfolioSubtype)
        filter_where = "".join(filter_parts)

        # --- 查询 0：轻量查询所有快照日期 → 确定每个周期的首尾交易日 ---
        def _get_period_key_for_date(d: date_type) -> str:
            if period == "year":
                return str(d.year)
            elif period == "month":
                return f"{d.year}-{d.month:02d}"
            else:  # week
                iso = d.isocalendar()
                return f"{iso[0]}{iso[1]:02d}"

        if is_market:
            # 市场模式：按 (周期, 资产市场) 分组，获取各市场的首尾交易日
            date_sql = f"""
                SELECT DISTINCT s.日期, COALESCE(ac.资产市场, '其他') AS 资产市场
                FROM {table_name} s
                LEFT JOIN asset_codes ac ON ac.代码 = s.代码
                WHERE s.日期 >= %s AND s.日期 <= %s {filter_where} {ratio_where}
                ORDER BY 资产市场, 日期
            """
            cursor.execute(date_sql, [query_start, query_end] + filter_params_list + ratio_params)
            all_date_rows = cursor.fetchall()
            all_dates = [_to_date(row["日期"]) for row in all_date_rows]

            period_boundaries: Dict[tuple, Dict[str, date_type]] = {}
            for row in all_date_rows:
                d = _to_date(row["日期"])
                if d is None:
                    continue
                pk = _get_period_key_for_date(d)
                mkt = row.get("资产市场", "其他")
                key = (pk, mkt)
                if key not in period_boundaries:
                    period_boundaries[key] = {"first": d, "last": d}
                else:
                    period_boundaries[key]["last"] = d
        elif is_local:
            date_sql = f"""
                SELECT DISTINCT 日期, 币种
                FROM {table_name} s
                WHERE s.日期 >= %s AND s.日期 <= %s {filter_where} {ratio_where}
                ORDER BY 币种, 日期
            """
            cursor.execute(date_sql, [query_start, query_end] + filter_params_list + ratio_params)
            all_date_rows = cursor.fetchall()
            all_dates = [_to_date(row["日期"]) for row in all_date_rows]

            # 本币模式：按 (周期, 币种) 分组，不同币种交易日不同
            period_boundaries: Dict[tuple, Dict[str, date_type]] = {}
            for row in all_date_rows:
                d = _to_date(row["日期"])
                if d is None:
                    continue
                pk = _get_period_key_for_date(d)
                ccy = row.get("币种", "人民币")
                key = (pk, ccy)
                if key not in period_boundaries:
                    period_boundaries[key] = {"first": d, "last": d}
                else:
                    period_boundaries[key]["last"] = d
        else:
            # RMB 模式：日快照表币种字段已包含实际币种值，同样按 (周期,币种) 处理
            date_sql = f"""
                SELECT DISTINCT 日期, 币种
                FROM {table_name} s
                WHERE s.日期 >= %s AND s.日期 <= %s {filter_where} {ratio_where}
                ORDER BY 币种, 日期
            """
            cursor.execute(date_sql, [query_start, query_end] + filter_params_list + ratio_params)
            all_date_rows = cursor.fetchall()
            all_dates = [_to_date(row["日期"]) for row in all_date_rows]

            period_boundaries: Dict[tuple, Dict[str, date_type]] = {}
            for row in all_date_rows:
                d = _to_date(row["日期"])
                if d is None:
                    continue
                pk = _get_period_key_for_date(d)
                ccy = row.get("币种", "人民币")
                key = (pk, ccy)
                if key not in period_boundaries:
                    period_boundaries[key] = {"first": d, "last": d}
                else:
                    period_boundaries[key]["last"] = d

        # 收集每个周期的首尾日期
        boundary_dates: set = set()
        if is_market:
            # 市场模式：按 (周期, 资产市场) 各自确定首尾日期
            first_display_pk: Dict[str, Optional[str]] = {}
            for (pk, mkt), bounds in period_boundaries.items():
                if pk < display_start_key:
                    boundary_dates.add(bounds["last"])
                else:
                    if mkt not in first_display_pk:
                        first_display_pk[mkt] = pk
                    boundary_dates.add(bounds["last"])
                    boundary_dates.add(bounds["first"])
        elif is_local:
            # 本币模式：按 (周期, 币种) 各自确定首尾日期（不同币种交易日不同）
            first_display_pk: Dict[str, Optional[str]] = {"人民币": None, "美元": None, "港币": None}
            for (pk, ccy), bounds in period_boundaries.items():
                if pk < display_start_key:
                    boundary_dates.add(bounds["last"])
                else:
                    if first_display_pk[ccy] is None:
                        first_display_pk[ccy] = pk
                    boundary_dates.add(bounds["last"])
                    boundary_dates.add(bounds["first"])
            # first 已在上面循环中添加
        else:
            # RMB 模式：同样按 (周期, 币种) 处理，只取各币种的首末日快照
            first_display_pk: Dict[str, Optional[str]] = {}
            for (pk, ccy), bounds in period_boundaries.items():
                if pk < display_start_key:
                    boundary_dates.add(bounds["last"])
                else:
                    if ccy not in first_display_pk:
                        first_display_pk[ccy] = pk
                    boundary_dates.add(bounds["last"])
                    boundary_dates.add(bounds["first"])

        # 将 boundary_dates 转为字符串列表用于 SQL IN 子句
        boundary_date_strs = sorted(d.strftime("%Y-%m-%d") for d in boundary_dates)
        if not boundary_date_strs:
            # 无快照数据时直接返回空
            cursor.close(); conn.close(); conn = None
            if is_local:
                empty_results = {ccy: {"periods": [], "summary": {"best_period": None, "worst_period": None, "cagr": None, "cumulative_return": 0}} for ccy in ["人民币", "美元", "港币"]}
                return {"success": True, "code": 200, "message": "周期收益数据获取成功（本币）", "data": {"currency": "本币", "period": period, "results": empty_results}}
            elif is_market:
                return {"success": True, "code": 200, "message": "周期收益数据获取成功（市场）", "data": {"currency": "市场", "period": period, "results": {}}}
            else:
                return {"success": True, "code": 200, "message": "周期收益数据获取成功", "data": {"currency": "人民币", "period": period, "periods": [], "summary": {"best_period": None, "worst_period": None, "cagr": None, "cumulative_return": 0}}}

        # --- 查询 1：仅查询首尾关键日期的快照（大幅减少数据传输量）---
        placeholders = ", ".join(["%s"] * len(boundary_date_strs))
        if is_local:
            snap_sql = f"""
                SELECT 日期, 币种, `{amount_field}` AS amount, 代码, 名称, 账户, 持有人, 清仓次数
                FROM {table_name} s
                WHERE s.日期 IN ({placeholders}) {filter_where} {ratio_where}
                ORDER BY 币种, 日期
            """
        else:
            snap_sql = f"""
                SELECT 日期, 币种, `{amount_field}` AS amount, 代码, 名称, 账户, 持有人, 清仓次数
                FROM {table_name} s
                WHERE s.日期 IN ({placeholders}) {filter_where} {ratio_where}
                ORDER BY 币种, 日期
            """
        cursor.execute(snap_sql, boundary_date_strs + filter_params_list + ratio_params)
        all_snapshots = cursor.fetchall()

        # --- 查询 1b：轻量查询持仓键（用于交易过滤，需覆盖全日期范围以包含期内买卖的仓位）---
        if is_local:
            keys_sql = f"""
                SELECT DISTINCT 账户, 持有人, 代码, 清仓次数
                FROM {table_name} s
                WHERE s.日期 >= %s AND s.日期 <= %s {filter_where} {ratio_where}
            """
        else:
            keys_sql = f"""
                SELECT DISTINCT 账户, 持有人, 代码, 清仓次数
                FROM {table_name} s
                WHERE s.日期 >= %s AND s.日期 <= %s {filter_where} {ratio_where}
            """
        cursor.execute(keys_sql, [query_start, query_end] + filter_params_list + ratio_params)
        allowed_keys = set()
        for row in cursor.fetchall():
            key = (str(row.get("账户", "")), str(row.get("持有人", "")),
                   str(row.get("代码", "")), str(row.get("清仓次数", "0")))
            allowed_keys.add(key)

        # --- 查询 2：所有交易记录（应用 ratio_where 权限过滤）---
        tx_filter_parts = []
        tx_filter_params = []
        if params.account:
            tx_filter_parts.append(" AND 账户 = %s")
            tx_filter_params.append(params.account)
        if params.holder:
            tx_filter_parts.append(" AND 持有人 = %s")
            tx_filter_params.append(params.holder)
        tx_filter_where = "".join(tx_filter_parts)

        tx_sql = f"""
            SELECT 日期, 币种, 操作, 金额, 手续费, 代码, 名称, 账户, 持有人, 清仓次数
            FROM asset_transactions
            WHERE 日期 >= %s AND 日期 <= %s {tx_filter_where} {ratio_where}
        """
        cursor.execute(tx_sql, [query_start, query_end] + tx_filter_params + ratio_params)
        all_tx_raw = cursor.fetchall()

        # --- 基于轻量查询的持仓键筛选交易 ---
        all_transactions = []
        for tx in all_tx_raw:
            tx_key = (str(tx.get("账户", "")), str(tx.get("持有人", "")),
                      str(tx.get("代码", "")), str(tx.get("清仓次数", "0")))
            if tx_key in allowed_keys:
                all_transactions.append(tx)

        # --- 查询 3：汇率（RMB 模式下交易金额需从原始币种转换为人民币）---
        usd_rates: Dict[str, float] = {}
        hkd_rates: Dict[str, float] = {}
        if not is_local or is_market:
            nav_sql = """
                SELECT 代码, 日期, 净值
                FROM daily_nav
                WHERE (代码 = 'USDCNH.FXCM' OR 代码 = 'USDHKD.FXCM')
                  AND 日期 >= %s AND 日期 <= %s
                ORDER BY 日期 ASC
            """
            cursor.execute(nav_sql, [query_start, query_end])
            for r in cursor.fetchall():
                date_key = r["日期"].strftime("%Y-%m-%d") if isinstance(r["日期"], datetime) else str(r["日期"])
                if r["代码"] == "USDCNH.FXCM":
                    usd_rates[date_key] = float(r["净值"])
                elif r["代码"] == "USDHKD.FXCM":
                    hkd_rates[date_key] = float(r["净值"])

        _usd_keys = sorted(usd_rates.keys())
        _hkd_keys = sorted(hkd_rates.keys())

        def _get_rate(date_obj, rate_dict, sorted_keys):
            if not rate_dict or not sorted_keys:
                return 1.0
            if isinstance(date_obj, datetime):
                date_str = date_obj.strftime("%Y-%m-%d")
            elif isinstance(date_obj, date_type):
                date_str = date_obj.strftime("%Y-%m-%d")
            else:
                date_str = str(date_obj)
            if date_str in rate_dict:
                return rate_dict[date_str]
            idx = bisect.bisect_right(sorted_keys, date_str) - 1
            if idx >= 0:
                return rate_dict[sorted_keys[idx]]
            return 1.0

        # --- 关闭连接 ---
        cursor.close()
        conn.close()
        conn = None

        # --- 对非管理员用户应用持有比例（快照市值、交易金额、手续费均需缩放）---
        if not is_admin and user_ratios:
            all_snapshots = apply_ratios_to_records(all_snapshots, user_ratios,
                                                    fields=["amount"])
            all_transactions = apply_ratios_to_records(all_transactions, user_ratios,
                                                       fields=["金额", "手续费"])

        t_after_query = time.time()
        logger.info(f"[周期收益] 数据库查询完成, 耗时 {t_after_query - t_total:.2f}s, "
                    f"快照 {len(all_snapshots)} 行, 交易 {len(all_transactions)} 行")

        # ================ Python 侧按周期分组计算 XIRR ================

        def _get_period_key(d: date_type) -> str:
            if period == "year":
                return str(d.year)
            elif period == "month":
                return f"{d.year}-{d.month:02d}"
            else:  # week
                iso = d.isocalendar()
                return f"{iso[0]}{iso[1]:02d}"

        def _get_period_label(period_key: str) -> str:
            if period == "year":
                return f"{period_key}年"
            elif period == "month":
                parts = period_key.split("-")
                return f"{parts[0]}年{int(parts[1])}月"
            else:  # week
                y = period_key[:4]
                w = int(period_key[4:])
                return f"{y}年第{w}周"

        # 人民币模式：快照金额已在 RMB 表中以人民币计价，无需转换
        # 但交易金额在 asset_transactions 中为原始币种，需通过汇率转为人民币
        def _get_exchange_rate(record_date, currency):
            if is_local:
                return 1.0
            if currency == "人民币":
                return 1.0
            elif currency == "港币":
                usd_r = _get_rate(record_date, usd_rates, _usd_keys)
                hkd_r = _get_rate(record_date, hkd_rates, _hkd_keys)
                return usd_r / hkd_r if hkd_r != 0 else 1.0
            elif currency == "美元":
                return _get_rate(record_date, usd_rates, _usd_keys)
            else:
                return 1.0

        def _get_natural_period_dates(period_key: str) -> Tuple[Optional[date_type], Optional[date_type]]:
            """根据周期键返回自然年月日起止日期。"""
            import calendar as _cal
            if period == "year":
                y = int(period_key)
                return date_type(y, 1, 1), date_type(y, 12, 31)
            elif period == "month":
                parts = period_key.split("-")
                y, m = int(parts[0]), int(parts[1])
                last_day = _cal.monthrange(y, m)[1]
                return date_type(y, m, 1), date_type(y, m, last_day)
            else:  # week — 保留交易日，自然周较复杂
                return None, None

        # 给快照和交易分配 period_key（市场模式按资产市场分组，其他按币种分组）
        snap_by_period: Dict[tuple, List[dict]] = {}
        for s in all_snapshots:
            d = _to_date(s["日期"])
            if d is None:
                continue
            pk = _get_period_key(d)
            if is_market:
                grp = code_market_map.get(s.get("代码", ""), "其他")
            else:
                grp = s.get("币种", "人民币")
            key = (pk, grp)
            if key not in snap_by_period:
                snap_by_period[key] = []
            snap_by_period[key].append(s)

        tx_by_period: Dict[tuple, List[dict]] = {}
        for t in all_transactions:
            d = _to_date(t["日期"])
            if d is None:
                continue
            pk = _get_period_key(d)
            if is_market:
                grp = code_market_map.get(t.get("代码", ""), "其他")
            else:
                grp = t.get("币种", "人民币")
            key = (pk, grp)
            if key not in tx_by_period:
                tx_by_period[key] = []
            tx_by_period[key].append(t)

        # 按 (分组维度, period_key) 排序
        all_period_keys = sorted(
            set(list(snap_by_period.keys())),
            key=lambda x: (x[1], x[0]),  # sort by group then period_key
        )

        # 按分组维度归类，便于查找上一周期
        periods_by_group: Dict[str, List[str]] = {}
        for pk, grp in all_period_keys:
            if grp not in periods_by_group:
                periods_by_group[grp] = []
            periods_by_group[grp].append(pk)

        all_periods: Dict[str, List[dict]] = {}

        for grp, period_keys in periods_by_group.items():
            for i, pk in enumerate(period_keys):
                snaps = snap_by_period.get((pk, grp), [])
                if not snaps:
                    continue

                # snaps 已由 SQL ORDER BY 日期 保证有序，分组后保持原序
                snaps_sorted = snaps

                # 周期边界从轻量日期查询中获取（快照仅含首尾日期，不能直接从 snaps 取）
                bounds_key = (pk, grp)
                bounds = period_boundaries.get(bounds_key)
                if not bounds:
                    continue
                period_start = bounds["first"]
                period_end = bounds["last"]

                # 自然日期用于现金流日期和响应展示（用户指定）
                natural_start, natural_end = _get_natural_period_dates(pk)
                cf_start = natural_start if natural_start else period_start
                cf_end = natural_end if natural_end else period_end

                # 交易按 (周期, 币种) 获取（RMB 表中币种已有实际值）
                txs = tx_by_period.get((pk, grp), [])
                period_txs = [t for t in txs
                             if period_start <= (_to_date(t["日期"]) or period_start) <= period_end]

                # --- 使用共享 XIRR 模块构建现金流（与年化收益端点一致）---
                # 辅助：按持仓取每个 position 的市值
                def _values_at_extreme(snap_list: list, use_latest: bool) -> Dict[tuple, float]:
                    """对每个 (代码,账户,持有人,清仓次数) 取其最晚或最早日期的 amount。"""
                    pos_map: Dict[tuple, tuple] = {}  # key -> (date, amount)
                    for s in snap_list:
                        d = _to_date(s["日期"])
                        if d is None:
                            continue
                        pos_key = (str(s.get("代码", "")), str(s.get("账户", "")),
                                   str(s.get("持有人", "")), str(s.get("清仓次数", "0")))
                        amt = safe_float(s.get("amount"))
                        if pos_key not in pos_map:
                            pos_map[pos_key] = (d, amt)
                        elif use_latest and d > pos_map[pos_key][0]:
                            pos_map[pos_key] = (d, amt)
                        elif not use_latest and d < pos_map[pos_key][0]:
                            pos_map[pos_key] = (d, amt)
                    return {k: v[1] for k, v in pos_map.items()}

                # 1. 期初持仓：取上一周期各持仓最晚市值
                #    由于所有展示周期都有全部交易日快照，_values_at_extreme(use_latest=True)
                #    能正确处理不同币种最后交易日不同的情况（如春节前后A股/美股差异）。
                #    对已卖出持仓：取到最后快照值（陈旧估值），匹配 _values_at_extreme(use_latest=True)
                #    在下周期的"平滑"期初中保留，与期末保持链一致性。
                if i > 0:
                    # 期初 = 上一周期末日持仓，按币种各自取最后交易日快照
                    prev_key = (period_keys[i - 1], grp)
                    prev_bounds = period_boundaries.get(prev_key)
                    if prev_bounds:
                        prev_end = prev_bounds["last"]
                        prev_snap_list = snap_by_period.get(prev_key, [])
                        prev_last_snaps = [s for s in prev_snap_list if _to_date(s["日期"]) == prev_end]
                        opening_vals = _values_at_extreme(prev_last_snaps, use_latest=True)
                    else:
                        opening_vals = {}
                else:
                    # 首个周期：仅取本币种 period_start 当天已存在的仓位
                    first_date_snaps = [s for s in snaps_sorted
                                        if _to_date(s["日期"]) == period_start]
                    opening_vals = _values_at_extreme(first_date_snaps, use_latest=True)
                    # 扣除当日买入金额（避免快照+交易重复计算）
                    for t in period_txs:
                        tx_date = _to_date(t.get("日期")) or period_start
                        if tx_date == period_start and t.get("操作") == "买入":
                            buy_key = (str(t.get("代码", "")), str(t.get("账户", "")),
                                       str(t.get("持有人", "")), str(t.get("清仓次数", "0")))
                            if buy_key in opening_vals:
                                buy_amount = safe_float(t.get("金额", 0))
                                opening_vals[buy_key] = max(0, opening_vals[buy_key] - buy_amount)
                                if opening_vals[buy_key] <= 0.01:
                                    del opening_vals[buy_key]
                opening_total = round(sum(opening_vals.values()), 2)

                # 2. 期末持仓：只取本币种 period_end 当日快照，排除期内已卖出持仓
                closing_snaps = [s for s in snaps_sorted if _to_date(s["日期"]) == period_end]
                closing_vals = _values_at_extreme(closing_snaps, use_latest=True)
                closing_total = round(sum(closing_vals.values()), 2)

                # 3. 组装 records → build_cash_flows 管道（预聚合为期初/期末各一条，避免 O(持仓数) 膨胀）
                # 关键：期初 record 的 amount 设为负值，配合远古 market_start，
                # 让 build_cash_flows 将所有 record 都走 record_date > market_start 分支。
                # 避免 transaction 日期等于 period_start 时误入 record_date == market_start
                # 分支（该分支对买入交易只扣手续费，丢失本金）。
                _SENTINEL = date_type(1900, 1, 1)
                all_period_records = []
                if opening_total > 0:
                    all_period_records.append({
                        "日期": cf_start, "币种": grp, "操作": 0,
                        amount_field: -opening_total, "金额": 0, "手续费": 0,
                    })
                # 交易记录需设置 amount_field = 0（交易无快照市值，避免重复计算）
                for t in period_txs:
                    t[amount_field] = 0
                all_period_records.extend(period_txs)
                if closing_total > 0:
                    all_period_records.append({
                        "日期": cf_end, "币种": grp, "操作": 0,
                        amount_field: closing_total, "金额": 0, "手续费": 0,
                    })

                # 市场模式：期初/期末记录用市场名作币种，需在 market_dates 中包含市场名
                # 同时 pass lookup_key=grp 让 build_cash_flows 统一用市场名查表
                # （年化收益端点 _get_annualized_return_market 同理使用 lookup_key）
                if is_market:
                    market_dates = {grp: _SENTINEL}
                    end_dates = {grp: cf_end}
                    entries = build_cash_flows(
                        records=all_period_records,
                        market_start_dates=market_dates,
                        market_end_dates=end_dates,
                        user_start_date=cf_start,
                        user_end_date=cf_end,
                        amount_field=amount_field,
                        exchange_rate_fn=_get_exchange_rate,
                        lookup_key=grp,
                    )
                else:
                    market_dates = {"人民币": _SENTINEL, "港币": _SENTINEL, "美元": _SENTINEL}
                    end_dates = {"人民币": cf_end, "港币": cf_end, "美元": cf_end}

                    entries = build_cash_flows(
                        records=all_period_records,
                        market_start_dates=market_dates,
                        market_end_dates=end_dates,
                        user_start_date=cf_start,
                        user_end_date=cf_end,
                        amount_field=amount_field,
                        exchange_rate_fn=_get_exchange_rate,
                    )

                aggregated = aggregate_cash_flows(entries)
                result = compute_xirr_result(aggregated)

                xirr_val = result["xirr"]
                ann_pct = compute_annualized_pct(xirr_val)
                total_return = result["total_return"]

                # DEBUG: 打印各周期现金流以便排查
                logger.info(f"[周期收益] {pk}/{grp} opening={opening_total} closing={closing_total} "
                            f"tx_count={len(period_txs)} total_return={total_return} ann={ann_pct} "
                            f"cf_dates={[(str(d), v) for d, v in aggregated[:5]]}")

                # 交易日数：使用 set(all_dates) 去重（RMB 模式 all_dates 含多币种重复日期）
                trade_days_count = sum(
                    1 for d in set(all_dates)
                    if d is not None and period_start <= d <= period_end
                )

                # 周期收益率（非年化）：优先将 XIRR 年化值反算为实际周期收益率
                # 年度周期两者一致；月度/周度周期差异显著，前端展示应优先使用周期收益率
                period_return_pct = None
                if xirr_val is not None and -0.99 < xirr_val < 100:
                    period_days = (cf_end - cf_start).days + 1
                    period_return_pct = round(((1 + xirr_val) ** (period_days / 365) - 1) * 100, 2)
                # XIRR 极端值或无法收敛时（如短周期清仓/建仓导致年化值溢出），
                # 回退到 total_return / opening_total 简单比率估算
                if period_return_pct is None and opening_total > 0:
                    period_return_pct = round((total_return / opening_total) * 100, 2)

                period_label = _get_period_label(pk)

                period_dict = {
                    "period_key": pk,
                    "period_label": period_label,
                    "start_date": cf_start.strftime("%Y-%m-%d"),
                    "end_date": cf_end.strftime("%Y-%m-%d"),
                    "total_return": total_return,
                    "annualized_return_pct": ann_pct,
                    "period_return_pct": period_return_pct,
                    "trade_days": trade_days_count,
                    "is_partial": period_end >= now_date,
                }

                if grp not in all_periods:
                    all_periods[grp] = []
                all_periods[grp].append(period_dict)

        # 按 period_key 降序排列（最新在前）
        for grp in all_periods:
            all_periods[grp].sort(key=lambda p: p["period_key"], reverse=True)

        # 移除仅用于期初查询的额外周期（如查2025年时带回的2024年数据）
        for grp in all_periods:
            all_periods[grp] = [p for p in all_periods[grp]
                               if p["period_key"] >= display_start_key]

        # --- RMB 模式：将各币种独立结果合并为统一的周期列表 ---
        if not is_local and not is_market:
            merged: Dict[str, dict] = {}
            # 第一遍：合并 total_return 并收集各币种收益率
            for grp_key in all_periods:
                for p in all_periods[grp_key]:
                    pk = p["period_key"]
                    if pk not in merged:
                        merged[pk] = {
                            "period_key": pk,
                            "period_label": p["period_label"],
                            "start_date": p["start_date"],
                            "end_date": p["end_date"],
                            "total_return": 0,
                            "trade_days": 0,
                            "is_partial": p["is_partial"],
                            "_ccy_contribs": [],  # (period_return_pct, annualized_return_pct, ccy)
                        }
                    merged[pk]["total_return"] += p["total_return"]
                    merged[pk]["trade_days"] = max(merged[pk]["trade_days"], p["trade_days"])
                    if p.get("period_return_pct") is not None:
                        merged[pk]["_ccy_contribs"].append(
                            (p["period_return_pct"], p.get("annualized_return_pct"), grp_key)
                        )
            # 第二遍：优先使用人民币币种的收益率（主要币种，数据最完整），
            # 缺失时才回退到各币种简单平均
            for pk, mp in merged.items():
                contribs = mp.pop("_ccy_contribs")
                if contribs:
                    # 优先取人民币数据，避免美元/港币极端异常值的污染
                    rmb_contribs = [(r, a) for r, a, c in contribs if c == "人民币"]
                    if rmb_contribs:
                        mp["period_return_pct"] = round(
                            sum(r for r, _ in rmb_contribs) / len(rmb_contribs), 2
                        )
                        rmb_ann_vals = [a for _, a in rmb_contribs if a is not None]
                        if rmb_ann_vals:
                            mp["annualized_return_pct"] = round(sum(rmb_ann_vals) / len(rmb_ann_vals), 2)
                        else:
                            mp["annualized_return_pct"] = None
                    else:
                        mp["period_return_pct"] = round(
                            sum(r for r, _, _ in contribs) / len(contribs), 2
                        )
                        ann_vals = [a for _, a, _ in contribs if a is not None]
                        if ann_vals:
                            mp["annualized_return_pct"] = round(sum(ann_vals) / len(ann_vals), 2)
                        else:
                            mp["annualized_return_pct"] = None
                else:
                    mp["period_return_pct"] = None
                    mp["annualized_return_pct"] = None
            all_periods = {"人民币": sorted(merged.values(), key=lambda p: p["period_key"], reverse=True)}

        def _build_summary(periods_list: list) -> dict:
            valid = [p for p in periods_list if p["period_return_pct"] is not None]
            if not valid:
                return {
                    "best_period": None,
                    "worst_period": None,
                    "cagr": None,
                    "cumulative_return": round(sum(p["total_return"] for p in periods_list), 2),
                }
            best = max(valid, key=lambda x: x["period_return_pct"] or -999)
            worst = min(valid, key=lambda x: x["period_return_pct"] or 999)

            # 年化复合收益率 (CAGR): 使用 period_return_pct（周期收益率）
            # period_return_pct 已是各周期的实际收益率，无需反年化，直接复利滚动
            # 这样避免了短周期 XIRR 年化值极端溢出（如单周清仓/建仓导致的 5.7×10²⁷%）
            total_growth = 1.0
            for p in valid:
                pr = (p["period_return_pct"] or 0) / 100.0
                # 裁剪极端值（单周期超过 ±200% 视为数据异常，按封顶值计算）
                if pr > 2.0:
                    pr = 2.0
                elif pr < -0.99:
                    pr = -0.99
                growth_factor = 1.0 + pr
                total_growth *= growth_factor

            # 按首尾周期的起止日期计算总年数
            sorted_periods = sorted(valid, key=lambda x: x["start_date"])
            first_start = datetime.strptime(sorted_periods[0]["start_date"], "%Y-%m-%d")
            last_end = datetime.strptime(sorted_periods[-1]["end_date"], "%Y-%m-%d")
            total_days = (last_end - first_start).days + 1
            n_years = total_days / 365.0

            if n_years > 0 and total_growth > 0:
                cagr = round((total_growth ** (1.0 / n_years) - 1.0) * 100, 2)
            else:
                cagr = None

            logger.info(
                f"[周期收益] CAGR summary: valid_periods={len(valid)}, "
                f"total_growth={total_growth:.6f}, total_days={total_days}, "
                f"n_years={n_years:.4f}, cagr={cagr}, "
                f"ann_returns={[p['annualized_return_pct'] for p in valid]}, "
                f"first_start={sorted_periods[0]['start_date']}, "
                f"last_end={sorted_periods[-1]['end_date']}"
            )

            return {
                "best_period": {"period_label": best["period_label"],
                                "period_return_pct": best["period_return_pct"],
                                "annualized_return_pct": best["annualized_return_pct"]},
                "worst_period": {"period_label": worst["period_label"],
                                 "period_return_pct": worst["period_return_pct"],
                                 "annualized_return_pct": worst["annualized_return_pct"]},
                "cagr": cagr,
                "cumulative_return": round(sum(p["total_return"] for p in periods_list), 2),
            }

        # --- 组装返回 ---
        if is_local:
            results = {}
            for ccy in ["人民币", "美元", "港币"]:
                periods = all_periods.get(ccy, [])
                results[ccy] = {
                    "periods": periods,
                    "summary": _build_summary(periods),
                }
            t_total_elapsed = time.time() - t_total
            logger.info(f"[周期收益] 处理完成(本币), 总耗时 {t_total_elapsed:.2f}s")
            return {
                "success": True, "code": 200,
                "message": "周期收益数据获取成功（本币）",
                "data": {
                    "currency": "本币",
                    "period": period,
                    "results": results,
                }
            }
        elif is_market:
            # 市场模式：按资产市场返回分组结果
            results = {}
            for mkt in sorted(all_periods.keys()):
                periods = all_periods.get(mkt, [])
                results[mkt] = {
                    "periods": periods,
                    "summary": _build_summary(periods),
                }
            t_total_elapsed = time.time() - t_total
            logger.info(f"[周期收益] 处理完成(市场), 总耗时 {t_total_elapsed:.2f}s")
            return {
                "success": True, "code": 200,
                "message": "周期收益数据获取成功（市场）",
                "data": {
                    "currency": "市场",
                    "period": period,
                    "results": results,
                }
            }
        else:
            periods = all_periods.get("人民币", [])
            t_total_elapsed = time.time() - t_total
            logger.info(f"[周期收益] 处理完成, 总耗时 {t_total_elapsed:.2f}s, "
                        f"Python处理 {t_total_elapsed - (t_after_query - t_total):.2f}s, "
                        f"周期数 {len(periods)}")
            return {
                "success": True, "code": 200,
                "message": "周期收益数据获取成功",
                "data": {
                    "currency": "人民币",
                    "period": period,
                    "periods": periods,
                    "summary": _build_summary(periods),
                }
            }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取周期收益失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取周期收益失败: {str(e)}")
    finally:
        if conn and conn.is_connected():
            try:
                if cursor:
                    cursor.close()
                conn.close()
            except Exception:
                pass


@router.post("/api/reports/period-returns", summary="周期收益分析",
             description="按年/月/周聚合总收益和年化收益率，支持人民币与本币模式")
def get_period_returns(params: PeriodReturnsParams, request: Request) -> Dict[str, Any]:
    return _period_returns_core(
        params, request,
        is_local=(params.currency == "本币"),
        is_market=(params.currency == "市场"),
    )
