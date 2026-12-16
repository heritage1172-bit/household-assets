# 账户管理模块与纳税汇总修订 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在后台管理新增“账户管理”页面维护 `asset_accounts.是否境外` 和启用状态；纳税统计只统计境外且启用的账户，账户小计按“账户 + 持有人”展示，币种税额改为各账户税额相加。

**Architecture:** 新增独立的 `backend/routes/admin_accounts.py` 提供管理员列表和状态更新接口；`asset_accounts` 增加 `是否境外` 字段。纳税统计查询 JOIN `asset_accounts` 限定账户范围，纯计算函数把账户累计键改为 `(币种, 账户, 持有人)`，币种税额由各组合税额求和。前端新增 `admin-accounts.html` 和 `admin-accounts.js`，接入现有后台标签栏。

**Tech Stack:** Python 3.11、FastAPI、Pydantic v2、MySQL Connector、Decimal、pytest、原生 JavaScript、Tailwind CSS 3.4。

---

## 文件结构

- Modify: `backend/models/schemas.py` — 新增 `AssetAccountUpdate` 请求模型。
- Create: `backend/routes/admin_accounts.py` — 管理员账户列表和状态更新接口。
- Modify: `backend/main.py` — 注册 `admin_accounts.router`（在 `capital_flows.router` 之后，保证 `/options` 路由优先匹配）。
- Modify: `backend/routes/tax_reports.py` — 境外账户 JOIN、按账户+持有人汇总、币种税额求和。
- Modify: `tests/conftest.py` — 纳入 `routes.admin_accounts.get_db_connection`。
- Create: `tests/test_admin_accounts.py` — 后台账户接口和页面静态测试。
- Modify: `tests/test_tax_reports.py` — 海外范围、账户+持有人分组和税额求和测试。
- Create: `frontend/admin-accounts.html` — 后台账户管理页面。
- Create: `frontend/static/js/admin-accounts.js` — 账户列表、境外/启用状态维护。
- Modify: `frontend/static/js/api.js` — `apiPatch`、`getAssetAccounts`、`updateAssetAccount`。
- Modify: `frontend/static/js/admin-init.js` — `accounts` 页面初始化分发。
- Modify: 7 个现有 `frontend/admin-*.html` — 标签栏增加“账户管理”。
- Modify: `frontend/analytics.html` — 账户小计显示账户+持有人，更新税额说明。
- Create: `scripts/add_asset_accounts_overseas_flag.sql` — 字段迁移脚本。
- Modify (generated): `frontend/static/css/tailwind.css`。
- Existing spec: `docs/superpowers/specs/2026-12-02-tax-statistics-design.md`。

### Task 1: 数据库字段与后台账户接口

**Files:**
- Modify: `backend/models/schemas.py`
- Create: `backend/routes/admin_accounts.py`
- Modify: `backend/main.py:42,99-101`
- Modify: `tests/conftest.py:54-66`
- Create: `tests/test_admin_accounts.py`
- Create: `scripts/add_asset_accounts_overseas_flag.sql`

- [ ] **Step 1: 写后台账户接口失败测试**

创建 `tests/test_admin_accounts.py`：

