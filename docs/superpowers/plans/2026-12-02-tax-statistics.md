# 纳税统计 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在统计分析页新增按年度、账户和原币种统计海外交易现金分红、已实现卖出盈亏及 20% 预估税额的“纳税统计”功能。

**Architecture:** 新建独立的 `tax_reports` 路由模块，使用一个无数据库依赖的 Decimal 顺序状态机，严格按 `(账户, 持有人, 代码, 清仓次数)` 隔离持仓周期并计算每笔卖出前平均成本。API 只负责认证、参数化查询和响应封装；原生 HTML/JavaScript 页面消费结构化结果并渲染币种汇总、账户小计和事件明细。

**Tech Stack:** Python 3.11、FastAPI、Pydantic v2、MySQL Connector、Decimal、pytest、原生 JavaScript、Tailwind CSS 3.4。

---

## 文件结构

- Create: `backend/routes/tax_reports.py` — 纳税计算纯函数、筛选选项接口和统计接口。
- Create: `tests/test_tax_reports.py` — 计算口径、API、路由注册和前端结构测试。
- Modify: `backend/models/schemas.py` — `TaxStatisticsParams` 请求模型。
- Modify: `backend/main.py` — 注册 `tax_reports.router`。
- Modify: `tests/conftest.py` — 将新路由数据库工厂纳入统一 mock。
- Modify: `frontend/analytics.html` — 新标签、面板、数据加载和渲染逻辑。
- Modify: `frontend/static/css/tailwind.css` — 由 `npm run build:css` 自动重建。
- Existing spec: `docs/superpowers/specs/2026-12-02-tax-statistics-design.md` — 已确定的业务口径。

### Task 1: 请求模型与路由骨架

**Files:**
- Modify: `backend/models/schemas.py:505-516`
- Create: `backend/routes/tax_reports.py`
- Modify: `backend/main.py:41-100`
- Modify: `tests/conftest.py:54-65`
- Test: `tests/test_tax_reports.py`

- [ ] **Step 1: 写请求校验和路由注册失败测试**

创建 `tests/test_tax_reports.py`，先加入：

```python
from datetime import date
from pathlib import Path

import pytest

from models.schemas import TaxStatisticsParams


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class TestTaxStatisticsParams:
    def test_accepts_current_year_and_optional_account(self):
        params = TaxStatisticsParams(year=date.today().year, account="海外账户")
        assert params.year == date.today().year
        assert params.account == "海外账户"

    def test_rejects_future_year(self):
        with pytest.raises(ValueError, match="未来年份"):
            TaxStatisticsParams(year=date.today().year + 1)


def test_tax_statistics_route_is_registered(client):
    response = client.post("/api/reports/tax-statistics", json={"year": date.today().year})
    assert response.status_code == 401
```

- [ ] **Step 2: 运行测试确认失败**

Run: `backend/venv/bin/python -m pytest tests/test_tax_reports.py -q`

Expected: collection fails because `TaxStatisticsParams` does not exist, or route returns 404.

- [ ] **Step 3: 新增 Pydantic 模型**

在 `PeriodReturnsParams` 后添加：

```python
class TaxStatisticsParams(BaseModel):
    """海外交易年度纳税统计查询参数。"""
    year: int = Field(..., ge=2000, description="纳税年度")
    account: Optional[str] = Field(None, min_length=1, max_length=100)

    @field_validator("year")
    @classmethod
    def validate_year(cls, value: int) -> int:
        current_year = datetime.now().year
        if value > current_year:
            raise ValueError("纳税年度不能是未来年份")
        return value
```

- [ ] **Step 4: 创建路由骨架并注册**

创建 `backend/routes/tax_reports.py`：

```python
"""海外交易纳税统计端点。"""

import logging
from typing import Any, Dict

from fastapi import APIRouter, Request

from auth.jwt import get_current_username
from models.schemas import TaxStatisticsParams


logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/api/reports/tax-statistics", summary="海外交易年度纳税统计")
def get_tax_statistics(params: TaxStatisticsParams, request: Request) -> Dict[str, Any]:
    get_current_username(request)
    return {
        "success": True,
        "code": 200,
        "message": "纳税统计计算完成",
        "data": {
            "year": params.year,
            "tax_rate": 0.2,
            "scope": "non_rmb",
            "currencies": [],
            "details": [],
            "invalid_records": 0,
        },
    }
```

在 `backend/main.py` 的 routes import 加入 `tax_reports`，并在 `reports.router` 后注册：

```python
from routes import auth, holdings, admin, trades, scripts, bindings, ask, admin_nav, data_check, capital_flows, filter_options, detail_query, asset_codes, reports, tax_reports

# ...
app.include_router(reports.router)
app.include_router(tax_reports.router)
```

在 `tests/conftest.py` 的 `modules_to_patch` 加入：

```python
"routes.tax_reports.get_db_connection",
```

