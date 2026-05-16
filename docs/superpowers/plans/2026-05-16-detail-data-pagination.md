# Detail Data Pagination Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make `/api/detail-data` return one server-side sorted page of rows while returning aggregate statistics for the full filtered result set.

**Architecture:** Extend the existing detail filter request model with pagination and sort fields. Keep one shared WHERE builder, add backend aggregate helpers, and make the row query use whitelist-backed `ORDER BY`, `LIMIT`, and `OFFSET`. Update the vanilla dashboard to send pagination/sort state and render only the current page with pagination controls.

**Tech Stack:** FastAPI, Pydantic v2, mysql-connector cursor dictionaries, vanilla HTML/JavaScript, pytest static frontend checks.

---

## File Structure

- Modify `backend/models/schemas.py`: add validated pagination and sort fields to `DetailFilterParams`.
- Modify `backend/routes/investments.py`: add sort whitelist helpers, SQL aggregate helpers, pagination metadata, and paginated `/api/detail-data` query.
- Modify `tests/test_investments.py`: update existing detail tests and add coverage for pagination, aggregate statistics, local-currency grouped stats, and invalid sort input.
- Modify `frontend/dashboard.html`: add pagination controls, track detail page state, send pagination/sort params, and request server sorting on header clicks.
- Modify `tests/test_frontend_dashboard.py`: replace old current-page sort assertions with server-side pagination/sort assertions.

---

### Task 1: Backend Request Model Validation

**Files:**
- Modify: `backend/models/schemas.py:53-62`
- Test: `tests/test_investments.py`

- [ ] **Step 1: Add failing validation tests**

Add these tests to `class TestValidation` in `tests/test_investments.py`:

```python
    def test_detail_data_rejects_invalid_page(self, client, auth_headers_admin):
        """Detail data page must be at least 1."""
        resp = client.post(
            "/api/detail-data",
            json={"page": 0, "pageSize": 100},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 400
        data = resp.json()
        assert data["success"] is False

    def test_detail_data_rejects_invalid_page_size(self, client, auth_headers_admin):
        """Detail data page size is bounded to prevent large responses."""
        resp = client.post(
            "/api/detail-data",
            json={"page": 1, "pageSize": 501},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 400
        data = resp.json()
        assert data["success"] is False

    def test_detail_data_rejects_invalid_sort_direction(self, client, auth_headers_admin):
        """Detail data sort direction must be asc or desc."""
        resp = client.post(
            "/api/detail-data",
            json={"sortField": "日期", "sortDirection": "sideways"},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 400
        data = resp.json()
        assert data["success"] is False
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
backend/venv/bin/python -m pytest tests/test_investments.py::TestValidation::test_detail_data_rejects_invalid_page tests/test_investments.py::TestValidation::test_detail_data_rejects_invalid_page_size tests/test_investments.py::TestValidation::test_detail_data_rejects_invalid_sort_direction -v
```

Expected: at least the invalid page and page size cases fail because `DetailFilterParams` does not validate those fields yet.

- [ ] **Step 3: Implement model fields**

Replace `DetailFilterParams` in `backend/models/schemas.py` with:

```python
class DetailFilterParams(BaseModel):
    """明细查询筛选模型，用于历史快照明细和候选项联动"""
    account: Optional[str] = Field(None, max_length=100)
    holder: Optional[str] = Field(None, max_length=100)
    code: Optional[str] = Field(None, max_length=50)
    name: Optional[str] = Field(None, max_length=200)
    portfolioType: Optional[str] = Field(None, max_length=50)
    portfolioSubtype: Optional[str] = Field(None, max_length=50)
    currency: Optional[str] = Field(None, max_length=50)
    page: int = Field(1, ge=1)
    pageSize: int = Field(100, ge=1, le=500)
    sortField: str = Field("日期", max_length=50)
    sortDirection: str = Field("desc", pattern=r"^(asc|desc)$")
```

- [ ] **Step 4: Run validation tests**