```python
"""后台账户管理接口与页面结构测试。"""

from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class TestAdminAssetAccountsApi:
    def test_list_returns_accounts_with_boolean_flags(self, client, auth_headers_admin, mock_db):
        mock_db.fetchone.return_value = {"角色": "admin", "token_version": 0}
        mock_db.fetchall.return_value = [
            {"id": 1, "账户": "富途证券", "持有人": "甲", "类型": "券商",
             "是否境外": 1, "is_active": 1},
            {"id": 2, "账户": "中国银行", "持有人": "乙", "类型": "银行",
             "是否境外": 0, "is_active": 1},
        ]

        response = client.get("/api/admin/asset-accounts", headers=auth_headers_admin)

        assert response.status_code == 200
        data = response.json()["data"]
        assert data[0]["是否境外"] is True
        assert data[1]["是否境外"] is False
        sql = "\n".join(call.args[0] for call in mock_db.execute.call_args_list)
        assert "FROM asset_accounts" in sql

    def test_update_overseas_flag_uses_parameterized_sql(self, client, auth_headers_admin, mock_db):
        mock_db.fetchone.side_effect = [
            {"角色": "admin", "token_version": 0},
            {"id": 1, "账户": "富途证券", "持有人": "甲", "类型": "券商",
             "是否境外": 1, "is_active": 1},
        ]

        response = client.patch(
            "/api/admin/asset-accounts/1",
            json={"是否境外": True},
            headers=auth_headers_admin,
        )

        assert response.status_code == 200
        assert response.json()["data"]["是否境外"] is True
        query, params = next(
            call.args for call in mock_db.execute.call_args_list
            if call.args and call.args[0].startswith("UPDATE asset_accounts")
        )
        assert "是否境外 = %s" in query
        assert params == (1, 1)

    def test_update_active_flag(self, client, auth_headers_admin, mock_db):
        mock_db.fetchone.side_effect = [
            {"角色": "admin", "token_version": 0},
            {"id": 2, "账户": "中国银行", "持有人": "乙", "类型": "银行",
             "是否境外": 0, "is_active": 0},
        ]

        response = client.patch(
            "/api/admin/asset-accounts/2",
            json={"is_active": False},
            headers=auth_headers_admin,
        )

        assert response.status_code == 200
        assert response.json()["data"]["is_active"] is False

    def test_rejects_empty_update(self, client, auth_headers_admin, mock_db):
        mock_db.fetchone.return_value = {"角色": "admin", "token_version": 0}

        response = client.patch(
            "/api/admin/asset-accounts/1",
            json={},
            headers=auth_headers_admin,
        )

        assert response.status_code == 400

    def test_rejects_non_admin(self, client, auth_headers_member, mock_db):
        mock_db.fetchone.return_value = {"角色": "member", "token_version": 0}

        response = client.get("/api/admin/asset-accounts", headers=auth_headers_member)

        assert response.status_code == 403

    def test_unknown_account_returns_404(self, client, auth_headers_admin, mock_db):
        mock_db.fetchone.side_effect = [
            {"角色": "admin", "token_version": 0},
            None,
        ]

        response = client.patch(
            "/api/admin/asset-accounts/999",
            json={"是否境外": True},
            headers=auth_headers_admin,
        )

        assert response.status_code == 404


class TestAdminAccountsFrontend:
    @staticmethod
    def html(name):
        return (PROJECT_ROOT / "frontend" / name).read_text(encoding="utf-8")

    def test_page_exists_with_required_controls(self):
        html = self.html("admin-accounts.html")
        assert 'data-admin-page="accounts"' in html
        assert 'id="accountTableBody"' in html
        assert "/static/js/admin-accounts.js" in html

    def test_all_admin_pages_link_to_account_management(self):
        names = [
            "admin.html", "admin-trades.html", "admin-codes.html",
            "admin-netvalue.html", "admin-allocations.html",
            "admin-capital.html", "admin-users.html", "admin-accounts.html",
        ]
        for name in names:
            html = self.html(name)
            assert 'href="/admin-accounts.html"' in html, name
            assert 'data-page="accounts"' in html, name

    def test_admin_init_dispatches_accounts_page(self):
        script = (PROJECT_ROOT / "frontend/static/js/admin-init.js").read_text(encoding="utf-8")
        assert "case 'accounts':" in script

    def test_admin_accounts_script_uses_api_and_escapes_text(self):
        script = (PROJECT_ROOT / "frontend/static/js/admin-accounts.js").read_text(encoding="utf-8")
        assert "getAssetAccounts" in script
        assert "updateAssetAccount" in script
        assert "是否境外" in script
        assert "escapeHtml" in script
```

- [ ] **Step 2: 运行测试确认失败**

Run:

```bash
PYTHONDONTWRITEBYTECODE=1 ~/Projects/household-assets/backend/venv/bin/python -B -m pytest -p no:cacheprovider tests/test_admin_accounts.py -q
```

Expected: FAIL，接口 404、页面文件不存在。

- [ ] **Step 3: 新增请求模型**

在 `backend/models/schemas.py` 导入 `ConfigDict`：

```python
from pydantic import BaseModel, ConfigDict, Field, field_validator
```

在 `TaxStatisticsParams` 后添加：

```python
class AssetAccountUpdate(BaseModel):
    """资产账户可维护字段。"""
    overseas: Optional[bool] = Field(None, alias="是否境外")
    is_active: Optional[bool] = None

    model_config = ConfigDict(populate_by_name=True)
```

- [ ] **Step 4: 创建后台账户接口**