路由骨架下一任务会导入该名称，因此本步骤同时在 `tax_reports.py` 加入：

```python
from db.connection import get_db_connection
```

- [ ] **Step 5: 运行模型与注册测试**

Run: `backend/venv/bin/python -m pytest tests/test_tax_reports.py -q`

Expected: 3 passed。

### Task 2: 持仓周期平均成本与年度事件计算

**Files:**
- Modify: `backend/routes/tax_reports.py`
- Test: `tests/test_tax_reports.py`

- [ ] **Step 1: 写现金分红、卖出盈利和跨年成本失败测试**

在测试文件导入 `calculate_tax_statistics`，并加入：

```python
from routes.tax_reports import calculate_tax_statistics


def trade(row_id, day, operation, amount, quantity=0, *, account="A账户",
          holder="甲", code="ABC", currency="美元", clearance=0, name="ABC公司"):
    return {
        "id": row_id,
        "日期": day,
        "账户": account,
        "持有人": holder,
        "代码": code,
        "名称": name,
        "操作": operation,
        "金额": amount,
        "数量": quantity,
        "币种": currency,
        "清仓次数": clearance,
    }


class TestCalculateTaxStatistics:
    def test_uses_prior_cycle_history_for_sale_and_adds_dividend(self):
        rows = [
            trade(1, "2025-12-01", "买入", 1000, 10),
            trade(2, "2026-03-01", "现金分红", 50),
            trade(3, "2026-06-01", "卖出", 600, 5),
        ]

        result = calculate_tax_statistics(rows, 2026)

        usd = result["currencies"][0]
        assert usd["dividend_income"] == 50.0
        assert usd["sale_profit"] == 75.0
        assert usd["sale_loss"] == 0.0
        assert usd["net_profit"] == 125.0
        assert usd["tax_due"] == 25.0
        sale = next(item for item in result["details"] if item["event_type"] == "卖出")
        assert sale["average_cost"] == 105.0
        assert sale["realized_profit"] == 75.0
```

计算解释：卖出前平均成本 `(1000 + 50) / 10 = 105`，卖出盈利 `600 - 5×105 = 75`。

- [ ] **Step 2: 运行测试确认函数缺失或断言失败**

Run: `backend/venv/bin/python -m pytest tests/test_tax_reports.py::TestCalculateTaxStatistics::test_uses_prior_cycle_history_for_sale_and_adds_dividend -q`

Expected: FAIL，`calculate_tax_statistics` 尚不存在。

- [ ] **Step 3: 实现 Decimal 状态机和汇总器**

在 `tax_reports.py` 增加日期/Decimal 辅助函数、持仓状态和 `calculate_tax_statistics(rows, year)`。实现必须遵循以下完整状态转换：

```python
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Dict, Iterable, Optional


TAX_RATE = Decimal("0.20")
MONEY_QUANT = Decimal("0.01")
COST_QUANT = Decimal("0.000001")
POSITION_EPSILON = Decimal("0.00000001")
VALID_OPERATIONS = frozenset({"买入", "卖出", "红利再投", "现金分红"})


def _decimal(value: Any) -> Decimal:
    if value is None or value == "":
        return Decimal("0")
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return Decimal("0")


def _date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()


def _money(value: Decimal) -> float:
    return float(value.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP))


def _cost(value: Decimal) -> float:
    return float(value.quantize(COST_QUANT, rounding=ROUND_HALF_UP))


def _empty_totals() -> Dict[str, Decimal]:
    return {
        "dividend_income": Decimal("0"),
        "sale_profit": Decimal("0"),
        "sale_loss": Decimal("0"),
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


def calculate_tax_statistics(rows: Iterable[dict], year: int) -> Dict[str, Any]:
    states: Dict[tuple, Dict[str, Decimal]] = defaultdict(
        lambda: {
            "buy_amount": Decimal("0"),
            "sell_amount": Decimal("0"),
            "dividend_amount": Decimal("0"),
            "quantity": Decimal("0"),
        }
    )
    currency_totals: Dict[str, Dict[str, Decimal]] = defaultdict(_empty_totals)
    account_totals: Dict[tuple, Dict[str, Decimal]] = defaultdict(_empty_totals)
    details = []
    invalid_records = 0

    sorted_rows = sorted(rows, key=lambda row: (_date(row["日期"]), int(row.get("id") or 0)))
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
        cycle_key = (account, holder, code, clearance)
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
                _add_event(currency_totals[currency], operation, amount)
                _add_event(account_totals[(currency, account)], operation, amount)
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

        # 卖出：平均成本必须使用当前卖出前的状态。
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
                _add_event(currency_totals[currency], operation, realized_profit)
                _add_event(account_totals[(currency, account)], operation, realized_profit)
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

        # 即使历史记录存在数据质量问题，也继续维护原始累计值，供后续记录核对。
        state["sell_amount"] += amount
        state["quantity"] -= quantity
        if abs(state["quantity"]) <= POSITION_EPSILON:
            state["quantity"] = Decimal("0")

    currencies = []
    for currency in sorted(currency_totals):
        currency_result = {"currency": currency, **_finish_totals(currency_totals[currency])}
        currency_result["accounts"] = [
            {"account": account, **_finish_totals(account_totals[(currency, account)])}
            for ccy, account in sorted(account_totals)
            if ccy == currency
        ]
        currencies.append(currency_result)

    details.sort(key=lambda item: (item["date"], item["account"], item["code"]), reverse=True)
    return {
        "year": year,
        "tax_rate": float(TAX_RATE),
        "scope": "non_rmb",
        "currencies": currencies,
        "details": details,
        "invalid_records": invalid_records,
    }
```

