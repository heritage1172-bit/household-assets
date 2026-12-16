# Dashboard 页面拆分设计

## 目标

将 `dashboard.html`（1079 行 / 61KB，含 3 个 tab 子页面）拆分为 3 个独立页面，类似 admin 拆分模式，同时提取共享 UI 壳到 JS 模板以消除重复。

## 拆分后文件结构

```
frontend/
├── dashboard.html              → 收益查询（原 holding-query，主入口）
├── dashboard-positions.html    → 仓位查询（原 position-overview）
├── dashboard-detail.html       → 明细查询（原 detail-query）
│
├── static/
│   ├── css/shared.css          → 追加 detail 相关样式（已大部分存在）
│   └── js/
│       ├── dashboard-shell.js      ★ 新增 — 共享壳（导航栏+Modal+AI对话框）
│       ├── dashboard.js            → 精简 — 删除 tab 切换逻辑
│       ├── dashboard-init.js       → 删除 — 逻辑分散到各页面内联
│       ├── dashboard-holdings.js   → 追加 initHoldingsPage()
│       ├── dashboard-positions.js  → 追加 initPositionsPage()
│       ├── dashboard-detail.js     → 追加 initDetailPage()
│       ├── dashboard-filters.js    → 不变
│       ├── dashboard-sorting.js    → 不变
│       ├── dashboard-utils.js      → 不变
│       ├── dashboard-ai-chat.js    → 不变
│       ├── auth.js                 → 不变
│       └── api.js                  → 不变
```

## 各页面大小预估

| 页面 | 行数 | 内容 |
|------|------|------|
| dashboard.html | ~280 | 页头 + 筛选器 + 统计卡片 + 数据表格 |
| dashboard-positions.html | ~180 | 页头 + 筛选器 + 统计卡片 + 图表 + Top 10 |
| dashboard-detail.html | ~230 | 页头 + 筛选器 + 分页表格 |

## dashboard-shell.js 接口

```js
function injectDashboardShell(config)
```

- `config.activePage`: `'holdings'` | `'positions'` | `'detail'`
- 注入内容：导航栏 + 密码 Modal + AI 对话框
- 注入位置：`document.body.insertAdjacentHTML('afterBegin', html)`
- 自动绑定：用户信息、密码修改、退出登录、管理员链接、AI 聊天

## 各页面结构

```html
<!DOCTYPE html>
<html lang="zh-CN" data-dashboard-page="<page-id>">
<head>
    认证检查 + CDN + shared.css + Tailwind 配置
</head>
<body class="bg-gray-50 font-inter">
    <main>页面专属内容</main>
    <script src="shell.js"></script>
    <script src="auth.js"></script>
    <script src="api.js"></script>
    <script src="dashboard.js"></script>
    <script src="page-specific.js"></script>
    <script>
        injectDashboardShell({ activePage: '<page>' });
        init<Page>Page();
    </script>
</body>
</html>
```

## JS 加载顺序

```
dashboard.html:           shell → auth → api → dashboard → filters → holdings
dashboard-positions.html: shell → auth → api → dashboard → positions
dashboard-detail.html:    shell → auth → api → dashboard → utils → detail
```

## dashboard.js 精简

删除：
- `switchDashboardPage()` — tab 切换改为 URL 跳转
- `fixFilterWidths()` — 内联到各页面或 shared.css 覆盖
- 跨页面状态：`detailFilterOptionsLoaded`, `positionOverviewLoaded`, `detailEventsInitialized`
- 原始 tab 参数读取和 CSS 规则

保留：全局状态变量（`apiBaseUrl`, `originalDropdownData`, `currentSortRule` 等），通用工具函数。

## 导航链接更新

9 个文件的导航栏链接批量替换：

```
dashboard.html?tab=holding-query     → /dashboard.html
dashboard.html?tab=position-overview  → /dashboard-positions.html
dashboard.html?tab=detail-query       → /dashboard-detail.html
```

涉及文件：`admin.html`, `admin-trades.html`, `admin-asset-codes.html`, `admin-bindings.html`, `admin-capital-flows.html`, `admin-data-check.html`, `admin-nav.html`, `admin-users.html`, `reports.html`

## 实施阶段

1. 创建 `dashboard-shell.js`
2. 补充 `shared.css`
3. 创建 `dashboard-positions.html` 和 `dashboard-detail.html`
4. 重构 JS 模块（init 函数 + dashboard.js 精简）
5. 精简 `dashboard.html`
6. 更新 9 个外部页面的导航链接