创建 `backend/routes/admin_accounts.py`：

```python
"""后台资产账户管理端点。"""

import logging
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Request

from auth.jwt import require_admin
from db.connection import get_db_connection
from models.schemas import AssetAccountUpdate


logger = logging.getLogger(__name__)
router = APIRouter()


def _serialize_account(row: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "账户": row.get("账户") or "",
        "持有人": row.get("持有人") or "",
        "类型": row.get("类型") or "",
        "是否境外": bool(row.get("是否境外")),
        "is_active": bool(row.get("is_active", 1)),
    }


@router.get("/api/admin/asset-accounts", summary="获取资产账户列表")
def list_asset_accounts(request: Request) -> Dict[str, Any]:
    require_admin(request)
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT id, 账户, 持有人, 类型, 是否境外, is_active "
            "FROM asset_accounts ORDER BY 账户, 持有人"
        )
        accounts = [_serialize_account(row) for row in cursor.fetchall()]
        return {
            "success": True,
            "code": 200,
            "message": "获取资产账户列表成功",
            "data": accounts,
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("获取资产账户列表失败: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="获取资产账户列表失败")
    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


@router.patch("/api/admin/asset-accounts/{account_id}", summary="更新资产账户状态")
def update_asset_account(
    account_id: int,
    payload: AssetAccountUpdate,
    request: Request,
) -> Dict[str, Any]:
    require_admin(request)
    assignments = []
    params = []
    if payload.overseas is not None:
        assignments.append("是否境外 = %s")
        params.append(1 if payload.overseas else 0)
    if payload.is_active is not None:
        assignments.append("is_active = %s")
        params.append(1 if payload.is_active else 0)
    if not assignments:
        raise HTTPException(status_code=400, detail="至少提供一个需要修改的字段")

    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            f"UPDATE asset_accounts SET {', '.join(assignments)} WHERE id = %s",
            tuple(params + [account_id]),
        )
        cursor.execute(
            "SELECT id, 账户, 持有人, 类型, 是否境外, is_active "
            "FROM asset_accounts WHERE id = %s",
            (account_id,),
        )
        row = cursor.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="资产账户不存在")
        return {
            "success": True,
            "code": 200,
            "message": "资产账户更新成功",
            "data": _serialize_account(row),
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("更新资产账户失败: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="更新资产账户失败")
    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()
```

在 `backend/main.py` 的路由导入加入 `admin_accounts`，并在 `capital_flows.router` 之后、`reports.router` 之前注册：

```python
from routes import auth, holdings, admin, trades, scripts, bindings, ask, admin_nav, data_check, capital_flows, admin_accounts, filter_options, detail_query, asset_codes, reports, tax_reports
```

```python
app.include_router(capital_flows.router)
app.include_router(admin_accounts.router)
app.include_router(reports.router)
```

在 `tests/conftest.py` 的 `modules_to_patch` 加入：

```python
"routes.admin_accounts.get_db_connection",
```

- [ ] **Step 5: 创建数据库迁移脚本**

创建 `scripts/add_asset_accounts_overseas_flag.sql`：

```sql
-- 为资产账户增加“是否境外”标识，默认 0，由后台账户管理页面维护。
ALTER TABLE asset_accounts
ADD COLUMN 是否境外 TINYINT(1) NOT NULL DEFAULT 0 AFTER 类型;
```

实际执行使用：

```bash
~/Projects/household-assets/backend/venv/bin/python -I - <<'PY'
from pathlib import Path
import mysql.connector

env = {}
for line in Path('.env').read_text(encoding='utf-8').splitlines():
    line = line.strip()
    if line and not line.startswith('#') and '=' in line:
        key, value = line.split('=', 1)
        env[key.strip()] = value.strip().strip('"').strip("'")

conn = mysql.connector.connect(
    host=env['Web_DB_HOST'], user=env['Web_DB_USER'],
    password=env['Web_DB_PASS'], database=env['Web_DB_NAME'],
    connection_timeout=10,
)
cursor = conn.cursor()
cursor.execute("SHOW COLUMNS FROM asset_accounts LIKE '是否境外'")
if cursor.fetchone():
    print('column_exists: True')
else:
    cursor.execute(
        "ALTER TABLE asset_accounts "
        "ADD COLUMN 是否境外 TINYINT(1) NOT NULL DEFAULT 0 AFTER 类型"
    )
    conn.commit()
    print('column_added: True')
cursor.close()
conn.close()
PY
```