Run:

```bash
backend/venv/bin/python -m pytest tests/test_investments.py::TestValidation::test_detail_data_rejects_invalid_page tests/test_investments.py::TestValidation::test_detail_data_rejects_invalid_page_size tests/test_investments.py::TestValidation::test_detail_data_rejects_invalid_sort_direction -v
```

Expected: all three tests pass.

- [ ] **Step 5: Commit**

Only commit if the user explicitly asked for commits. Otherwise skip this step and leave changes unstaged.

```bash
git add backend/models/schemas.py tests/test_investments.py
git commit -m "feat: validate detail query pagination"
```

---

### Task 2: Backend Pagination and Aggregate Statistics

**Files:**
- Modify: `backend/routes/investments.py:184-227`
- Modify: `backend/routes/investments.py:494-524`
- Test: `tests/test_investments.py:111-193`

- [ ] **Step 1: Replace detail data tests with pagination-aware tests**

Replace `test_detail_data_queries_rmb_snapshots_with_name_like_and_date_desc` with:

```python
    def test_detail_data_queries_rmb_page_with_sql_aggregates_and_sort(self, client, auth_headers_admin, mock_db):
        """Detail data returns one sorted page and aggregate stats for all matches."""
        mock_db.fetchone.return_value = {
            "total_records": 3,
            "total_amount": 6000.0,
            "total_return": 600.0,
            "daily_profit_sum": 60.0,
        }
        mock_db.fetchall.return_value = [
            {
                "日期": "2024-01-16",
                "账户": "富途证券",
                "持有人": "胡向方",
                "代码": "MU",
                "名称": "美光科技",
                "投资类型": "配置",
                "投资子类型": "股票",
                "清仓次数": 0,
                "计算金额(人民币)": 1000.0,
                "累计收益(人民币)": 100.0,
                "日收益(人民币)": 10.0,
                "年化收益率": 5.0,
                "币种": "人民币",
            }
        ]

        resp = client.post(
            "/api/detail-data",
            json={
                "name": "美光",
                "currency": "人民币",
                "page": 2,
                "pageSize": 1,
                "sortField": "日收益",
                "sortDirection": "asc",
            },
            headers=auth_headers_admin,
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"][0]["计算金额"] == 1000.0
        assert data["statistics"] == {
            "total_records": 3,
            "total_amount": 6000,
            "total_return": 600,
            "daily_profit_sum": 60,
            "daily_return_rate": 1.01,
            "total_income": 600,
            "currency_stats": {},
        }
        assert data["pagination"] == {
            "page": 2,
            "pageSize": 1,
            "totalRecords": 3,
            "totalPages": 3,
        }

        executed_sql = "\n".join(call.args[0] for call in mock_db.execute.call_args_list)
        row_query = mock_db.execute.call_args_list[-1].args[0]
        row_params = mock_db.execute.call_args_list[-1].args[1]
        assert "COUNT(*) AS total_records" in executed_sql
        assert "SUM(`计算金额(人民币)`) AS total_amount" in executed_sql
        assert "FROM daily_asset_snapshots_rmb WHERE 1=1" in executed_sql
        assert "名称 LIKE %s" in executed_sql
        assert "ORDER BY `日收益(人民币)` ASC" in row_query
        assert "LIMIT %s OFFSET %s" in row_query
        assert row_params[-2:] == (1, 1)
```

Replace `test_detail_data_local_currency_uses_local_snapshot_table` with:

```python
    def test_detail_data_local_currency_uses_local_snapshot_table_and_grouped_stats(self, client, auth_headers_admin, mock_db):
        """Local-currency detail data returns grouped currency stats from SQL aggregates."""
        mock_db.fetchone.return_value = {
            "total_records": 2,
            "total_amount": 300.0,
            "total_return": 30.0,
            "daily_profit_sum": 6.0,
        }
        mock_db.fetchall.side_effect = [
            [
                {
                    "币种": "美元",
                    "total_amount": 100.0,
                    "total_return": 12.0,
                    "daily_profit_sum": 2.0,
                },
                {
                    "币种": "港币",
                    "total_amount": 200.0,
                    "total_return": 18.0,
                    "daily_profit_sum": 4.0,
                },
            ],
            [
                {
                    "日期": "2024-01-16",
                    "账户": "富途证券",
                    "持有人": "胡向方",
                    "代码": "MU",
                    "名称": "美光科技",
                    "投资类型": "配置",
                    "投资子类型": "股票",
                    "清仓次数": 0,
                    "计算金额(本币)": 100.0,
                    "累计收益(本币)": 12.0,
                    "日收益(本币)": 2.0,
                    "年化收益率(本币)": 6.0,
                    "币种": "美元",
                }
            ],
        ]

        resp = client.post(
            "/api/detail-data",
            json={"code": "MU", "currency": "本币"},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"][0]["计算金额"] == 100.0
        assert data["statistics"]["total_records"] == 2
        assert data["statistics"]["currency_stats"]["美元"]["total_amount"] == 100
        assert data["statistics"]["currency_stats"]["港币"]["total_return"] == 18
        assert data["pagination"] == {
            "page": 1,
            "pageSize": 100,
            "totalRecords": 2,
            "totalPages": 1,
        }

        executed_sql = "\n".join(call.args[0] for call in mock_db.execute.call_args_list)
        row_query = mock_db.execute.call_args_list[-1].args[0]
        row_params = mock_db.execute.call_args_list[-1].args[1]
        assert "FROM daily_asset_snapshots WHERE 1=1" in executed_sql
        assert "FROM daily_asset_snapshots_rmb WHERE 1=1" not in executed_sql
        assert "GROUP BY 币种" in executed_sql
        assert "代码 = %s" in executed_sql
        assert "ORDER BY `日期` DESC" in row_query
        assert row_params[-2:] == (100, 0)
```

- [ ] **Step 2: Add invalid sort field test**

Add this test near the detail data tests in `tests/test_investments.py`:

```python
    def test_detail_data_invalid_sort_field_returns_400(self, client, auth_headers_admin, mock_db):
        """Detail data rejects unsupported sort fields before querying data."""
        resp = client.post(
            "/api/detail-data",
            json={"sortField": "不存在字段"},
            headers=auth_headers_admin,
        )

        assert resp.status_code == 400
        data = resp.json()
        assert data["success"] is False
        assert "不支持的排序字段" in data["message"]

        executed_sql = "\n".join(call.args[0] for call in mock_db.execute.call_args_list)
        assert "FROM daily_asset_snapshots" not in executed_sql
```

- [ ] **Step 3: Run tests to verify they fail**

Run:

```bash
backend/venv/bin/python -m pytest tests/test_investments.py::TestInvestments::test_detail_data_queries_rmb_page_with_sql_aggregates_and_sort tests/test_investments.py::TestInvestments::test_detail_data_local_currency_uses_local_snapshot_table_and_grouped_stats tests/test_investments.py::TestInvestments::test_detail_data_invalid_sort_field_returns_400 -v
```

Expected: tests fail because `/api/detail-data` still uses `fetchall()` without aggregate SQL, pagination, or sort whitelist.

- [ ] **Step 4: Add backend helper functions**

In `backend/routes/investments.py`, replace `calculate_detail_statistics` with these helpers:

```python
DETAIL_SORT_COLUMNS = {
    "日期": {"daily_asset_snapshots_rmb": "日期", "daily_asset_snapshots": "日期"},
    "账户": {"daily_asset_snapshots_rmb": "账户", "daily_asset_snapshots": "账户"},
    "持有人": {"daily_asset_snapshots_rmb": "持有人", "daily_asset_snapshots": "持有人"},
    "代码": {"daily_asset_snapshots_rmb": "代码", "daily_asset_snapshots": "代码"},
    "名称": {"daily_asset_snapshots_rmb": "名称", "daily_asset_snapshots": "名称"},
    "投资类型": {"daily_asset_snapshots_rmb": "投资类型", "daily_asset_snapshots": "投资类型"},
    "投资子类型": {"daily_asset_snapshots_rmb": "投资子类型", "daily_asset_snapshots": "投资子类型"},
    "清仓次数": {"daily_asset_snapshots_rmb": "清仓次数", "daily_asset_snapshots": "清仓次数"},
    "年化收益率": {"daily_asset_snapshots_rmb": "年化收益率", "daily_asset_snapshots": "年化收益率(本币)"},
    "累计收益": {"daily_asset_snapshots_rmb": "累计收益(人民币)", "daily_asset_snapshots": "累计收益(本币)"},
    "日收益": {"daily_asset_snapshots_rmb": "日收益(人民币)", "daily_asset_snapshots": "日收益(本币)"},
    "计算金额": {"daily_asset_snapshots_rmb": "计算金额(人民币)", "daily_asset_snapshots": "计算金额(本币)"},
    "币种": {"daily_asset_snapshots_rmb": "币种", "daily_asset_snapshots": "币种"},
}

DETAIL_AGGREGATE_COLUMNS = {
    "daily_asset_snapshots_rmb": {
        "amount": "计算金额(人民币)",
        "return": "累计收益(人民币)",
        "daily_profit": "日收益(人民币)",
    },
    "daily_asset_snapshots": {
        "amount": "计算金额(本币)",
        "return": "累计收益(本币)",
        "daily_profit": "日收益(本币)",
    },
}


def quote_identifier(identifier: str) -> str:
    return f"`{identifier.replace('`', '``')}`"


def get_detail_order_clause(params: DetailFilterParams, table_name: str) -> str:
    table_columns = DETAIL_SORT_COLUMNS.get(params.sortField)
    if not table_columns or table_name not in table_columns:
        raise HTTPException(status_code=400, detail=f"不支持的排序字段：{params.sortField}")

    direction = params.sortDirection.upper()
    column_name = table_columns[table_name]
    return f" ORDER BY {quote_identifier(column_name)} {direction}"


def empty_detail_statistics() -> dict:
    return {
        "total_records": 0,
        "total_amount": 0,
        "total_return": 0,
        "daily_profit_sum": 0,
        "daily_return_rate": 0.0,
        "total_income": 0,
        "currency_stats": {},
    }


def build_detail_statistics(total_row: Optional[dict], currency_stats: Optional[dict] = None) -> dict:
    total_records = int(safe_float(total_row.get("total_records") if total_row else 0))
    total_amount = safe_float(total_row.get("total_amount") if total_row else 0)
    total_return = safe_float(total_row.get("total_return") if total_row else 0)
    daily_profit_sum = safe_float(total_row.get("daily_profit_sum") if total_row else 0)

    daily_return_rate = 0.0
    if total_amount and (total_amount - daily_profit_sum) != 0:
        daily_return_rate = (daily_profit_sum / (total_amount - daily_profit_sum)) * 100

    return {
        "total_records": total_records,
        "total_amount": round(total_amount, 0),
        "total_return": round(total_return, 0),
        "daily_profit_sum": round(daily_profit_sum, 0),
        "daily_return_rate": round(daily_return_rate, 2),
        "total_income": round(total_return, 0),
        "currency_stats": currency_stats or {},
    }


def get_detail_statistics(cursor, table_name: str, where_sql: str, params: tuple) -> dict:
    columns = DETAIL_AGGREGATE_COLUMNS[table_name]
    query = (
        "SELECT COUNT(*) AS total_records, "
        f"COALESCE(SUM({quote_identifier(columns['amount'])}), 0) AS total_amount, "
        f"COALESCE(SUM({quote_identifier(columns['return'])}), 0) AS total_return, "
        f"COALESCE(SUM({quote_identifier(columns['daily_profit'])}), 0) AS daily_profit_sum "
        f"FROM {table_name} WHERE 1=1" + where_sql
    )
    cursor.execute(query, params)
    total_row = cursor.fetchone() or {}

    currency_stats = {}
    if table_name == "daily_asset_snapshots":
        grouped_query = (
            "SELECT 币种, "
            f"COALESCE(SUM({quote_identifier(columns['amount'])}), 0) AS total_amount, "
            f"COALESCE(SUM({quote_identifier(columns['return'])}), 0) AS total_return, "
            f"COALESCE(SUM({quote_identifier(columns['daily_profit'])}), 0) AS daily_profit_sum "
            f"FROM {table_name} WHERE 1=1" + where_sql + " GROUP BY 币种"
        )
        cursor.execute(grouped_query, params)
        for row in cursor.fetchall():
            stats = build_detail_statistics({
                "total_records": 0,
                "total_amount": row.get("total_amount"),
                "total_return": row.get("total_return"),
                "daily_profit_sum": row.get("daily_profit_sum"),
            })
            currency_stats[row.get("币种", "未知")] = {
                "total_amount": stats["total_amount"],
                "daily_profit": stats["daily_profit_sum"],
                "total_return": stats["total_return"],
                "total_income": stats["total_income"],
                "daily_return_rate": stats["daily_return_rate"],
            }

    return build_detail_statistics(total_row, currency_stats)
```