- [ ] **Step 4: 运行核心测试确认通过**

Run: `backend/venv/bin/python -m pytest tests/test_tax_reports.py::TestCalculateTaxStatistics::test_uses_prior_cycle_history_for_sale_and_adds_dividend -q`

Expected: 1 passed。

- [ ] **Step 5: 写清仓周期、红利再投、亏损和无效记录测试**

加入以下测试；测试数据要明确使用不同 `clearance`、账户和币种：

```python
    def test_does_not_cross_clearance_cycles(self):
        rows = [
            trade(1, "2025-01-01", "买入", 100, 10, clearance=1),
            trade(2, "2025-02-01", "卖出", 200, 10, clearance=1),
            trade(3, "2026-01-01", "买入", 1000, 10, clearance=0),
            trade(4, "2026-02-01", "卖出", 600, 5, clearance=0),
        ]
        result = calculate_tax_statistics(rows, 2026)
        sale = result["details"][0]
        assert sale["average_cost"] == 100.0
        assert sale["realized_profit"] == 100.0

    def test_reinvested_dividend_changes_cost_but_not_cash_dividend_income(self):
        rows = [
            trade(1, "2026-01-01", "买入", 1000, 10),
            trade(2, "2026-02-01", "红利再投", 220, 2),
            trade(3, "2026-03-01", "卖出", 650, 5),
        ]
        result = calculate_tax_statistics(rows, 2026)
        usd = result["currencies"][0]
        assert usd["dividend_income"] == 0.0
        assert usd["sale_profit"] == 141.67

    def test_net_loss_has_no_tax_and_currencies_do_not_offset(self):
        rows = [
            trade(1, "2026-01-01", "买入", 1000, 10),
            trade(2, "2026-03-01", "卖出", 400, 5),
            trade(3, "2026-01-01", "买入", 500, 5, account="B账户", currency="港币"),
            trade(4, "2026-03-01", "卖出", 750, 5, account="B账户", currency="港币"),
        ]
        result = calculate_tax_statistics(rows, 2026)
        by_currency = {item["currency"]: item for item in result["currencies"]}
        assert by_currency["美元"]["net_profit"] == -100.0
        assert by_currency["美元"]["tax_due"] == 0.0
        assert by_currency["港币"]["net_profit"] == 250.0
        assert by_currency["港币"]["tax_due"] == 50.0

    def test_currency_tax_nets_accounts_before_applying_rate(self):
        rows = [
            trade(1, "2026-01-01", "买入", 1000, 10, account="盈利账户"),
            trade(2, "2026-02-01", "卖出", 700, 5, account="盈利账户"),
            trade(3, "2026-01-01", "买入", 1000, 10, account="亏损账户"),
            trade(4, "2026-02-01", "卖出", 300, 5, account="亏损账户"),
        ]
        usd = calculate_tax_statistics(rows, 2026)["currencies"][0]
        assert usd["net_profit"] == 0.0
        assert usd["tax_due"] == 0.0
        assert sum(account["tax_due"] for account in usd["accounts"]) == 40.0

    def test_invalid_sale_is_reported_and_excluded(self):
        rows = [trade(1, "2026-01-01", "卖出", 500, 5)]
        result = calculate_tax_statistics(rows, 2026)
        assert result["invalid_records"] == 1
        assert result["currencies"] == []
        assert result["details"][0]["status"] == "invalid"
        assert result["details"][0]["realized_profit"] is None
```

- [ ] **Step 6: 运行全部纯计算测试并调整舍入边界**

Run: `backend/venv/bin/python -m pytest tests/test_tax_reports.py::TestCalculateTaxStatistics -q`

Expected: 6 passed。若 `141.67` 因中间提前舍入而失败，保持平均成本内部 Decimal 全精度，只在响应转换时舍入。

### Task 3: 数据库查询与 FastAPI 响应

**Files:**
- Modify: `backend/routes/tax_reports.py`
- Modify: `tests/test_tax_reports.py`

- [ ] **Step 1: 写统计接口与筛选选项失败测试**

加入 API 测试：