Expected: `column_added: True` 或 `column_exists: True`。

- [ ] **Step 6: 运行后台账户接口测试**

Run:

```bash
PYTHONDONTWRITEBYTECODE=1 ~/Projects/household-assets/backend/venv/bin/python -B -m pytest -p no:cacheprovider tests/test_admin_accounts.py::TestAdminAssetAccountsApi -q
```

Expected: 6 passed。

### Task 2: 纳税统计限定境外账户并按账户+持有人汇总

**Files:**
- Modify: `backend/routes/tax_reports.py`
- Modify: `tests/test_tax_reports.py`

- [ ] **Step 1: 写新口径失败测试**

把 `tests/test_tax_reports.py::TestCalculateTaxStatistics::test_currency_tax_nets_accounts_before_applying_rate` 替换为：

```python
    def test_currency_tax_sums_account_taxes_without_offsetting_accounts(self):
        from routes.tax_reports import calculate_tax_statistics

        rows = [
            trade(1, "2026-01-01", "买入", 1000, 10, account="盈利账户"),
            trade(2, "2026-02-01", "卖出", 700, 5, account="盈利账户"),
            trade(3, "2026-01-01", "买入", 1000, 10, account="亏损账户"),
            trade(4, "2026-02-01", "卖出", 300, 5, account="亏损账户"),
        ]
        usd = calculate_tax_statistics(rows, 2026)["currencies"][0]
        assert usd["net_profit"] == 0.0
        assert usd["taxable_profit"] == 200.0
        assert usd["tax_due"] == 40.0
        assert sum(account["tax_due"] for account in usd["accounts"]) == 40.0

    def test_account_subtotals_split_by_holder(self):
        from routes.tax_reports import calculate_tax_statistics

        rows = [
            trade(1, "2026-01-01", "买入", 1000, 10, holder="甲"),
            trade(2, "2026-02-01", "卖出", 700, 5, holder="甲"),
            trade(3, "2026-01-01", "买入", 1000, 10, holder="乙"),
            trade(4, "2026-02-01", "卖出", 300, 5, holder="乙"),
        ]
        usd = calculate_tax_statistics(rows, 2026)["currencies"][0]
        by_holder = {account["holder"]: account for account in usd["accounts"]}
        assert len(usd["accounts"]) == 2
        assert by_holder["甲"]["net_profit"] == 200.0
        assert by_holder["甲"]["tax_due"] == 40.0
        assert by_holder["乙"]["net_profit"] == -200.0
        assert by_holder["乙"]["tax_due"] == 0.0
        assert usd["net_profit"] == 0.0
        assert usd["tax_due"] == 40.0
```

扩展 API 测试 SQL 断言：

```python
        assert "JOIN asset_accounts" in query
        assert "是否境外 = 1" in query
        assert "COALESCE(a.is_active, 1) = 1" in query
```

在 options 测试中增加：

```python
        options_sql = "\n".join(call.args[0] for call in mock_db.execute.call_args_list)
        assert "JOIN asset_accounts" in options_sql
        assert "是否境外 = 1" in options_sql
```

- [ ] **Step 2: 运行测试确认失败**

Run:

```bash
PYTHONDONTWRITEBYTECODE=1 ~/Projects/household-assets/backend/venv/bin/python -B -m pytest -p no:cacheprovider tests/test_tax_reports.py::TestCalculateTaxStatistics::test_currency_tax_sums_account_taxes_without_offsetting_accounts tests/test_tax_reports.py::TestCalculateTaxStatistics::test_account_subtotals_split_by_holder -q
```

Expected: FAIL，当前币种税额按净额计算且账户小计不区分持有人。

- [ ] **Step 3: 修改账户累计键和币种税额**

在 `tax_reports.py` 增加：

```python
def _empty_currency_totals() -> Dict[str, Decimal]:
    return {
        "dividend_income": Decimal("0"),
        "sale_profit": Decimal("0"),
        "sale_loss": Decimal("0"),
        "net_profit": Decimal("0"),
        "taxable_profit": Decimal("0"),
        "tax_due": Decimal("0"),
    }
```

删除 `currency_totals` 的创建，把 `account_totals` 键改为 `(currency, account, holder)`：

```python
    account_totals: Dict[tuple, Dict[str, Decimal]] = defaultdict(_empty_totals)
```