- [ ] **Step 5: Update `/api/detail-data` implementation**

Replace the body of `get_detail_data` in `backend/routes/investments.py` with:

```python
def get_detail_data(params: DetailFilterParams, request: Request) -> Dict[str, Any]:
    """查询历史快照明细，返回当前页数据和全量统计。"""
    conn = None
    try:
        username = get_current_username(request)
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        table_name = get_table_name(normalize_detail_currency(params.currency))
        filter_where, query_params = build_detail_filter_where(params)
        perm_where, perm_params = build_permission_where(username)
        where_sql = filter_where + perm_where
        all_params = tuple(query_params) + tuple(perm_params)
        order_clause = get_detail_order_clause(params, table_name)

        statistics = get_detail_statistics(cursor, table_name, where_sql, all_params)
        offset = (params.page - 1) * params.pageSize
        query = f"SELECT * FROM {table_name} WHERE 1=1" + where_sql + order_clause + " LIMIT %s OFFSET %s"

        cursor.execute(query, all_params + (params.pageSize, offset))
        data = cursor.fetchall()
        data = normalize_field_names(data, table_name)
        data = [
            {**item, "年化收益率": item.get("年化收益率") or 0}
            for item in data
        ]

        total_records = statistics["total_records"]
        total_pages = (total_records + params.pageSize - 1) // params.pageSize if total_records else 0
        return {
            "success": True,
            "code": 200,
            "message": f"查询成功，共{total_records}条记录",
            "data": data,
            "statistics": statistics,
            "pagination": {
                "page": params.page,
                "pageSize": params.pageSize,
                "totalRecords": total_records,
                "totalPages": total_pages,
            },
        }

    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()
```

- [ ] **Step 6: Run targeted backend detail tests**

Run:

```bash
backend/venv/bin/python -m pytest tests/test_investments.py::TestInvestments::test_detail_data_queries_rmb_page_with_sql_aggregates_and_sort tests/test_investments.py::TestInvestments::test_detail_data_local_currency_uses_local_snapshot_table_and_grouped_stats tests/test_investments.py::TestInvestments::test_detail_data_omitted_currency_defaults_to_rmb_snapshot_table tests/test_investments.py::TestInvestments::test_detail_data_invalid_currency_returns_400_without_investment_summary_query tests/test_investments.py::TestInvestments::test_detail_data_invalid_sort_field_returns_400 -v
```

Expected: all selected tests pass.

- [ ] **Step 7: Commit**

Only commit if the user explicitly asked for commits. Otherwise skip this step and leave changes unstaged.

```bash
git add backend/routes/investments.py tests/test_investments.py
git commit -m "feat: paginate detail data endpoint"
```

