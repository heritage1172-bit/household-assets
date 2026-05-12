# 后台管理页面迁移 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将报表页中的“数据导出”和“批量操作”迁移到管理员专用的“后台管理”页面，并确保只有管理员可见且可访问该页面。

**Architecture:** 继续沿用现有多页面前端结构，复用 `/admin.html` 路径和现成的 `isAdmin()` / `requireAdmin()` 权限判断。页面职责重新划分为：`dashboard.html` 显示投资明细，`reports.html` 只保留报表与图表，`admin.html` 统一承载导出、批量操作和用户管理。

**Tech Stack:** FastAPI, vanilla HTML/CSS/JavaScript, Tailwind CDN, pytest

---

## File Structure

- Modify: `frontend/dashboard.html`
  - 统一导航文案为“后台管理”，保持管理员入口仅在 `isAdmin()` 时显示。
- Modify: `frontend/reports.html`
  - 删除导出与批量操作区块，保留报表与图表内容，并统一导航文案为“后台管理”。
- Modify: `frontend/admin.html`
  - 将页面标题和导航文案从“用户管理”升级为“后台管理”；在用户管理区域前新增“数据导出”和“批量操作”区块；继续使用 `requireAdmin()` 作为页面入口保护。
- Optional modify: `frontend/static/js/auth.js`
  - 仅当需要补强跳转或权限辅助函数时才改；当前设计默认无需改动。
- Modify: `tests/test_auth.py`
  - 修正现有 `/api/me` 角色断言，使之与后端当前返回的 `admin` / `user` 语义一致，避免计划执行时被历史错误测试阻塞。
- Add: `tests/test_frontend_navigation.py`
  - 以静态文件断言方式覆盖导航文案、报表页移除后台操作、后台管理页包含迁移区块与管理员校验。

## Task 1: Lock down current role semantics in tests

**Files:**
- Modify: `tests/test_auth.py`
- Test: `tests/test_auth.py`

- [ ] **Step 1: Write the failing test update**

Replace the `/api/me` role assertion so it reflects the current backend contract in `tests/test_auth.py`:

```python
class TestMe:
    def test_get_current_user_info(self, client, auth_headers_admin):
        """Authenticated request to /api/me returns user info."""
        resp = client.get("/api/me", headers=auth_headers_admin)
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["data"]["username"] == "damo"
        assert data["data"]["role"] == "admin"
```

- [ ] **Step 2: Run test to verify it fails or reveals current state**

Run:

```bash
pytest tests/test_auth.py::TestMe::test_get_current_user_info -v
```

Expected: Either FAIL showing the old `"all"` expectation is wrong, or PASS if the file was already updated. If it passes immediately, continue — this step still confirms the contract before UI work.

- [ ] **Step 3: Keep the minimal role assertion implementation**

Ensure the only code change in this task is the corrected assertion in `tests/test_auth.py`:

```python
assert data["data"]["role"] == "admin"
```

- [ ] **Step 4: Run test to verify it passes**

Run:

```bash
pytest tests/test_auth.py::TestMe::test_get_current_user_info -v
```

Expected: `PASSED`

- [ ] **Step 5: Commit**

```bash
git add tests/test_auth.py
git commit -m "test: align auth role assertion with api contract"
```

## Task 2: Add regression coverage for page structure and access cues

**Files:**
- Create: `tests/test_frontend_navigation.py`
- Test: `tests/test_frontend_navigation.py`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_frontend_navigation.py` with these tests:

```python
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"


def read_html(name: str) -> str:
    return (FRONTEND / name).read_text(encoding="utf-8")


def test_dashboard_shows_backend_management_label():
    html = read_html("dashboard.html")
    assert "后台管理" in html
    assert "用户管理" not in html


def test_reports_page_no_longer_contains_export_or_batch_sections():
    html = read_html("reports.html")
    assert "最近20天日收益趋势" in html
    assert "数据导出" not in html
    assert "批量操作" not in html


def test_admin_page_contains_export_batch_and_user_management_sections():
    html = read_html("admin.html")
    assert "后台管理" in html
    assert "数据导出" in html
    assert "批量操作" in html
    assert "用户管理" in html


def test_admin_page_requires_admin_guard():
    html = read_html("admin.html")
    assert "requireAdmin();" in html
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
pytest tests/test_frontend_navigation.py -v
```

Expected: FAIL because the current files still contain “用户管理”, `reports.html` still has “数据导出/批量操作”, and `admin.html` does not yet contain the migrated sections.

- [ ] **Step 3: Keep test seam minimal and file-based**

Do not add browser tooling. Keep the test file exactly file-content based so it stays fast and deterministic:

```python
html = read_html("reports.html")
assert "数据导出" not in html
```

- [ ] **Step 4: Re-run failing tests as baseline**

Run:

```bash
pytest tests/test_frontend_navigation.py -v
```

Expected: Still FAIL, confirming the regression targets are real before editing production files.

- [ ] **Step 5: Commit**

```bash
git add tests/test_frontend_navigation.py
git commit -m "test: add frontend navigation migration coverage"
```

## Task 3: Update dashboard navigation label and admin entry wording

**Files:**
- Modify: `frontend/dashboard.html:261-269`
- Test: `tests/test_frontend_navigation.py::test_dashboard_shows_backend_management_label`

- [ ] **Step 1: Write the minimal markup change**

In `frontend/dashboard.html`, update the admin link label only:

```html
<a href="/admin.html" class="nav-link" id="adminNavLink" style="display:none;">
    <i class="fa fa-cog mr-1"></i>后台管理