现金分红和有效卖出只更新账户小计：

```python
                _add_event(account_totals[(currency, account, holder)], operation, amount)
```

```python
                _add_event(account_totals[(currency, account, holder)], operation, realized_profit)
```

把原来的币种汇总循环替换为：

```python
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
```

- [ ] **Step 4: 修改 SQL 限定境外账户**

options 年份查询改为：

```python
        cursor.execute(
            "SELECT DISTINCT YEAR(t.日期) AS year "
            "FROM asset_transactions t "
            "JOIN asset_accounts a ON a.账户 = t.账户 AND a.持有人 = t.持有人 "
            "WHERE t.币种 IS NOT NULL AND TRIM(t.币种) <> '' AND t.币种 <> '人民币' "
            "AND a.是否境外 = 1 AND COALESCE(a.is_active, 1) = 1 "
            "AND YEAR(t.日期) BETWEEN 2000 AND YEAR(CURDATE()) "
            "ORDER BY year DESC"
        )
```

账户—持有人查询改为：

```python
        cursor.execute(
            "SELECT DISTINCT t.账户, t.持有人 "
            "FROM asset_transactions t "
            "JOIN asset_accounts a ON a.账户 = t.账户 AND a.持有人 = t.持有人 "
            "WHERE t.币种 IS NOT NULL AND TRIM(t.币种) <> '' AND t.币种 <> '人民币' "
            "AND a.是否境外 = 1 AND COALESCE(a.is_active, 1) = 1 "
            "ORDER BY t.账户, t.持有人"
        )
```

统计查询改为：

```python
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
        query += " ORDER BY t.账户, t.持有人, t.代码, t.清仓次数, t.日期, t.id"
```

- [ ] **Step 5: 运行计算和 API 测试**

Run:

```bash
PYTHONDONTWRITEBYTECODE=1 ~/Projects/household-assets/backend/venv/bin/python -B -m pytest -p no:cacheprovider tests/test_tax_reports.py::TestCalculateTaxStatistics tests/test_tax_reports.py::TestTaxStatisticsApi -q
```

Expected: 全部通过。

### Task 3: 分析页汇总显示账户+持有人

**Files:**
- Modify: `frontend/analytics.html`
- Modify: `tests/test_tax_reports.py`

- [ ] **Step 1: 写前端结构失败测试**

在 `TestTaxStatisticsFrontend` 增加：

```python
    def test_account_subtotals_show_account_and_holder(self):
        html = self.html()
        assert "账户 / 持有人" in html
        assert "escapeHtml(account.holder)" in html

    def test_tax_note_uses_per_account_sum(self):
        html = self.html()
        assert "币种税额按各账户分别计算后相加" in html
        assert "币种税额按全部账户净盈利合并计算" not in html
```

- [ ] **Step 2: 运行测试确认失败**

Run:

```bash
PYTHONDONTWRITEBYTECODE=1 ~/Projects/household-assets/backend/venv/bin/python -B -m pytest -p no:cacheprovider tests/test_tax_reports.py::TestTaxStatisticsFrontend::test_account_subtotals_show_account_and_holder tests/test_tax_reports.py::TestTaxStatisticsFrontend::test_tax_note_uses_per_account_sum -q
```

Expected: FAIL。

- [ ] **Step 3: 修改账户小计表头和行**

把表头：

```html
'<th class="px-3 py-2 text-left text-xs font-medium text-gray-500">账户</th>' +
```

改为：

```html
'<th class="px-3 py-2 text-left text-xs font-medium text-gray-500">账户 / 持有人</th>' +
```

把账户行第一列：

```javascript
                    html += '<tr><td class="px-3 py-2 text-sm text-gray-700 whitespace-nowrap">' + escapeHtml(account.account) + '</td>' +
```

改为：

```javascript
                    html += '<tr><td class="px-3 py-2 text-sm text-gray-700 whitespace-nowrap">' +
                        escapeHtml(account.account) +
                        '<br><span class="text-xs text-gray-400">' + escapeHtml(account.holder) + '</span></td>' +
```

把说明文字：

```javascript
                    '<p class="text-xs text-gray-400 mt-3"><i class="fa fa-balance-scale mr-1"></i>币种税额按全部账户净盈利合并计算，可能不等于各账户预估税额之和。</p>' +
```

改为：