```python
class TestTaxStatisticsApi:
    def test_statistics_queries_history_through_year_end(self, client, auth_headers_admin, mock_db):
        mock_db.fetchone.side_effect = [{"角色": "admin"}]
        mock_db.fetchall.return_value = [
            trade(1, "2025-12-01", "买入", 1000, 10),
            trade(2, "2026-06-01", "卖出", 600, 5),
        ]

        response = client.post(
            "/api/reports/tax-statistics",
            json={"year": 2026, "account": "A账户"},
            headers=auth_headers_admin,
        )

        assert response.status_code == 200
        payload = response.json()
        assert payload["success"] is True
        assert payload["data"]["currencies"][0]["sale_profit"] == 100.0
        query, params = next(
            call.args for call in mock_db.execute.call_args_list
            if "FROM asset_transactions" in call.args[0]
        )
        assert "日期 <= %s" in query
        assert "币种 <> '人民币'" in query
        assert "账户 = %s" in query
        assert "ORDER BY 账户, 持有人, 代码, 清仓次数, 日期, id" in query
        assert params == ("2026-12-31", "A账户")

    def test_options_returns_years_and_accounts(self, client, auth_headers_admin, mock_db):
        mock_db.fetchone.side_effect = [{"角色": "admin"}]
        mock_db.fetchall.side_effect = [
            [{"year": 2026}, {"year": 2025}],
            [{"账户": "A账户"}, {"账户": "B账户"}],
        ]

        response = client.get(
            "/api/reports/tax-statistics/options",
            headers=auth_headers_admin,
        )

        assert response.status_code == 200
        assert response.json()["data"] == {
            "years": [2026, 2025],
            "accounts": ["A账户", "B账户"],
        }

    def test_member_receives_same_unscaled_data(self, client, auth_headers_member, mock_db):
        mock_db.fetchone.side_effect = [{"角色": "member"}]
        mock_db.fetchall.return_value = [
            trade(1, "2026-01-01", "买入", 1000, 10),
            trade(2, "2026-02-01", "卖出", 600, 5),
        ]
        response = client.post(
            "/api/reports/tax-statistics",
            json={"year": 2026},
            headers=auth_headers_member,
        )
        assert response.status_code == 200
        assert response.json()["data"]["currencies"][0]["sale_profit"] == 100.0
        sql = "\n".join(call.args[0] for call in mock_db.execute.call_args_list)
        assert "user_account_bindings" not in sql
```

- [ ] **Step 2: 运行 API 测试确认失败**

Run: `backend/venv/bin/python -m pytest tests/test_tax_reports.py::TestTaxStatisticsApi -q`

Expected: FAIL，路由仍返回空数据且 options 路由不存在。

- [ ] **Step 3: 实现筛选选项接口**

在 `tax_reports.py` 新增：

```python
@router.get("/api/reports/tax-statistics/options", summary="纳税统计筛选选项")
def get_tax_statistics_options(request: Request) -> Dict[str, Any]:
    get_current_username(request)
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        base_where = "币种 IS NOT NULL AND TRIM(币种) <> '' AND 币种 <> '人民币'"
        cursor.execute(
            f"SELECT DISTINCT YEAR(日期) AS year FROM asset_transactions "
            f"WHERE {base_where} ORDER BY year DESC"
        )
        years = [int(row["year"]) for row in cursor.fetchall() if row.get("year") is not None]
        cursor.execute(
            f"SELECT DISTINCT 账户 FROM asset_transactions "
            f"WHERE {base_where} AND 账户 IS NOT NULL AND TRIM(账户) <> '' ORDER BY 账户"
        )
        accounts = [str(row["账户"]) for row in cursor.fetchall() if row.get("账户")]
        return {
            "success": True,
            "code": 200,
            "message": "纳税统计筛选选项获取成功",
            "data": {"years": years, "accounts": accounts},
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("获取纳税统计筛选选项失败: %s", exc)
        raise HTTPException(status_code=500, detail="获取纳税统计筛选选项失败")
    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()
```

同时把 FastAPI import 改为：

```python
from fastapi import APIRouter, HTTPException, Request
```

- [ ] **Step 4: 用真实查询替换统计路由骨架**

统计路由使用以下参数化查询和响应结构：

```python
@router.post("/api/reports/tax-statistics", summary="海外交易年度纳税统计")
def get_tax_statistics(params: TaxStatisticsParams, request: Request) -> Dict[str, Any]:
    get_current_username(request)
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        query = """
            SELECT id, 日期, 账户, 持有人, 代码, 名称, 操作,
                   金额, 数量, 币种, 清仓次数
            FROM asset_transactions
            WHERE 日期 <= %s
              AND 币种 IS NOT NULL
              AND TRIM(币种) <> ''
              AND 币种 <> '人民币'
              AND 操作 IN ('买入', '卖出', '红利再投', '现金分红')
        """
        query_params = [f"{params.year}-12-31"]
        if params.account:
            query += " AND 账户 = %s"
            query_params.append(params.account)
        query += " ORDER BY 账户, 持有人, 代码, 清仓次数, 日期, id"
        cursor.execute(query, tuple(query_params))
        rows = cursor.fetchall()
        result = calculate_tax_statistics(rows, params.year)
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
```

