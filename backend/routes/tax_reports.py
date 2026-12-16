"""海外交易纳税统计端点。"""

import logging
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Dict, Iterable, Optional

from fastapi import APIRouter, HTTPException, Request

from auth.jwt import get_current_username, get_user_permissions
from db.connection import get_db_connection
from models.schemas import TaxStatisticsParams
from routes.holdings_common import build_ratio_where, get_user_ratios


logger = logging.getLogger(__name__)
router = APIRouter()

TAX_RATE = Decimal("0.20")
MONEY_QUANT = Decimal("0.01")
COST_QUANT = Decimal("0.000001")
POSITION_EPSILON = Decimal("0.00000001")
VALID_OPERATIONS = frozenset({"买入", "卖出", "红利再投", "现金分红"})
OPERATION_PRIORITY = {
    "买入": 0,
    "红利再投": 1,
    "现金分红": 2,
    "卖出": 3,
}


def _decimal(value: Any) -> Decimal:
    """将数据库数值安全转换为 Decimal。"""
    if value is None or value == "":
        return Decimal("0")
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return Decimal("0")


def _date(value: Any) -> date:
    """将数据库日期值统一为 date。"""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()


def _money(value: Decimal) -> float:
    return float(value.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP))


def _cost(value: Decimal) -> float:
    return float(value.quantize(COST_QUANT, rounding=ROUND_HALF_UP))


def _filter_and_scale_rows(rows: Iterable[dict], user_ratios: Dict[str, float]) -> list:
    """按用户持有比例过滤交易，并缩放金额与数量。

    仅保留用户有绑定的 (账户, 持有人) 组合；金额和数量同时缩放，
    使平均成本保持不变、盈亏按持有比例归属。
    """
    filtered = []
    for row in rows:
        key = f"{row.get('账户') or ''}|{row.get('持有人') or ''}"
        ratio = user_ratios.get(key)
        if ratio is None:
            continue
        ratio_decimal = Decimal(str(ratio))
        row["金额"] = _decimal(row.get("金额")) * ratio_decimal
        row["数量"] = _decimal(row.get("数量")) * ratio_decimal
        filtered.append(row)
    return filtered


def _empty_totals() -> Dict[str, Decimal]:
    return {
        "dividend_income": Decimal("0"),
        "sale_profit": Decimal("0"),
        "sale_loss": Decimal("0"),
    }


def _empty_currency_totals() -> Dict[str, Decimal]:
    return {
        "dividend_income": Decimal("0"),
        "sale_profit": Decimal("0"),
        "sale_loss": Decimal("0"),
        "net_profit": Decimal("0"),
        "taxable_profit": Decimal("0"),
        "tax_due": Decimal("0"),
    }


def _add_event(totals: Dict[str, Decimal], event_type: str, value: Decimal) -> None:
    if event_type == "现金分红":
        totals["dividend_income"] += value
    elif value >= 0:
        totals["sale_profit"] += value
    else:
        totals["sale_loss"] += -value


def _finish_totals(totals: Dict[str, Decimal]) -> Dict[str, float]:
    net_profit = totals["dividend_income"] + totals["sale_profit"] - totals["sale_loss"]
    taxable_profit = max(net_profit, Decimal("0"))
    return {
        "dividend_income": _money(totals["dividend_income"]),
        "sale_profit": _money(totals["sale_profit"]),
        "sale_loss": _money(totals["sale_loss"]),
        "net_profit": _money(net_profit),
        "taxable_profit": _money(taxable_profit),
        "tax_due": _money(taxable_profit * TAX_RATE),
    }