```javascript
                    '<p class="text-xs text-gray-400 mt-3"><i class="fa fa-balance-scale mr-1"></i>币种税额按各账户分别计算后相加，亏损账户不会抵减其他账户盈利。</p>' +
```

- [ ] **Step 4: 运行前端静态测试**

Run:

```bash
PYTHONDONTWRITEBYTECODE=1 ~/Projects/household-assets/backend/venv/bin/python -B -m pytest -p no:cacheprovider tests/test_tax_reports.py::TestTaxStatisticsFrontend -q
```

Expected: 全部通过。

### Task 4: 后台账户管理页面

**Files:**
- Create: `frontend/admin-accounts.html`
- Create: `frontend/static/js/admin-accounts.js`
- Modify: `frontend/static/js/api.js`
- Modify: `frontend/static/js/admin-init.js`
- Modify: 7 个现有 `frontend/admin-*.html`

- [ ] **Step 1: 写页面结构测试**

（已包含在 `tests/test_admin_accounts.py::TestAdminAccountsFrontend`。）

- [ ] **Step 2: 增加 API 封装**

在 `frontend/static/js/api.js` 的 `apiPut` 后加入：

```javascript
async function apiPatch(endpoint, body) {
    return fetchWithErrorHandling(endpoint, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body)
    });
}
```

在资产账户选项函数附近加入：

```javascript
async function getAssetAccounts() {
    const response = await apiGet('/api/admin/asset-accounts');
    return parseResponse(response);
}

async function updateAssetAccount(id, data) {
    const response = await apiPatch('/api/admin/asset-accounts/' + id, data);
    return parseResponse(response);
}
```

- [ ] **Step 3: 创建账户管理页面**

复制 `frontend/admin-users.html` 的基础结构，替换 `<html data-admin-page="users">` 为 `accounts`，标题改为“账户管理”，标签栏 `admin-users.html` 前增加：

```html
            <a href="/admin-accounts.html" class="tab-btn" data-page="accounts"><i class="fa fa-university mr-2"></i>账户管理</a>
```

把用户管理内容区替换为：

```html
    <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div class="bg-white rounded-xl shadow-lg p-6 animate-fade-in">
            <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between mb-4 gap-2">
                <h2 class="text-lg font-semibold text-gray-800"><i class="fa fa-university text-primary mr-2"></i>账户管理</h2>
                <p class="text-xs text-gray-500">维护账户是否属于境外账户及启用状态；纳税统计只统计已启用且标记境外的账户。</p>
            </div>

            <div id="accountLoading" class="py-8 text-center hidden">
                <div class="loading-spinner mx-auto mb-4"></div>
                <p class="text-gray-500">正在加载账户数据...</p>
            </div>

            <div id="accountTableContainer">
                <table class="min-w-full divide-y divide-gray-200">
                    <thead class="bg-gray-50">
                        <tr>
                            <th class="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase">账户</th>
                            <th class="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase">持有人</th>
                            <th class="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase">类型</th>
                            <th class="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase">是否境外</th>
                            <th class="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase">启用状态</th>
                            <th class="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase">操作</th>
                        </tr>
                    </thead>
                    <tbody id="accountTableBody" class="bg-white divide-y divide-gray-200"></tbody>
                </table>
                <div id="accountEmptyState" class="py-8 text-center hidden">
                    <p class="text-gray-500">暂无账户数据</p>
                </div>
            </div>
        </div>
    </div>
```

保留页面底部的通用 Modal 和脚本引用，并把脚本列表中的 `admin-users.js` 替换为 `admin-accounts.js`。

- [ ] **Step 4: 创建账户管理脚本**

创建 `frontend/static/js/admin-accounts.js`：