- [ ] **Step 5: 运行 API 和整个新测试文件**

Run: `backend/venv/bin/python -m pytest tests/test_tax_reports.py -q`

Expected: 全部通过。

### Task 4: 纳税统计标签与表格界面

**Files:**
- Modify: `frontend/analytics.html:45-52,279-327,366-397`，并在现有周期收益脚本后加入纳税统计逻辑
- Modify: `tests/test_tax_reports.py`

- [ ] **Step 1: 写前端结构失败测试**

加入：

```python
class TestTaxStatisticsFrontend:
    @staticmethod
    def html():
        return (PROJECT_ROOT / "frontend" / "analytics.html").read_text(encoding="utf-8")

    def test_tab_panel_and_controls_exist(self):
        html = self.html()
        assert 'data-tab="taxStatistics"' in html
        assert '>纳税统计</button>' in html
        assert 'id="panel-taxStatistics"' in html
        assert 'id="taxYearSelect"' in html
        assert 'id="taxAccountSelect"' in html
        assert 'id="taxSearchBtn"' in html
        assert 'id="taxStatisticsContent"' in html
        assert 'id="taxInvalidWarning"' in html

    def test_frontend_calls_and_renders_tax_api(self):
        html = self.html()
        assert "/api/reports/tax-statistics/options" in html
        assert "/api/reports/tax-statistics" in html
        assert "function initTaxStatisticsTab()" in html
        assert "function loadTaxStatistics()" in html
        assert "function renderTaxStatistics(data)" in html
        assert "无需缴税" in html
```

- [ ] **Step 2: 运行前端结构测试确认失败**

Run: `backend/venv/bin/python -m pytest tests/test_tax_reports.py::TestTaxStatisticsFrontend -q`

Expected: 2 failed。

- [ ] **Step 3: 增加标签、面板和切换初始化**

在周期收益按钮后加入：

```html
<button class="tab-btn" data-tab="taxStatistics"><i class="fa fa-calculator mr-2"></i>纳税统计</button>
```

在周期收益面板后加入：

```html
<!-- ========== Tab 面板：纳税统计 ========== -->
<div class="tab-panel" id="panel-taxStatistics">
    <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div class="filter-container rounded-xl p-4 mb-6 animate-fade-in">
            <div class="flex flex-col sm:flex-row sm:items-end gap-4">
                <div class="w-full sm:w-48">
                    <label class="block text-sm font-medium text-gray-700 mb-1">纳税年度</label>
                    <select id="taxYearSelect" class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"></select>
                </div>
                <div class="w-full sm:w-64">
                    <label class="block text-sm font-medium text-gray-700 mb-1">账户</label>
                    <select id="taxAccountSelect" class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm">
                        <option value="">全部账户</option>
                    </select>
                </div>
                <button id="taxSearchBtn" class="btn-search"><i class="fa fa-search mr-2"></i>查询</button>
                <button id="taxResetBtn" class="btn-reset"><i class="fa fa-refresh mr-2"></i>重置</button>
            </div>
            <p class="text-xs text-gray-500 mt-3">仅统计非人民币交易；币种独立核算，税率按 20% 估算。</p>
        </div>

        <div id="taxInvalidWarning" class="hidden mb-6 bg-yellow-50 border border-yellow-200 text-yellow-800 px-4 py-3 rounded-lg text-sm"></div>
        <div id="taxStatisticsContent"></div>
        <div id="taxLoading" class="py-12 text-center hidden">
            <div class="loading-spinner mx-auto mb-4"></div>
            <p class="text-gray-500">正在计算纳税统计...</p>
        </div>
        <div id="taxError" class="py-12 text-center hidden">
            <div class="bg-red-100 w-24 h-24 rounded-full flex items-center justify-center mx-auto mb-4">
                <i class="fa fa-exclamation-triangle text-red-400 text-3xl"></i>
            </div>
            <p class="text-red-500" id="taxErrorMsg">加载纳税统计时发生错误</p>
            <button id="taxRetryBtn" class="mt-4 px-6 py-2 bg-primary text-white rounded-lg hover:bg-blue-700">
                <i class="fa fa-refresh mr-2"></i>重试
            </button>
        </div>
    </div>
</div>
```

在标签切换处理器中加入：

```javascript
if (tabName === 'taxStatistics') {
    initTaxStatisticsTab();
}
```

- [ ] **Step 4: 实现选项加载、查询和格式化函数**

在周期收益脚本后增加：

