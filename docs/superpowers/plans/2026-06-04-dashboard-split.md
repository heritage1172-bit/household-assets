# Dashboard 页面拆分实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 dashboard.html（1079 行，3 个 tab）拆分为 3 个独立页面 + 1 个共享壳 JS 模块

**Architecture:** dashboard-shell.js 注入共享 UI（导航栏/Modal/AI对话框）到 body，3 个独立页面各司其职，dashboard.js 精简掉 tab 切换逻辑

**Tech Stack:** 原生 HTML/JS/CSS，Tailwind CSS CDN，Chart.js CDN，Flatpickr CDN

---

### Task 1: 创建 `dashboard-shell.js`

**Files:**
- Create: `frontend/static/js/dashboard-shell.js`
- Modify: `frontend/static/css/shared.css`

dashboard-shell.js 提供 `injectDashboardShell({ activePage })` 函数，向 body 注入：
1. 导航栏（含高亮当前页、管理员链接、用户信息、退出按钮）
2. 修改密码 Modal
3. AI 智能问答对话框

注入方式：`document.body.insertAdjacentHTML('afterBegin', navHTML)` + `document.body.insertAdjacentHTML('beforeEnd', modalHTML + aiChatHTML)`。然后将页面现有的 `<main>` 元素移入 shell 的 `#shellContentSlot`。

在 shared.css 末尾追加 `hidden-dialog`/`visible-dialog` 切换样式和 AI 加载动画 keyframes。

```bash
git add frontend/static/js/dashboard-shell.js frontend/static/css/shared.css
git commit -m "feat: 创建 dashboard-shell.js 共享壳模块"
```

---

### Task 2: 创建 `dashboard-positions.html`

**Files:** Create: `frontend/dashboard-positions.html`

从 dashboard.html 提取 `#position-overview-page` 内容构造独立页面。`<head>` 与 dashboard.html 一致（含 Chart.js CDN）。`<body>` 只含 `<main>` 包裹的内容区。JS 顺序：shell → auth → api → dashboard → positions。内联：`injectDashboardShell({ activePage: 'positions' }); initPositionsPage();`

```bash
git add frontend/dashboard-positions.html
git commit -m "feat: 创建仓位查询独立页面"
```

---

### Task 3: 创建 `dashboard-detail.html`

**Files:** Create: `frontend/dashboard-detail.html`

从 dashboard.html 提取 `#detail-query-page` 内容。`<head>` 与 holdings 一致（不含 Chart.js）。JS 顺序：shell → auth → api → dashboard → detail。内联：`injectDashboardShell({ activePage: 'detail' }); initDetailPage();`

```bash
git add frontend/dashboard-detail.html
git commit -m "feat: 创建明细查询独立页面"
```

---

### Task 4: 重构 JS 模块

**Files:**
- Modify: `frontend/static/js/dashboard.js`
- Modify: `frontend/static/js/dashboard-holdings.js`
- Modify: `frontend/static/js/dashboard-positions.js`
- Modify: `frontend/static/js/dashboard-detail.js`
- Delete: `frontend/static/js/dashboard-init.js`

**dashboard.js 删除:**
- `switchDashboardPage()` 整个函数
- `fixFilterWidths()` 整个函数
- 跨页面状态变量：`detailFilterOptionsLoaded`, `positionOverviewLoaded`, `detailEventsInitialized`
- 重复声明的 `let apiBaseUrl = ''`（api.js 已有）
- 底部 tab 参数处理逻辑

**dashboard-holdings.js 末尾追加 `initHoldingsPage()`:**
加载 `/api/init` → 填充 dropdown → 加载 available-dates → 初始化 datePicker → setupEventListeners → searchData()

**dashboard-positions.js 末尾追加 `initPositionsPage()`:**
加载 dates + init → initializePositionDatePicker → setupPositionEventListeners → searchPositionOverview()

**dashboard-detail.js 末尾追加 `initDetailPage()`:**
加载 `/api/init` → populateDetailDropdowns → refreshDetailFilterOptions → setupDetailEventListeners

```bash
git rm frontend/static/js/dashboard-init.js
git add frontend/static/js/dashboard.js frontend/static/js/dashboard-holdings.js frontend/static/js/dashboard-positions.js frontend/static/js/dashboard-detail.js
git commit -m "refactor: 重构 JS 模块，各页面独立 init，删除 dashboard-init.js"
```

---

### Task 5: 精简 `dashboard.html`

**Files:** Modify: `frontend/dashboard.html`

删除：
- 内联 `<style>` 和 `<style type="text/tailwindcss">` 块
- Tab CSS 规则
- `#mainContent` 包裹、导航栏
- `#position-overview-page` 和 `#detail-query-page`
- 密码 Modal 和 AI 对话框 HTML
- `dashboard-init.js`、`dashboard-positions.js`、`dashboard-detail.js`、`dashboard-sorting.js` 引用

JS 精简为：shell → auth → api → dashboard → filters → holdings。内联：`injectDashboardShell({ activePage: 'holdings' }); initHoldingsPage();`

```bash
git add frontend/dashboard.html
git commit -m "refactor: 精简 dashboard.html 为纯收益查询页面"
```

---

### Task 6: 更新导航链接（9 个文件批量替换）

**Files:** Modify: `admin.html`, `admin-trades.html`, `admin-asset-codes.html`, `admin-bindings.html`, `admin-capital-flows.html`, `admin-data-check.html`, `admin-nav.html`, `admin-users.html`, `reports.html`

每文件 3 处替换：
```
/dashboard.html?tab=holding-query     → /dashboard.html
/dashboard.html?tab=position-overview  → /dashboard-positions.html
/dashboard.html?tab=detail-query       → /dashboard-detail.html
```

```bash
git add frontend/admin*.html frontend/reports.html
git commit -m "refactor: 更新导航链接指向独立 dashboard 页面"
```

---

### Task 7: 验证

启动服务，验证三个页面独立加载正常，导航跳转正确，Modal 和 AI 聊天正常。

---

## 变更总结

| | Before | After |
|---|---|---|
| dashboard.html | 1079 行 / 61KB | ~280 行 |
| 新增 HTML | - | 2 个 |
| 新增 JS | - | dashboard-shell.js |
| 删除 JS | - | dashboard-init.js |
| 导航更新 | - | 9 个文件 |