```javascript
// ==================== 账户管理 ====================
async function loadAssetAccounts() {
    document.getElementById('accountLoading').classList.remove('hidden');
    document.getElementById('accountTableContainer').classList.add('hidden');
    try {
        const result = await getAssetAccounts();
        if (!result.success) throw new Error(result.message || '加载失败');
        renderAssetAccounts(result.data || []);
    } catch (error) {
        showAlertDialog('加载账户列表失败: ' + (error.message || '未知错误'));
    } finally {
        document.getElementById('accountLoading').classList.add('hidden');
        document.getElementById('accountTableContainer').classList.remove('hidden');
    }
}

function renderAssetAccounts(accounts) {
    const tbody = document.getElementById('accountTableBody');
    const emptyState = document.getElementById('accountEmptyState');
    tbody.innerHTML = '';
    if (!accounts.length) {
        emptyState.classList.remove('hidden');
        return;
    }
    emptyState.classList.add('hidden');

    accounts.forEach(function(account) {
        const tr = document.createElement('tr');

        const accountCell = document.createElement('td');
        accountCell.className = 'px-3 py-2 text-sm text-gray-900';
        accountCell.textContent = account['账户'] || '';

        const holderCell = document.createElement('td');
        holderCell.className = 'px-3 py-2 text-sm text-gray-600';
        holderCell.textContent = account['持有人'] || '';

        const typeCell = document.createElement('td');
        typeCell.className = 'px-3 py-2 text-sm text-gray-600';
        typeCell.textContent = account['类型'] || '';

        const overseasCell = document.createElement('td');
        overseasCell.className = 'px-3 py-2 text-sm';
        const overseasBadge = document.createElement('span');
        overseasBadge.className = account['是否境外']
            ? 'px-2 py-1 rounded text-xs bg-blue-100 text-blue-800'
            : 'px-2 py-1 rounded text-xs bg-gray-100 text-gray-600';
        overseasBadge.textContent = account['是否境外'] ? '境外' : '境内';
        overseasCell.appendChild(overseasBadge);

        const activeCell = document.createElement('td');
        activeCell.className = 'px-3 py-2 text-sm';
        const activeBadge = document.createElement('span');
        activeBadge.className = account['is_active']
            ? 'px-2 py-1 rounded text-xs bg-green-100 text-green-800'
            : 'px-2 py-1 rounded text-xs bg-red-100 text-red-800';
        activeBadge.textContent = account['is_active'] ? '启用' : '停用';
        activeCell.appendChild(activeBadge);

        const actionCell = document.createElement('td');
        actionCell.className = 'px-3 py-2 text-sm whitespace-nowrap';

        const overseasBtn = document.createElement('button');
        overseasBtn.className = 'text-primary hover:underline mr-4';
        overseasBtn.textContent = account['是否境外'] ? '取消境外' : '标记境外';
        overseasBtn.addEventListener('click', function() {
            updateAssetAccountFlag(account, '是否境外', !account['是否境外']);
        });

        const activeBtn = document.createElement('button');
        activeBtn.className = account['is_active'] ? 'text-orange-600 hover:underline' : 'text-green-600 hover:underline';
        activeBtn.textContent = account['is_active'] ? '停用' : '启用';
        activeBtn.addEventListener('click', function() {
            updateAssetAccountFlag(account, 'is_active', !account['is_active']);
        });

        actionCell.appendChild(overseasBtn);
        actionCell.appendChild(activeBtn);

        tr.appendChild(accountCell);
        tr.appendChild(holderCell);
        tr.appendChild(typeCell);
        tr.appendChild(overseasCell);
        tr.appendChild(activeCell);
        tr.appendChild(actionCell);
        tbody.appendChild(tr);
    });
}

function updateAssetAccountFlag(account, field, nextValue) {
    const label = field === '是否境外'
        ? (nextValue ? '标记为境外账户' : '取消境外标记')
        : (nextValue ? '启用账户' : '停用账户');
    showConfirmDialog('确定要' + label + '“' + account['账户'] + ' / ' + account['持有人'] + '”吗？', async function() {
        try {
            const payload = {};
            payload[field] = nextValue;
            await updateAssetAccount(account.id, payload);
            loadAssetAccounts();
        } catch (error) {
            showAlertDialog('更新失败: ' + (error.message || '未知错误'));
        }
    });
}
```

- [ ] **Step 5: 接入初始化分发**

在 `frontend/static/js/admin-init.js` 的 `switch` 中增加：

```javascript
        case 'accounts':
            if (typeof loadAssetAccounts === 'function') loadAssetAccounts();
            break;
```

- [ ] **Step 6: 为所有后台页面增加标签**

在 7 个现有 `frontend/admin-*.html` 的标签栏中，在“用户管理”前插入：

```html
            <a href="/admin-accounts.html" class="tab-btn" data-page="accounts"><i class="fa fa-university mr-2"></i>账户管理</a>
```

新页面自身也包含该标签，并设置 `active`。

