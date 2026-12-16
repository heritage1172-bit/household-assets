# 后台管理页面拆分设计

**日期：** 2026-06-04  
**状态：** 已确认  
**关联：** `frontend/admin.html` → 拆分为 7 个独立页面

---

## 目标

将当前 1400+ 行的单体 `admin.html`（3 个功能卡片 + 6 个 Tab）拆分为 7 个独立的 HTML 页面，每个页面职责单一，JS 按需加载，保持现有顶部 Tab 导航风格。

## 动机

- 单页面过大，加载和渲染负担重
- 所有 JS 模块无条件加载，即使当前 Tab 用不到
- 不同功能域混合在一个页面，编辑和维护不便
- URL 无法直达具体功能（无法收藏/分享特定 Tab）

## 页面拆分方案

### 粗粒度拆分 — 7 个独立页面

| # | 文件 | 内容 | 包含的 JS |
|---|------|------|-----------|
| 1 | `admin.html` | 系统运维（数据导出 + 运行脚本 + 用户管理 + 登录日志） | auth, api, admin, admin-init, admin-scripts, admin-users |
| 2 | `admin-trades.html` | 交易记录管理 | auth, api, admin, admin-init, admin-trades |
| 3 | `admin-asset-codes.html` | 资产代码映射管理 | auth, api, admin, admin-init, admin-asset-codes |
| 4 | `admin-nav.html` | 净值数据管理 | auth, api, admin, admin-init, admin-nav |
| 5 | `admin-bindings.html` | 账户计算比例设置 | auth, api, admin, admin-init, admin-bindings |
| 6 | `admin-capital-flows.html` | 资金流水管理 | auth, api, admin, admin-init, admin-capital-flows |
| 7 | `admin-data-check.html` | 数据一致性检查 | auth, api, admin, admin-init, admin-data-check |

### 每个页面的共享结构

所有 7 个页面共享相同的框架结构：

1. **顶部导航栏** — 和现有 dashboard.html 一致的全局导航（收益查询、仓位查询、明细查询、统计分析、后台管理）
2. **用户信息和退出按钮** — 显示当前用户名，支持修改密码和退出
3. **后台管理 Tab 栏** — 7 个 Tab 链接，当前页高亮
4. **页面专属内容区** — 各功能模块的表格、筛选、分页、Modal

## 导航设计

### 顶部 Tab 导航

Tab 栏位于全局导航栏下方，样式保持现有风格：

```
[系统运维] [交易记录] [资产映射] [净值管理] [账户比例] [资金管理] [数据检查]
```

- 每个 Tab 是 `<a>` 链接，跳转到对应 HTML 文件
- 当前页 Tab 使用 `active` 样式高亮
- Tab 栏代码在 7 个页面中重复（接受此 trade-off，避免引入模板引擎）

### URL 路由

- `GET /admin.html` — 系统运维（默认首页）
- `GET /admin-trades.html` — 交易记录
- `GET /admin-asset-codes.html` — 资产映射
- `GET /admin-nav.html` — 净值管理
- `GET /admin-bindings.html` — 账户比例
- `GET /admin-capital-flows.html` — 资金管理
- `GET /admin-data-check.html` — 数据检查

## JS 模块加载策略

### 共享模块（所有页面加载）

| 文件 | 职责 |
|------|------|
| `auth.js` | JWT 令牌管理、自动登出、登录状态检查 |
| `api.js` | `fetchWithErrorHandling()`、`parseResponse()` 封装 |
| `admin.js` | 共享工具函数（Modal 管理、删除确认、日期格式化等） |
| `admin-init.js` | 页面初始化、认证检查、导航栏渲染、Tab 栏渲染 |

### 功能模块（按需加载）

每个功能页面只加载自己需要的 JS 文件，如上表所列。

### 需调整的共享逻辑

`admin-init.js` 需要改造：
1. 接收当前页面标识参数，据此高亮对应 Tab
2. 不再初始化所有 6 个 Tab 的模块，只初始化当前页模块
3. 移除 Tab 切换逻辑（改为页面跳转）

## 实现要点

### 从现有 admin.html 拆分

1. **`admin.html`** — 保留顶部 3 列卡片区（数据导出、运行脚本、用户管理+登录日志），删除下方 Tab 区域。保留用户管理 Modal、密码 Modal、删除确认 Modal。移除所有不相关的 Modal（交易、资产映射、净值、比例组、资金流水、数据检查）。

2. **各功能页面** — 每个页面从 `admin.html` 中提取对应 Tab 的内容区，只保留自己的 Modal，删除其他 Modal。

3. **Tab 栏统一模板** — 在 `admin-init.js` 中通过 JS 动态生成 Tab 栏 HTML，传入 `currentPage` 参数控制高亮。

### 不变的部分

- 后端 API 路由完全不变
- CSS 样式文件不变
- CDN 依赖不变
- 认证流程不变

## 风险与对策

| 风险 | 对策 |
|------|------|
| 导航栏 HTML 在 7 个页面重复 | 通过 `admin-init.js` 动态生成导航和 Tab 栏，减少重复 |
| 从旧 Tab 切换到页面跳转，用户体验变化 | 使用相同的视觉样式，Tab 点击即跳转，用户感觉一致 |
| `admin-init.js` 需要改造以支持多页面 | 渐进式改造，先在 admin.html 验证，再推广到其他页面 |

## 不变的部分（明确排除）

- 后端 API 路由 — 不修改
- CSS 样式 — 不修改
- CDN 依赖 — 不添加新依赖
- 数据库 — 不修改
- 认证流程 — 不修改