---

### Task 3: Frontend Pagination Controls and Request State

**Files:**
- Modify: `frontend/dashboard.html:614-720`
- Modify: `frontend/dashboard.html:750-756`
- Modify: `frontend/dashboard.html:1239-1263`
- Modify: `frontend/dashboard.html:1416-1439`
- Modify: `frontend/dashboard.html:1531-1639`
- Modify: `frontend/dashboard.html:1904-1931`
- Test: `tests/test_frontend_dashboard.py:238-256`

- [ ] **Step 1: Add failing frontend static tests**

Replace `test_detail_query_renders_sorts_and_resets_results` in `tests/test_frontend_dashboard.py` with:

```python
    def test_detail_query_sends_pagination_and_server_sort_parameters(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")

        self.assertIn("const DETAIL_DEFAULT_PAGE_SIZE = 100;", html)
        self.assertIn("let detailCurrentPage = 1;", html)
        self.assertIn("let detailTotalPages = 0;", html)
        self.assertIn("filters.page = detailCurrentPage;", html)
        self.assertIn("filters.pageSize = DETAIL_DEFAULT_PAGE_SIZE;", html)
        self.assertIn("filters.sortField = detailCurrentSortRule.field;", html)
        self.assertIn("filters.sortDirection = detailCurrentSortRule.direction;", html)

    def test_detail_query_renders_pagination_controls(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")

        self.assertIn('id="detailPrevPageBtn"', html)
        self.assertIn('id="detailNextPageBtn"', html)
        self.assertIn('id="detailPageInfo"', html)
        self.assertIn("function updateDetailPagination(pagination)", html)
        self.assertIn("detailPrevPageBtn?.addEventListener('click'", html)
        self.assertIn("detailNextPageBtn?.addEventListener('click'", html)

    def test_detail_header_sort_requests_server_page(self):
        html = DASHBOARD_HTML.read_text(encoding="utf-8")

        self.assertIn("async function sortAndDisplayDetailData()", html)
        self.assertIn("detailCurrentPage = 1;", html)
        self.assertIn("await searchDetailData();", html)
        self.assertNotIn("detailCurrentFilteredData = applyDetailSorting(detailCurrentFilteredData);", html)
```

- [ ] **Step 2: Run frontend tests to verify they fail**

Run:

```bash
backend/venv/bin/python -m pytest tests/test_frontend_dashboard.py::TestDashboardFrontend::test_detail_query_sends_pagination_and_server_sort_parameters tests/test_frontend_dashboard.py::TestDashboardFrontend::test_detail_query_renders_pagination_controls tests/test_frontend_dashboard.py::TestDashboardFrontend::test_detail_header_sort_requests_server_page -v
```

Expected: tests fail because pagination state, controls, and server-side sort requests are not implemented yet.

- [ ] **Step 3: Add pagination controls to the detail table section**

In `frontend/dashboard.html`, replace this line:

```html
<p class="text-sm text-gray-500">共 <span id="detailTableCount" class="font-medium">0</span> 条记录</p>
```

with:

```html
<p class="text-sm text-gray-500">本页 <span id="detailTableCount" class="font-medium">0</span> 条 / 共 <span id="detailTotalCount" class="font-medium">0</span> 条</p>
```

After the `</div>` for `class="table-container"` and before `detailEmptyState`, insert:

```html
<div id="detailPaginationControls" class="flex justify-between items-center mt-6 hidden">
    <button id="detailPrevPageBtn" class="px-4 py-2 rounded-lg bg-gray-100 text-gray-700 hover:bg-gray-200 disabled:opacity-50 disabled:cursor-not-allowed">上一页</button>
    <span id="detailPageInfo" class="text-sm text-gray-600">第 0 / 0 页</span>
    <button id="detailNextPageBtn" class="px-4 py-2 rounded-lg bg-gray-100 text-gray-700 hover:bg-gray-200 disabled:opacity-50 disabled:cursor-not-allowed">下一页</button>
</div>
```