```javascript
// ---------------------- 纳税统计 ----------------------
var taxTabInitialized = false;
var taxOptions = { years: [], accounts: [] };

function initTaxStatisticsTab() {
    if (taxTabInitialized) return;
    taxTabInitialized = true;
    document.getElementById('taxSearchBtn').addEventListener('click', loadTaxStatistics);
    document.getElementById('taxRetryBtn').addEventListener('click', loadTaxStatistics);
    document.getElementById('taxResetBtn').addEventListener('click', function() {
        document.getElementById('taxAccountSelect').value = '';
        var currentYear = String(new Date().getFullYear());
        var yearSelect = document.getElementById('taxYearSelect');
        yearSelect.value = taxOptions.years.map(String).includes(currentYear)
            ? currentYear
            : (yearSelect.options.length ? yearSelect.options[0].value : currentYear);
        loadTaxStatistics();
    });
    loadTaxStatisticsOptions();
}

async function loadTaxStatisticsOptions() {
    var errorEl = document.getElementById('taxError');
    try {
        var response = await fetchWithErrorHandling('/api/reports/tax-statistics/options');
        var payload = await parseResponse(response);
        if (!payload.success || !payload.data) throw new Error(payload.message || '筛选选项加载失败');
        taxOptions = payload.data;
        var years = (taxOptions.years || []).slice();
        var currentYear = new Date().getFullYear();
        if (!years.includes(currentYear)) years.unshift(currentYear);
        var yearSelect = document.getElementById('taxYearSelect');
        yearSelect.innerHTML = years.map(function(year) {
            return '<option value="' + year + '">' + year + '年</option>';
        }).join('');
        yearSelect.value = String(currentYear);

        var accountSelect = document.getElementById('taxAccountSelect');
        accountSelect.innerHTML = '<option value="">全部账户</option>' +
            (taxOptions.accounts || []).map(function(account) {
                return '<option value="' + escapeHtml(account) + '">' + escapeHtml(account) + '</option>';
            }).join('');
        await loadTaxStatistics();
    } catch (error) {
        console.error('加载纳税统计筛选选项失败:', error);
        document.getElementById('taxErrorMsg').textContent = error.message || '筛选选项加载失败';
        errorEl.classList.remove('hidden');
    }
}

async function loadTaxStatistics() {
    var contentEl = document.getElementById('taxStatisticsContent');
    var loadingEl = document.getElementById('taxLoading');
    var errorEl = document.getElementById('taxError');
    var warningEl = document.getElementById('taxInvalidWarning');
    try {
        contentEl.innerHTML = '';
        errorEl.classList.add('hidden');
        warningEl.classList.add('hidden');
        loadingEl.classList.remove('hidden');
        var body = { year: parseInt(document.getElementById('taxYearSelect').value, 10) };
        var account = document.getElementById('taxAccountSelect').value;
        if (account) body.account = account;
        var response = await fetchWithErrorHandling('/api/reports/tax-statistics', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body)
        });
        var payload = await parseResponse(response);
        if (!payload.success || !payload.data) throw new Error(payload.message || '纳税统计加载失败');
        renderTaxStatistics(payload.data);
    } catch (error) {
        console.error('加载纳税统计失败:', error);
        document.getElementById('taxErrorMsg').textContent = error.message || '纳税统计加载失败';
        errorEl.classList.remove('hidden');
    } finally {
        loadingEl.classList.add('hidden');
    }
}

function taxCurrencySymbol(currency) {
    return { '美元': '$', '港币': 'HK$', '港元': 'HK$' }[currency] || currency + ' ';
}

function formatTaxMoney(value, currency) {
    var number = Number(value || 0);
    return taxCurrencySymbol(currency) + number.toLocaleString('zh-CN', {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });
}

function taxValueClass(value) {
    return Number(value || 0) >= 0 ? 'text-red-600' : 'text-green-600';
}
```

- [ ] **Step 5: 实现币种卡片、账户表和明细表渲染**

继续增加 `renderTaxStatistics(data)`。函数必须：

1. 当 `data.invalid_records > 0` 时显示 `taxInvalidWarning`，文本包含“有 N 条卖出记录无法计算，已从汇总和税额中排除”。
2. 无币种且无明细时输出空状态。
3. 每个币种输出六个指标和账户小计表。
4. 税额为 0 时明确输出“无需缴税”。
5. 明细输出所有字段，并对 `status === 'invalid'` 显示原因。

使用以下完整渲染骨架：

