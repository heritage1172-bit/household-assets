"""共享 XIRR 计算工具 — 年化收益和周期收益共用。

从 asset_transactions 和 daily_asset_snapshots 的合并记录中构建现金流，
调用 pyxirr 计算内部收益率（IRR），返回统一格式的结果。

核心函数：
  - build_cash_flows()       记录 → 现金流条目列表
  - aggregate_cash_flows()   按日期汇总、过滤零值
  - compute_xirr_result()    调用 pyxirr、格式化结果
"""

from dataclasses import dataclass, field
from datetime import datetime, date as date_type
from typing import Dict, List, Tuple, Optional, Callable, Any

from pyxirr import xirr as xirr_func
from routes.holdings_common import safe_float

import logging

logger = logging.getLogger(__name__)


# ---------------------- 数据结构 ----------------------

@dataclass
class CashFlowEntry:
    """单条现金流条目。"""
    date: date_type
    amount: float
    currency: str = "人民币"
    operation: str = ""
    code: str = ""
    name: str = ""


# ---------------------- 日期辅助 ----------------------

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


# ---------------------- 现金流构建 ----------------------

def build_cash_flows(
    records: List[dict],
    market_start_dates: Dict[str, Optional[date_type]],
    market_end_dates: Dict[str, Optional[date_type]],
    user_start_date: date_type,
    user_end_date: date_type,
    amount_field: str = "计算金额(人民币)",
    exchange_rate_fn: Optional[Callable[[date_type, str], float]] = None,
    lookup_key: Optional[str] = None,
) -> List[CashFlowEntry]:
    """从合并的快照+交易记录构建现金流列表。

    Args:
        records: 合并后的快照行和交易行，每行至少包含
                 日期, 币种, 操作, amount_field, 金额, 手续费, 代码, 名称
        market_start_dates: {键: 该市场/币种在起始日期前的最近交易日}
        market_end_dates: {键: 该市场/币种在结束日期前的最近交易日}
        user_start_date: 用户指定的起始日期
        user_end_date: 用户指定的结束日期
        amount_field: 金额字段名（"计算金额(人民币)" 或 "计算金额(本币)"）
        exchange_rate_fn: (日期, 币种) → 汇率，本币模式传 lambda d,c:1.0
        lookup_key: 若指定，所有记录统一使用此键查找 market_start_dates
                    （市场模式使用）；否则按记录币种查找

    Returns:
        CashFlowEntry 列表
    """
    if exchange_rate_fn is None:
        exchange_rate_fn = lambda d, c: 1.0

    # 结束交易日集合（用于快照日期调整）
    end_dates = {v for v in market_end_dates.values() if v is not None}

    entries: List[CashFlowEntry] = []

    for r in records:
        record_date = _to_date(r.get("日期"))
        if record_date is None:
            continue

        currency = r.get("币种", "人民币")
        operation = r.get("操作", 0)

        # 确定对应市场的起始日期（市场模式用统一 lookup_key，币种模式按记录币种查找）
        effective_key = lookup_key if lookup_key else currency
        market_start = market_start_dates.get(effective_key)
        if market_start is None:
            continue

        # 获取汇率和金额
        exchange_rate = exchange_rate_fn(record_date, currency)
        amount_principal = safe_float(r.get(amount_field))
        amount_orig = safe_float(r.get("金额"))
        fee = safe_float(r.get("手续费"))

        # --- 计算现金流（符号约定：负=投入，正=收回）---
        cf = 0.0
        if record_date == market_start:
            # 日期等于起始交易日 → 初始持仓
            if operation == "现金分红":
                cf = -amount_principal + (amount_orig * exchange_rate - fee * exchange_rate)
            elif operation == "买入":
                cf = -amount_principal - fee * exchange_rate
            else:
                cf = -amount_principal
        elif record_date > market_start:
            # 日期大于起始交易日 → 后续交易
            if operation == "卖出":
                cf = amount_principal + (amount_orig * exchange_rate - fee * exchange_rate)
            elif operation == "现金分红":
                cf = amount_principal + (amount_orig * exchange_rate - fee * exchange_rate)
            elif operation == "买入":
                cf = amount_principal - (amount_orig * exchange_rate + fee * exchange_rate)
            else:
                cf = amount_principal
        else:
            cf = 0.0

        # --- 确定现金流日期 ---
        if record_date < user_start_date:
            cf_date = user_start_date
        else:
            cf_date = record_date

        # 快照记录且日期等于某市场结束交易日 → 现金流日期改为用户指定结束日期
        is_snapshot = (operation == 0 or operation == "0")
        if is_snapshot:
            for end_dt in end_dates:
                if end_dt and record_date == end_dt:
                    cf_date = user_end_date
                    break

        entries.append(CashFlowEntry(
            date=cf_date,
            amount=round(cf, 2),
            currency=currency,
            operation=str(operation),
            code=str(r.get("代码", "")),
            name=str(r.get("名称", "")),
        ))

    return entries