- [ ] **Step 4: Add detail pagination state**

Replace this block near the global detail variables:

```javascript
        const DETAIL_DEFAULT_SORT_RULE = { field: '日期', direction: 'desc' };
        let detailCurrentSortRule = { ...DETAIL_DEFAULT_SORT_RULE };
```

with:

```javascript
        const DETAIL_DEFAULT_SORT_RULE = { field: '日期', direction: 'desc' };
        const DETAIL_DEFAULT_PAGE_SIZE = 100;
        let detailCurrentSortRule = { ...DETAIL_DEFAULT_SORT_RULE };
        let detailCurrentPage = 1;
        let detailTotalPages = 0;
        let detailTotalRecords = 0;
```

- [ ] **Step 5: Send pagination and sort parameters**

In `getDetailFilterValues()`, before `return filters;`, insert:

```javascript
            filters.page = detailCurrentPage;
            filters.pageSize = DETAIL_DEFAULT_PAGE_SIZE;
            filters.sortField = detailCurrentSortRule.field;
            filters.sortDirection = detailCurrentSortRule.direction;
```

- [ ] **Step 6: Update search response handling**

In `searchDetailData()`, replace:

```javascript
                    detailCurrentFilteredData = applyDetailSorting(result.data || []);
                    window.detailCurrentStats = result.statistics || {};
                    updateDetailTable(detailCurrentFilteredData);
                    updateStatistics(window.detailCurrentStats, 'detail_', detailCurrentCurrency);
```

with:

```javascript
                    detailCurrentFilteredData = result.data || [];
                    window.detailCurrentStats = result.statistics || {};
                    updateDetailPagination(result.pagination || {});
                    updateDetailTable(detailCurrentFilteredData);
                    updateStatistics(window.detailCurrentStats, 'detail_', detailCurrentCurrency);
```

- [ ] **Step 7: Add pagination update function**

After `updateDetailTable(data)`, add:

```javascript
        function updateDetailPagination(pagination) {
            const normalizedPagination = pagination || {};
            detailCurrentPage = normalizedPagination.page || detailCurrentPage;
            detailTotalPages = normalizedPagination.totalPages || 0;
            detailTotalRecords = normalizedPagination.totalRecords || 0;

            const totalCount = document.getElementById('detailTotalCount');
            const controls = document.getElementById('detailPaginationControls');
            const pageInfo = document.getElementById('detailPageInfo');
            const prevBtn = document.getElementById('detailPrevPageBtn');
            const nextBtn = document.getElementById('detailNextPageBtn');

            if (totalCount) totalCount.textContent = detailTotalRecords;
            if (pageInfo) pageInfo.textContent = `第 ${detailTotalPages ? detailCurrentPage : 0} / ${detailTotalPages} 页`;
            if (controls) controls.classList.toggle('hidden', detailTotalPages <= 1);
            if (prevBtn) prevBtn.disabled = detailCurrentPage <= 1;
            if (nextBtn) nextBtn.disabled = detailCurrentPage >= detailTotalPages;
        }
```

- [ ] **Step 8: Make detail table sorting request the server**

Replace `sortAndDisplayDetailData()` with:

```javascript
        async function sortAndDisplayDetailData() {
            detailCurrentPage = 1;
            await searchDetailData();
        }
```

In `setupDetailTableSorting()`, replace the click listener body with:

```javascript
                    updateDetailSortRuleForField(field);
                    updateDetailSortIndicators();
                    await sortAndDisplayDetailData();
```

and change the event listener declaration from:

```javascript
                header.addEventListener('click', function () {
```

to:

```javascript
                header.addEventListener('click', async function () {
```

- [ ] **Step 9: Wire pagination buttons**

In `initializeDetailEvents()`, after the reset button listener, add:

```javascript
            const detailPrevPageBtn = document.getElementById('detailPrevPageBtn');
            const detailNextPageBtn = document.getElementById('detailNextPageBtn');
            detailPrevPageBtn?.addEventListener('click', async function () {
                if (detailCurrentPage <= 1) return;
                detailCurrentPage -= 1;
                await searchDetailData();
            });
            detailNextPageBtn?.addEventListener('click', async function () {
                if (detailCurrentPage >= detailTotalPages) return;
                detailCurrentPage += 1;
                await searchDetailData();
            });
```

- [ ] **Step 10: Reset pagination state on searches and reset**

In the search button listener, replace:

```javascript
                detailSearchBtn.addEventListener('click', searchDetailData);
```

with:

```javascript
                detailSearchBtn.addEventListener('click', async function () {
                    detailCurrentPage = 1;
                    await searchDetailData();
                });
```

In `resetDetailFilters()`, after resetting `detailCurrentSortRule`, add:

```javascript
            detailCurrentPage = 1;
            detailTotalPages = 0;
            detailTotalRecords = 0;
```

Also replace:

```javascript
            document.getElementById('detailTableCount').textContent = '0';
```

with:

```javascript
            document.getElementById('detailTableCount').textContent = '0';
            document.getElementById('detailTotalCount').textContent = '0';
            document.getElementById('detailPaginationControls').classList.add('hidden');
            document.getElementById('detailPageInfo').textContent = '第 0 / 0 页';
```

- [ ] **Step 11: Run frontend tests**

Run:

```bash
backend/venv/bin/python -m pytest tests/test_frontend_dashboard.py::TestDashboardFrontend::test_detail_query_sends_pagination_and_server_sort_parameters tests/test_frontend_dashboard.py::TestDashboardFrontend::test_detail_query_renders_pagination_controls tests/test_frontend_dashboard.py::TestDashboardFrontend::test_detail_header_sort_requests_server_page -v
```

Expected: all three tests pass.

- [ ] **Step 12: Commit**

Only commit if the user explicitly asked for commits. Otherwise skip this step and leave changes unstaged.

```bash
git add frontend/dashboard.html tests/test_frontend_dashboard.py
git commit -m "feat: add detail pagination controls"
```

---

### Task 4: Full Verification

**Files:**
- Verify: `backend/models/schemas.py`
- Verify: `backend/routes/investments.py`
- Verify: `frontend/dashboard.html`
- Verify: `tests/test_investments.py`
- Verify: `tests/test_frontend_dashboard.py`

- [ ] **Step 1: Run backend investment tests**

Run:

```bash
backend/venv/bin/python -m pytest tests/test_investments.py -v
```

Expected: all tests pass.

- [ ] **Step 2: Run frontend dashboard static tests**

Run:

```bash
backend/venv/bin/python -m pytest tests/test_frontend_dashboard.py -v
```

Expected: all tests pass.

- [ ] **Step 3: Run full test suite**

Run:

```bash
backend/venv/bin/python -m pytest -q
```

Expected: all tests pass.

- [ ] **Step 4: Manual UI verification**

Start the app with the existing project command:

```bash
./start.sh
```

Then open the dashboard in a browser and verify:

- Opening 明细查询 does not immediately load all rows.
- Clicking 明细查询 returns at most 100 table rows.
- The count label shows current page rows and total matching rows.
- 下一页 loads the next page and 上一页 returns to the previous page.
- Clicking 日收益 or 日期 headers reloads from page 1 and preserves full-result sorting.
- RMB and 本币 toggles still return data and statistics.

- [ ] **Step 5: Inspect final diff**

Run:

```bash
git diff -- backend/models/schemas.py backend/routes/investments.py frontend/dashboard.html tests/test_investments.py tests/test_frontend_dashboard.py docs/superpowers/specs/2026-05-16-detail-data-pagination-design.md docs/superpowers/plans/2026-05-16-detail-data-pagination.md
```

Expected: diff only contains the approved design, implementation plan, pagination/statistics backend changes, frontend pagination changes, and matching tests.