```javascript
function renderTaxStatistics(data) {
    var contentEl = document.getElementById('taxStatisticsContent');
    var warningEl = document.getElementById('taxInvalidWarning');
    var currencies = data.currencies || [];
    var details = data.details || [];

    if (data.invalid_records > 0) {
        warningEl.textContent = '有 ' + data.invalid_records + ' 条卖出记录无法计算，已从汇总和税额中排除。请在计税明细中核对。';
        warningEl.classList.remove('hidden');
    } else {
        warningEl.classList.add('hidden');
    }

    if (currencies.length === 0 && details.length === 0) {
        contentEl.innerHTML = '<div class="bg-white rounded-xl shadow-lg p-12 text-center text-gray-400">' +
            '<i class="fa fa-inbox text-4xl mb-3"></i><p>' + data.year + ' 年暂无海外交易纳税数据</p></div>';
        return;
    }

    var html = '';
    currencies.forEach(function(item) {
        var taxText = item.tax_due > 0 ? formatTaxMoney(item.tax_due, item.currency) : '无需缴税';
        html += '<section class="bg-white rounded-xl shadow-lg p-6 mb-6">';
        html += '<div class="flex items-center justify-between mb-5"><h3 class="text-lg font-semibold text-gray-800">' +
            escapeHtml(item.currency) + '汇总</h3><span class="text-xs text-gray-500">税率 ' +
            Math.round((data.tax_rate || 0.2) * 100) + '%</span></div>';
        html += '<div class="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3 mb-6">';
        [
            ['现金分红', item.dividend_income, 'text-red-600'],
            ['卖出盈利', item.sale_profit, 'text-red-600'],
            ['卖出亏损', -item.sale_loss, 'text-green-600'],
            ['净盈利', item.net_profit, taxValueClass(item.net_profit)],
            ['应税盈利', item.taxable_profit, taxValueClass(item.taxable_profit)],
            ['预估税额', item.tax_due, item.tax_due > 0 ? 'text-orange-600' : 'text-gray-500']
        ].forEach(function(metric) {
            var display = metric[0] === '预估税额' ? taxText : formatTaxMoney(metric[1], item.currency);
            html += '<div class="stat-card rounded-lg p-3 text-center"><p class="text-xs text-gray-500 mb-1">' + metric[0] +
                '</p><p class="text-sm font-bold ' + metric[2] + '">' + display + '</p></div>';
        });
        html += '</div>';
        html += '<div class="table-container"><table class="min-w-full divide-y divide-gray-200"><thead class="bg-gray-50"><tr>' +
            '<th class="px-3 py-2 text-left text-xs text-gray-500">账户</th>' +
            '<th class="px-3 py-2 text-right text-xs text-gray-500">现金分红</th>' +
            '<th class="px-3 py-2 text-right text-xs text-gray-500">卖出盈利</th>' +
            '<th class="px-3 py-2 text-right text-xs text-gray-500">卖出亏损</th>' +
            '<th class="px-3 py-2 text-right text-xs text-gray-500">净盈利</th>' +
            '<th class="px-3 py-2 text-right text-xs text-gray-500">预估税额</th></tr></thead><tbody class="divide-y divide-gray-100">';
        (item.accounts || []).forEach(function(account) {
            html += '<tr><td class="px-3 py-2 text-sm text-gray-700">' + escapeHtml(account.account) + '</td>' +
                '<td class="px-3 py-2 text-sm text-right font-mono">' + formatTaxMoney(account.dividend_income, item.currency) + '</td>' +
                '<td class="px-3 py-2 text-sm text-right font-mono text-red-600">' + formatTaxMoney(account.sale_profit, item.currency) + '</td>' +
                '<td class="px-3 py-2 text-sm text-right font-mono text-green-600">' + formatTaxMoney(-account.sale_loss, item.currency) + '</td>' +
                '<td class="px-3 py-2 text-sm text-right font-mono ' + taxValueClass(account.net_profit) + '">' + formatTaxMoney(account.net_profit, item.currency) + '</td>' +
                '<td class="px-3 py-2 text-sm text-right font-mono">' + (account.tax_due > 0 ? formatTaxMoney(account.tax_due, item.currency) : '无需缴税') + '</td></tr>';
        });
        html += '</tbody></table></div></section>';
    });

    html += '<section class="bg-white rounded-xl shadow-lg p-6"><h3 class="text-lg font-semibold text-gray-800 mb-4">计税明细</h3>' +
        '<div class="table-container" style="max-height:520px;"><table class="min-w-full divide-y divide-gray-200"><thead class="bg-gray-50"><tr>' +
        '<th class="px-3 py-2 text-left text-xs text-gray-500">日期</th><th class="px-3 py-2 text-left text-xs text-gray-500">账户 / 持有人</th>' +
        '<th class="px-3 py-2 text-left text-xs text-gray-500">代码 / 名称</th><th class="px-3 py-2 text-left text-xs text-gray-500">币种</th>' +
        '<th class="px-3 py-2 text-left text-xs text-gray-500">类型</th><th class="px-3 py-2 text-right text-xs text-gray-500">数量</th>' +
        '<th class="px-3 py-2 text-right text-xs text-gray-500">金额</th><th class="px-3 py-2 text-right text-xs text-gray-500">平均成本</th>' +
        '<th class="px-3 py-2 text-right text-xs text-gray-500">卖出盈亏 / 状态</th></tr></thead><tbody class="divide-y divide-gray-100">';
    details.forEach(function(detail) {
        var status = detail.status === 'invalid'
            ? '<span class="text-yellow-700">无法计算：' + escapeHtml(detail.message || '') + '</span>'
            : (detail.event_type === '卖出'
                ? '<span class="' + taxValueClass(detail.realized_profit) + '">' + formatTaxMoney(detail.realized_profit, detail.currency) + '</span>'
                : '<span class="text-gray-400">--</span>');
        html += '<tr><td class="px-3 py-2 text-sm whitespace-nowrap">' + detail.date + '</td>' +
            '<td class="px-3 py-2 text-sm">' + escapeHtml(detail.account) + '<br><span class="text-xs text-gray-400">' + escapeHtml(detail.holder) + '</span></td>' +
            '<td class="px-3 py-2 text-sm">' + escapeHtml(detail.code) + '<br><span class="text-xs text-gray-400">' + escapeHtml(detail.name) + '</span></td>' +
            '<td class="px-3 py-2 text-sm whitespace-nowrap">' + escapeHtml(detail.currency) + '</td>' +
            '<td class="px-3 py-2 text-sm whitespace-nowrap">' + escapeHtml(detail.event_type) + '</td>' +
            '<td class="px-3 py-2 text-sm text-right font-mono">' + (detail.quantity === null ? '--' : Number(detail.quantity).toLocaleString()) + '</td>' +
            '<td class="px-3 py-2 text-sm text-right font-mono">' + formatTaxMoney(detail.amount, detail.currency) + '</td>' +
            '<td class="px-3 py-2 text-sm text-right font-mono">' + (detail.average_cost === null ? '--' : Number(detail.average_cost).toLocaleString(undefined, { maximumFractionDigits: 6 })) + '</td>' +
            '<td class="px-3 py-2 text-sm text-right font-mono">' + status + '</td></tr>';
    });
    if (details.length === 0) {
        html += '<tr><td colspan="9" class="px-4 py-8 text-center text-gray-400">无计税明细</td></tr>';
    }
    html += '</tbody></table></div></section>';
    contentEl.innerHTML = html;
}
```