def calculate_tax_statistics(
    rows: Iterable[dict],
    year: int,
    rates: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """按持仓周期顺序计算指定年度的海外交易纳税统计。"""
    states: Dict[tuple, Dict[str, Decimal]] = defaultdict(
        lambda: {
            "buy_amount": Decimal("0"),
            "sell_amount": Decimal("0"),
            "dividend_amount": Decimal("0"),
            "quantity": Decimal("0"),
        }
    )
    account_totals: Dict[tuple, Dict[str, Decimal]] = defaultdict(_empty_totals)
    details = []
    invalid_records = 0

    sorted_rows = sorted(
        rows,
        key=lambda row: (
            _date(row["日期"]),
            OPERATION_PRIORITY.get(str(row.get("操作") or ""), len(OPERATION_PRIORITY)),
            int(row.get("id") or 0),
        ),
    )
    for row in sorted_rows:
        operation = str(row.get("操作") or "")
        if operation not in VALID_OPERATIONS:
            continue

        currency = str(row.get("币种") or "").strip()
        if not currency or currency == "人民币":
            continue

        account = str(row.get("账户") or "")
        holder = str(row.get("持有人") or "")
        code = str(row.get("代码") or "")
        clearance = int(row.get("清仓次数") or 0)
        cycle_key = (currency, account, holder, code, clearance)
        state = states[cycle_key]
        event_date = _date(row["日期"])
        amount = _decimal(row.get("金额"))
        quantity = _decimal(row.get("数量"))

        if operation in {"买入", "红利再投"}:
            state["buy_amount"] += amount
            state["quantity"] += quantity
            continue

        if operation == "现金分红":
            state["dividend_amount"] += amount
            if event_date.year == year:
                _add_event(account_totals[(currency, account, holder)], operation, amount)
                details.append({
                    "date": event_date.isoformat(),
                    "account": account,
                    "holder": holder,
                    "code": code,
                    "name": str(row.get("名称") or ""),
                    "currency": currency,
                    "clearance_count": clearance,
                    "event_type": operation,
                    "quantity": None,
                    "amount": _money(amount),
                    "average_cost": None,
                    "realized_profit": None,
                    "status": "ok",
                    "message": "",
                })
            continue

        average_cost: Optional[Decimal] = None
        realized_profit: Optional[Decimal] = None
        status = "ok"
        message = ""
        if quantity <= 0:
            status = "invalid"
            message = "卖出数量必须大于0"
        elif state["quantity"] <= POSITION_EPSILON:
            status = "invalid"
            message = "卖出前持仓数量不大于0"
        elif quantity - state["quantity"] > POSITION_EPSILON:
            status = "invalid"
            message = "卖出数量超过卖出前持仓数量"
        else:
            average_cost = (
                state["buy_amount"]
                - state["sell_amount"]
                + state["dividend_amount"]
            ) / state["quantity"]
            realized_profit = amount - quantity * average_cost

        if event_date.year == year:
            if status == "ok" and realized_profit is not None:
                _add_event(
                    account_totals[(currency, account, holder)],
                    operation,
                    realized_profit,
                )
            else:
                invalid_records += 1
            details.append({
                "date": event_date.isoformat(),
                "account": account,
                "holder": holder,
                "code": code,
                "name": str(row.get("名称") or ""),
                "currency": currency,
                "clearance_count": clearance,
                "event_type": operation,
                "quantity": float(quantity) if quantity else 0.0,
                "amount": _money(amount),
                "average_cost": _cost(average_cost) if average_cost is not None else None,
                "realized_profit": _money(realized_profit) if realized_profit is not None else None,
                "status": status,
                "message": message,
            })

        state["sell_amount"] += amount
        state["quantity"] -= quantity
        if abs(state["quantity"]) <= POSITION_EPSILON:
            state["quantity"] = Decimal("0")

    accounts_by_currency: Dict[str, list] = defaultdict(list)
    currency_totals: Dict[str, Dict[str, Decimal]] = defaultdict(_empty_currency_totals)
    for (currency, account, holder), totals in sorted(account_totals.items()):
        accounts_by_currency[currency].append({
            "account": account,
            "holder": holder,
            **_finish_totals(totals),
        })
        net_profit = (
            totals["dividend_income"]
            + totals["sale_profit"]
            - totals["sale_loss"]
        )
        taxable_profit = max(net_profit, Decimal("0"))
        bucket = currency_totals[currency]
        bucket["dividend_income"] += totals["dividend_income"]
        bucket["sale_profit"] += totals["sale_profit"]
        bucket["sale_loss"] += totals["sale_loss"]
        bucket["net_profit"] += net_profit
        bucket["taxable_profit"] += taxable_profit
        bucket["tax_due"] += taxable_profit * TAX_RATE

    currencies = []
    for currency in sorted(currency_totals):
        bucket = currency_totals[currency]
        currencies.append({
            "currency": currency,
            "dividend_income": _money(bucket["dividend_income"]),
            "sale_profit": _money(bucket["sale_profit"]),
            "sale_loss": _money(bucket["sale_loss"]),
            "net_profit": _money(bucket["net_profit"]),
            "taxable_profit": _money(bucket["taxable_profit"]),
            "tax_due": _money(bucket["tax_due"]),
            "accounts": accounts_by_currency[currency],
        })

    details.sort(key=lambda item: (item["date"], item["account"], item["code"]), reverse=True)

    account_summaries = []
    total_tax_due = Decimal("0")
    total_taxable_profit = Decimal("0")
    if rates is not None:
        consolidated: Dict[tuple, Dict[str, Any]] = {}
        for (currency, account, holder), totals in sorted(account_totals.items()):
            if currency not in rates:
                raise ValueError(f"缺少币种「{currency}」的汇率")
            rate = _decimal(rates[currency])
            if rate <= 0:
                raise ValueError(f"缺少币种「{currency}」的汇率")

            net_original = (
                totals["dividend_income"]
                + totals["sale_profit"]
                - totals["sale_loss"]
            )
            net_rmb = net_original * rate
            bucket = consolidated.setdefault((account, holder), {
                "dividend_income": Decimal("0"),
                "sale_profit": Decimal("0"),
                "sale_loss": Decimal("0"),
                "net_profit": Decimal("0"),
                "currencies": [],
            })
            bucket["dividend_income"] += totals["dividend_income"] * rate
            bucket["sale_profit"] += totals["sale_profit"] * rate
            bucket["sale_loss"] += totals["sale_loss"] * rate
            bucket["net_profit"] += net_rmb
            bucket["currencies"].append({
                "currency": currency,
                "rate": float(rate),
                "dividend_income": _money(totals["dividend_income"]),
                "sale_profit": _money(totals["sale_profit"]),
                "sale_loss": _money(totals["sale_loss"]),
                "net_profit": _money(net_original),
                "net_profit_rmb": _money(net_rmb),
            })

        for (account, holder), bucket in sorted(consolidated.items()):
            net_profit = bucket["net_profit"]
            taxable_profit = max(net_profit, Decimal("0"))
            tax_due = taxable_profit * TAX_RATE
            total_tax_due += tax_due
            total_taxable_profit += taxable_profit
            account_summaries.append({
                "account": account,
                "holder": holder,
                "dividend_income": _money(bucket["dividend_income"]),
                "sale_profit": _money(bucket["sale_profit"]),
                "sale_loss": _money(bucket["sale_loss"]),
                "net_profit": _money(net_profit),
                "taxable_profit": _money(taxable_profit),
                "tax_due": _money(tax_due),
                "currencies": bucket["currencies"],
            })

    return {
        "year": year,
        "tax_rate": float(TAX_RATE),
        "scope": "non_rmb",
        "currencies": currencies,
        "details": details,
        "invalid_records": invalid_records,
        "account_summaries": account_summaries,
        "total_taxable_profit": _money(total_taxable_profit),
        "total_tax_due": _money(total_tax_due),
    }


@router.get("/api/reports/tax-statistics/options", summary="纳税统计筛选选项")
def get_tax_statistics_options(request: Request) -> Dict[str, Any]:
    username = get_current_username(request)
    perms = get_user_permissions(username)
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        overseas_join = (
            "JOIN asset_accounts a "
            "ON a.账户 = t.账户 AND a.持有人 = t.持有人"
        )
        overseas_where = "a.是否境外 = 1 AND COALESCE(a.is_active, 1) = 1"

        # 非管理员仅能看到绑定账户，筛选选项同样按权限过滤
        ratio_where = ""
        ratio_params: list = []
        if perms.get("type") != "all":
            user_ratios = get_user_ratios(conn, username, date.today().isoformat())
            ratio_where, ratio_params = build_ratio_where(user_ratios, table_alias="t")

        years_sql = (
            "SELECT DISTINCT YEAR(t.日期) AS year "
            "FROM asset_transactions t "
            f"{overseas_join} "
            "WHERE t.币种 IS NOT NULL AND TRIM(t.币种) <> '' AND t.币种 <> '人民币' "
            f"AND {overseas_where} "
            f"{ratio_where} "
            "AND YEAR(t.日期) BETWEEN 2000 AND YEAR(CURDATE()) "
            "ORDER BY year DESC"
        )
        cursor.execute(years_sql, tuple(ratio_params))
        years = [int(row["year"]) for row in cursor.fetchall() if row.get("year") is not None]

        accounts_sql = (
            "SELECT DISTINCT t.账户, t.持有人 "
            "FROM asset_transactions t "
            f"{overseas_join} "
            "WHERE t.币种 IS NOT NULL AND TRIM(t.币种) <> '' AND t.币种 <> '人民币' "
            f"AND {overseas_where} "
            f"{ratio_where} "
            "ORDER BY t.账户, t.持有人"
        )
        cursor.execute(accounts_sql, tuple(ratio_params))
        option_rows = cursor.fetchall()
        accounts = set()
        holders = set()
        holders_by_account = defaultdict(set)
        for row in option_rows:
            account = str(row.get("账户") or "").strip()
            holder = str(row.get("持有人") or "").strip()
            if account:
                accounts.add(account)
            if holder:
                holders.add(holder)
            if account and holder:
                holders_by_account[account].add(holder)

        sorted_accounts = sorted(accounts)
        options = {
            "years": years,
            "accounts": sorted_accounts,
            "holders": sorted(holders),
            "holders_by_account": {
                account: sorted(holders_by_account.get(account, set()))
                for account in sorted_accounts
            },
        }
        return {
            "success": True,
            "code": 200,
            "message": "纳税统计筛选选项获取成功",
            "data": options,
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("获取纳税统计筛选选项失败: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="获取纳税统计筛选选项失败")
    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


@router.post("/api/reports/tax-statistics", summary="海外交易年度纳税统计")
def get_tax_statistics(params: TaxStatisticsParams, request: Request) -> Dict[str, Any]:
    username = get_current_username(request)
    perms = get_user_permissions(username)
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 非管理员仅统计其绑定账户，并按持有比例缩放金额与数量
        is_admin = perms.get("type") == "all"
        user_ratios: Dict[str, float] = {}
        ratio_where = ""
        ratio_params: list = []
        if not is_admin:
            user_ratios = get_user_ratios(conn, username, date.today().isoformat())
            ratio_where, ratio_params = build_ratio_where(user_ratios, table_alias="t")

        query = """
            SELECT t.id, t.日期, t.账户, t.持有人, t.代码, t.名称, t.操作,
                   t.金额, t.数量, t.币种, t.清仓次数
            FROM asset_transactions t
            JOIN asset_accounts a ON a.账户 = t.账户 AND a.持有人 = t.持有人
            WHERE t.日期 <= %s
              AND t.币种 IS NOT NULL
              AND TRIM(t.币种) <> ''
              AND t.币种 <> '人民币'
              AND a.是否境外 = 1
              AND COALESCE(a.is_active, 1) = 1
              AND t.操作 IN ('买入', '卖出', '红利再投', '现金分红')
        """
        query_params = [f"{params.year}-12-31"]
        if params.account:
            query += " AND t.账户 = %s"
            query_params.append(params.account)
        if params.holder:
            query += " AND t.持有人 = %s"
            query_params.append(params.holder)
        if ratio_where:
            query += f" {ratio_where}"
            query_params.extend(ratio_params)
        query += " ORDER BY t.账户, t.持有人, t.代码, t.清仓次数, t.日期, t.id"
        cursor.execute(query, tuple(query_params))
        rows = cursor.fetchall()
        if not is_admin:
            rows = _filter_and_scale_rows(rows, user_ratios)

        cutoff = f"{params.year}-12-31"
        currencies = sorted({
            str(row.get("币种") or "").strip()
            for row in rows
            if str(row.get("币种") or "").strip()
            and str(row.get("币种") or "").strip() != "人民币"
        })
        rates: Dict[str, Decimal] = {}
        rate_details: Dict[str, Dict[str, Any]] = {}
        if currencies:
            placeholders = ", ".join(["%s"] * len(currencies))
            cursor.execute(
                f"SELECT 币种, 汇率, 日期 FROM exchange_rate "
                f"WHERE 日期 <= %s AND 币种 IN ({placeholders}) "
                f"ORDER BY 币种, 日期 DESC",
                tuple([cutoff] + currencies),
            )
            for rate_row in cursor.fetchall():
                currency = str(rate_row.get("币种") or "")
                if not currency or currency in rates:
                    continue
                rate_value = _decimal(rate_row.get("汇率"))
                if rate_value <= 0:
                    continue
                rates[currency] = rate_value
                rate_date = rate_row.get("日期")
                rate_date_text = (
                    rate_date.isoformat()
                    if hasattr(rate_date, "isoformat")
                    else str(rate_date)[:10]
                )
                rate_details[currency] = {
                    "rate": float(rate_value),
                    "date": rate_date_text,
                }

        missing_currencies = [currency for currency in currencies if currency not in rates]
        if missing_currencies:
            raise HTTPException(
                status_code=400,
                detail=f"缺少币种「{'、'.join(missing_currencies)}」在 {cutoff} 前的汇率",
            )

        try:
            result = calculate_tax_statistics(rows, params.year, rates)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        result["rate_date"] = cutoff
        result["rates"] = rate_details
        return {
            "success": True,
            "code": 200,
            "message": "纳税统计计算完成",
            "data": result,
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("计算纳税统计失败: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="计算纳税统计失败")
    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()