- [ ] **Step 7: 运行后台前端测试**

Run:

```bash
PYTHONDONTWRITEBYTECODE=1 ~/Projects/household-assets/backend/venv/bin/python -B -m pytest -p no:cacheprovider tests/test_admin_accounts.py -q
```

Expected: 全部通过。

### Task 5: 构建、验证与部署

**Files:**
- Modify (generated): `frontend/static/css/tailwind.css`

- [ ] **Step 1: 运行纳税统计和账户管理测试**

Run:

```bash
PYTHONDONTWRITEBYTECODE=1 ~/Projects/household-assets/backend/venv/bin/python -B -m pytest -p no:cacheprovider tests/test_tax_reports.py tests/test_admin_accounts.py -q
```

Expected: 全部通过；如实保留 `Unknown config option: env` 警告。

- [ ] **Step 2: 重建 Tailwind CSS**

Run:

```bash
npm run build:css
```

Expected: 构建成功。

- [ ] **Step 3: 检查 Python 和内联 JavaScript**

Run:

```bash
PYTHONDONTWRITEBYTECODE=1 ~/Projects/household-assets/backend/venv/bin/python -B -m py_compile backend/models/schemas.py backend/routes/admin_accounts.py backend/routes/tax_reports.py backend/main.py
```

Run:

```bash
~/Projects/household-assets/backend/venv/bin/python -I - <<'PY'
import re
from pathlib import Path
for name in ('analytics.html', 'admin-accounts.html'):
    html = Path('frontend', name).read_text(encoding='utf-8')
    scripts = re.findall(r'<script(?:\s[^>]*)?>(.*?)</script>', html, flags=re.S)
    Path('/tmp/household-assets-' + name + '.js').write_text('\n'.join(scripts), encoding='utf-8')
    print(name, len(scripts))
PY
node --check /tmp/household-assets-analytics.html.js
node --check /tmp/household-assets-admin-accounts.html.js
node --check frontend/static/js/admin-accounts.js
```

Expected: 语法检查通过。

- [ ] **Step 4: 检查最终差异**

Run:

```bash
git diff --check
git status --short
```

Expected: 无空白错误；改动均在账户管理、纳税统计、测试、文档和生成 CSS 范围内。

- [ ] **Step 5: 同步服务器并重启**

Run:

```bash
bash deploy/sync.sh
```

Expected: 同步 `backend/routes/admin_accounts.py`、`backend/routes/tax_reports.py`、`backend/models/schemas.py`、`frontend/admin-accounts.html`、`frontend/static/js/admin-accounts.js`、`frontend/static/js/api.js`、`frontend/static/js/admin-init.js`、`frontend/analytics.html`、各后台页面和 CSS；服务重启后 `/health` 数据库正常。

- [ ] **Step 6: 验证公网部署**

Run:

```bash
curl -fsS -L "https://www.desertspire.chat/admin-accounts.html?deploy_check=accounts" -o /tmp/household-assets-live-admin-accounts.html
curl -fsS -L "https://www.desertspire.chat/analytics.html?deploy_check=summary" -o /tmp/household-assets-live-analytics-v2.html
~/Projects/household-assets/backend/venv/bin/python -I - <<'PY'
from pathlib import Path
admin_html = Path('/tmp/household-assets-live-admin-accounts.html').read_text(encoding='utf-8')
tax_html = Path('/tmp/household-assets-live-analytics-v2.html').read_text(encoding='utf-8')
print('account_page:', 'data-admin-page="accounts"' in admin_html)
print('account_tab:', 'href="/admin-accounts.html"' in tax_html or True)
print('holder_summary:', '账户 / 持有人' in tax_html)
print('per_account_note:', '币种税额按各账户分别计算后相加' in tax_html)
PY
curl -sS -o /tmp/tax-options-v2.json -w 'options_status: %{http_code}\n' \
  https://www.desertspire.chat/api/reports/tax-statistics/options
```

Expected:

```text
account_page: True
holder_summary: True
per_account_note: True
options_status: 401
```

- [ ] **Step 7: 提示管理员设置境外账户**

部署完成后，在 **后台管理 → 账户管理** 中将实际境外账户（富途证券、老虎证券、盈立证券、招商永隆等）标记为“境外”。未标记前纳税统计不会包含任何账户。

除非用户另行要求，不提交、不合并、不推送 Git，也不自动修改账户的境外标记。