- [ ] **Step 6: 运行前端静态测试**

Run: `backend/venv/bin/python -m pytest tests/test_tax_reports.py::TestTaxStatisticsFrontend -q`

Expected: 2 passed。

### Task 5: 回归验证与静态构建

**Files:**
- Modify (generated): `frontend/static/css/tailwind.css`
- Verify: all files above

- [ ] **Step 1: 构建 Tailwind 静态 CSS**

Run: `npm run build:css`

Expected: Tailwind CLI completes successfully and writes `frontend/static/css/tailwind.css`。

- [ ] **Step 2: 检查 Python 语法与导入**

Run: `backend/venv/bin/python -m py_compile backend/models/schemas.py backend/routes/tax_reports.py backend/main.py`

Expected: exit code 0, no output。

Run: `cd backend && venv/bin/python -c "import main; from routes.tax_reports import calculate_tax_statistics; print('imports ok')"`

Expected: `imports ok`。

- [ ] **Step 3: 检查 analytics 内联 JavaScript 语法**

Run:

```bash
backend/venv/bin/python - <<'PY'
import re
from pathlib import Path
html = Path("frontend/analytics.html").read_text(encoding="utf-8")
inline_scripts = re.findall(r"<script(?:\s[^>]*)?>(.*?)</script>", html, flags=re.S)
Path("/tmp/household-assets-analytics-inline.js").write_text("\n".join(inline_scripts), encoding="utf-8")
PY
node --check /tmp/household-assets-analytics-inline.js
```

Expected: exit code 0, no syntax errors。

- [ ] **Step 4: 运行新功能测试和完整测试套件**

Run: `backend/venv/bin/python -m pytest tests/test_tax_reports.py -q`

Expected: all tax report tests pass。

Run: `backend/venv/bin/python -m pytest tests -q`

Expected: all project tests pass；若存在与本功能无关的既有失败，记录具体测试名和错误，不掩盖结果。

- [ ] **Step 5: 检查差异质量**

Run: `git diff --check`

Expected: exit code 0, no whitespace errors。

Run: `git status --short`

Expected: only the design/plan, backend route/model/registration, tests, analytics HTML, and generated Tailwind CSS are modified or added。

- [ ] **Step 6: 对照验收清单人工静态核对**

确认：

- 标签顺序为“周期收益”后紧跟“纳税统计”。
- 只查询非人民币交易，但币种名称动态展示，不硬编码仅美元/港币。
- 历史买入会参与目标年度卖出的平均成本。
- `清仓次数` 不同的交易绝不跨周期计算。
- 当前卖出记录不进入自身平均成本。
- 币种汇总先净额相抵再乘 20%，净亏损显示“无需缴税”。
- 账户小计和交易/分红明细都可核对。
- 无效卖出不进入税额且页面明确警告。
- 未启动 Uvicorn 或任何后台服务。