</a>
```

- [ ] **Step 2: Run targeted test**

Run:

```bash
pytest tests/test_frontend_navigation.py::test_dashboard_shows_backend_management_label -v
```

Expected: PASS for the dashboard label check. Other tests may still fail.

- [ ] **Step 3: Preserve the existing navigation behavior fix**

Do not alter the click handler logic beyond keeping the existing non-`data-page` links untouched:

```javascript
const pageId = this.getAttribute('data-page');
if (!pageId) {
    return;
}
```

- [ ] **Step 4: Re-run the single dashboard test**

Run:

```bash
pytest tests/test_frontend_navigation.py::test_dashboard_shows_backend_management_label -v
```

Expected: `PASSED`

- [ ] **Step 5: Commit**

```bash
git add frontend/dashboard.html tests/test_frontend_navigation.py
git commit -m "feat: rename dashboard admin nav to backend management"
```

## Task 4: Remove export and batch sections from reports page

**Files:**
- Modify: `frontend/reports.html:37-85`
- Test: `tests/test_frontend_navigation.py::test_reports_page_no_longer_contains_export_or_batch_sections`

- [ ] **Step 1: Delete the migrated sections and rename the nav label**

In `frontend/reports.html`, remove the entire two blocks that start at these headings:

```html
<h2 class="text-xl font-semibold text-gray-800 mb-6"><i class="fa fa-download text-primary mr-3"></i>数据导出</h2>
```

and

```html
<h2 class="text-xl font-semibold text-gray-800 mb-6"><i class="fa fa-cogs text-primary mr-3"></i>批量操作</h2>
```

Also update the nav link to:

```html
<a href="/admin.html" class="nav-link" id="adminNavLink" style="display:none;"><i class="fa fa-cog mr-1"></i>后台管理</a>
```

After deletion, the page content should begin directly with the chart section:

```html
<div class="bg-white rounded-xl shadow-lg p-6 mb-8 animate-fade-in">
    <h2 class="text-xl font-semibold text-gray-800 mb-6 flex items-center">
        <i class="fa fa-line-chart text-primary mr-3"></i>最近20天日收益趋势
    </h2>
```

- [ ] **Step 2: Run the reports-page regression test**

Run:

```bash
pytest tests/test_frontend_navigation.py::test_reports_page_no_longer_contains_export_or_batch_sections -v
```

Expected: PASS once the text blocks are removed and the chart section remains.

- [ ] **Step 3: Keep the page logic unchanged**

Do not touch chart loading behavior. Preserve the existing initialization shape:

```javascript
requireAuth();
document.getElementById('usernameDisplay').textContent = getUsername() || '';
document.getElementById('logoutBtn').addEventListener('click', logout);
if (isAdmin()) {
    document.getElementById('adminNavLink').style.display = '';
}
```

- [ ] **Step 4: Re-run the targeted reports test**

Run:

```bash
pytest tests/test_frontend_navigation.py::test_reports_page_no_longer_contains_export_or_batch_sections -v
```

Expected: `PASSED`

- [ ] **Step 5: Commit**

```bash
git add frontend/reports.html tests/test_frontend_navigation.py
git commit -m "feat: focus reports page on analytics only"
```

## Task 5: Upgrade admin page into backend management page

**Files:**
- Modify: `frontend/admin.html`
- Test: `tests/test_frontend_navigation.py::test_admin_page_contains_export_batch_and_user_management_sections`
- Test: `tests/test_frontend_navigation.py::test_admin_page_requires_admin_guard`

- [ ] **Step 1: Add migrated sections above user management**

Insert these sections near the top of `frontend/admin.html` inside the main content container, before the existing user-management card:

```html
<div class="bg-white rounded-xl shadow-lg p-6 animate-fade-in mb-8">
    <h2 class="text-xl font-semibold text-gray-800 mb-6"><i class="fa fa-download text-primary mr-3"></i>数据导出</h2>
    <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div class="border border-gray-200 rounded-lg p-6 text-center hover:shadow-md transition-shadow">
            <i class="fa fa-file-excel-o text-success text-4xl mb-4"></i>
            <h3 class="font-medium text-gray-800 mb-2">导出为 Excel</h3>
            <p class="text-sm text-gray-500 mb-4">导出投资明细数据为 Excel 格式</p>
            <button class="bg-success text-white px-6 py-2 rounded-lg hover:bg-green-600 transition-colors" onclick="alert('导出功能开发中')">
                <i class="fa fa-download mr-2"></i>导出 Excel
            </button>
        </div>
        <div class="border border-gray-200 rounded-lg p-6 text-center hover:shadow-md transition-shadow">
            <i class="fa fa-file-text-o text-primary text-4xl mb-4"></i>
            <h3 class="font-medium text-gray-800 mb-2">导出为 CSV</h3>
            <p class="text-sm text-gray-500 mb-4">导出投资明细数据为 CSV 格式</p>
            <button class="bg-primary text-white px-6 py-2 rounded-lg hover:bg-blue-700 transition-colors" onclick="alert('导出功能开发中')">
                <i class="fa fa-download mr-2"></i>导出 CSV
            </button>
        </div>
    </div>