# ---------------------- 现金流汇总 ----------------------

def aggregate_cash_flows(
    entries: List[CashFlowEntry],
    min_abs_amount: float = 0.01,
) -> List[Tuple[date_type, float]]:
    """按日期汇总现金流，过滤掉接近零的金额。

    Args:
        entries: build_cash_flows 返回的现金流列表
        min_abs_amount: 绝对值小于此值的现金流将被过滤

    Returns:
        按日期升序排列的 [(日期, 汇总金额), ...] 列表
    """
    date_cf_map: Dict[date_type, float] = {}
    for entry in entries:
        d = entry.date
        if isinstance(d, str):
            d = datetime.strptime(d, "%Y-%m-%d").date()
        date_cf_map[d] = date_cf_map.get(d, 0.0) + entry.amount

    aggregated = [
        (d, round(amt, 2))
        for d, amt in sorted(date_cf_map.items())
        if abs(amt) > min_abs_amount
    ]
    return aggregated


# ---------------------- XIRR 计算 ----------------------

def compute_xirr_result(
    aggregated: List[Tuple[date_type, float]],
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    """调用 pyxirr 计算 XIRR，返回统一格式的结果。

    Args:
        aggregated: aggregate_cash_flows 返回的汇总现金流
        start_date: 可选，结果中附加的起始日期字符串
        end_date: 可选，结果中附加的结束日期字符串

    Returns:
        {
            "xirr": float | None,        # 原始 XIRR 值（小数）
            "xirr_pct": str | None,       # 格式化为百分比字符串 "8.53%"
            "total_return": float,        # 现金流总额
            "cash_flows": [{"date": str, "amount": float}],
        }
        若现金流不足 2 条，xirr/xirr_pct 为 None
    """
    total_return = round(sum(v for _, v in aggregated), 2)

    if len(aggregated) < 2:
        result: Dict[str, Any] = {
            "xirr": None,
            "xirr_pct": None,
            "total_return": total_return,
            "cash_flows": [
                {"date": d.strftime("%Y-%m-%d"), "amount": v}
                for d, v in aggregated
            ],
        }
        return result

    cf_dates = [d for d, _ in aggregated]
    cf_amounts = [v for _, v in aggregated]

    try:
        xirr_val = xirr_func(cf_dates, cf_amounts)
    except Exception:
        logger.warning("pyxirr 无法收敛，返回 None", exc_info=True)
        xirr_val = None

    result = {
        "xirr": round(xirr_val, 6) if xirr_val is not None else None,
        "xirr_pct": f"{xirr_val * 100:.2f}%" if xirr_val is not None else None,
        "total_return": total_return,
        "cash_flows": [
            {"date": d.strftime("%Y-%m-%d"), "amount": v}
            for d, v in aggregated
        ],
    }

    # 可选附加日期信息
    if start_date:
        result["start_date"] = start_date
    if end_date:
        result["end_date"] = end_date

    return result


def compute_annualized_pct(xirr_val: Optional[float]) -> Optional[float]:
    """将 XIRR 小数转换为年化百分比数值（用于周期收益）。

    Args:
        xirr_val: XIRR 原始值（小数），如 0.0853

    Returns:
        百分比数值，如 8.53；若 xirr_val 为 None 则返回 None
    """
    if xirr_val is None:
        return None
    return round(xirr_val * 100, 2)