</div>

<div class="bg-white rounded-xl shadow-lg p-6 animate-fade-in mb-8">
    <h2 class="text-xl font-semibold text-gray-800 mb-6"><i class="fa fa-cogs text-primary mr-3"></i>批量操作</h2>
    <div class="border border-gray-200 rounded-lg p-6 text-center">
        <i class="fa fa-clock-o text-warning text-4xl mb-4"></i>
        <h3 class="font-medium text-gray-800 mb-2">批量更新数据</h3>
        <p class="text-sm text-gray-500 mb-4">批量执行数据更新和计算任务</p>
        <button class="bg-warning text-white px-6 py-2 rounded-lg hover:bg-yellow-600 transition-colors" onclick="alert('批量操作功能开发中')">
            <i class="fa fa-play mr-2"></i>执行批量任务
        </button>
    </div>
</div>
```

- [ ] **Step 2: Rename page title and navigation wording**

Update the `<title>`, active nav item, and page heading so the page is branded as backend management while retaining the user-management subsection:

```html
<title>后台管理 - 数据分析</title>
```

```html
<a href="/admin.html" class="nav-link active"><i class="fa fa-cog mr-1"></i>后台管理</a>
```

```html
<h2 class="text-xl font-semibold text-gray-800"><i class="fa fa-users text-primary mr-3"></i>用户管理</h2>
```

- [ ] **Step 3: Preserve the admin-only guard exactly**

Keep the top of the page script gated like this:

```javascript
(function() {
    requireAdmin();

    document.getElementById('usernameDisplay').textContent = getUsername() || '';
    document.getElementById('logoutBtn').addEventListener('click', logout);
```

Do not weaken this to `requireAuth()`.

- [ ] **Step 4: Run the admin-page regression tests**

Run:

```bash
pytest tests/test_frontend_navigation.py::test_admin_page_contains_export_batch_and_user_management_sections tests/test_frontend_navigation.py::test_admin_page_requires_admin_guard -v
```

Expected: both tests `PASSED`

- [ ] **Step 5: Commit**

```bash
git add frontend/admin.html tests/test_frontend_navigation.py
git commit -m "feat: turn admin page into backend management hub"
```

## Task 6: Keep navigation wording consistent across all primary pages

**Files:**
- Modify: `frontend/dashboard.html`
- Modify: `frontend/reports.html`
- Modify: `frontend/admin.html`
- Test: `tests/test_frontend_navigation.py`

- [ ] **Step 1: Verify all pages use the same label**

Ensure these nav links all render the same visible text:

```html
<i class="fa fa-cog mr-1"></i>后台管理
```

Apply that to:
- `frontend/dashboard.html`
- `frontend/reports.html`
- `frontend/admin.html`

- [ ] **Step 2: Run the full frontend structure test file**

Run:

```bash
pytest tests/test_frontend_navigation.py -v
```

Expected: all tests `PASSED`

- [ ] **Step 3: Run the related auth/admin backend tests for regression safety**

Run:

```bash
pytest tests/test_auth.py::TestMe::test_get_current_user_info tests/test_admin.py -v
```

Expected: all selected tests `PASSED`

- [ ] **Step 4: Manually verify the UI in a browser**

With `start.sh` running, manually check:

```text
1. Login as admin -> dashboard shows “后台管理” -> click it -> /admin.html opens.
2. Admin page shows 数据导出, 批量操作, 用户管理 three sections.
3. Click 报表 -> reports page opens and no longer shows 数据导出 / 批量操作.
4. Login as non-admin -> no “后台管理” nav item.
5. Manually visit /admin.html as non-admin -> redirected to /dashboard.html.
```

Expected: all five checks succeed.

- [ ] **Step 5: Commit**

```bash
git add frontend/dashboard.html frontend/reports.html frontend/admin.html tests/test_auth.py tests/test_frontend_navigation.py
git commit -m "feat: move admin-only operations into backend management page"
```

## Self-Review

- Spec coverage:
  - 管理员可见的“后台管理”导航：Task 3, Task 6
  - 报表页移除导出和批量操作：Task 4
  - 后台管理页承载导出、批量操作、用户管理：Task 5
  - 非管理员手动访问跳回 dashboard：Task 5 manual verification plus preserved `requireAdmin()` guard
  - 后端角色语义与前端依赖一致：Task 1
- Placeholder scan:
  - No `TBD` / `TODO`
  - Every changed code step includes exact snippets or exact blocks to move/remove
  - Every verification step includes exact commands and expected outcomes
- Type consistency:
  - Role semantic used throughout is `admin` / `user`
  - Guard function is consistently `requireAdmin()`
  - Nav label is consistently `后台管理`
