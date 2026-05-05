# Phase 3: Frontend Multi-Page Migration - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-05-05
**Phase:** 3-frontend-multi-page-migration
**Areas discussed:** Admin page content

---

## Admin Page Content

| Option | Description | Selected |
|--------|-------------|----------|
| 用户注册 + 密码重置 + 访问权限分配 | 完整的用户管理功能，包括注册新用户、重置密码、分配投资账户/持有人/系数的访问权限 | |
| 仅用户注册 + 密码修改 | 沿用现有 /api/register 和 /api/change-password 端点，admin.html 只是提供一个管理界面做这些操作 | |
| 先搭框架，功能后续再填 | Phase 3 只创建 admin.html 的页面结构和路由守卫，具体功能留到后续阶段 | |
| **自定义: 不需要用户注册，管理员手动新增用户，用户自己改密码** | **用户自定义回答** | ✓ |

**User's choice:** 自定义: 不需要用户注册，管理员手动新增用户，用户自己改密码
**Notes:** 用户明确表示不需要开放注册功能。管理员通过 admin 页面手动添加用户。普通用户登录后可以修改自己的密码（使用现有的 /api/change-password 端点）。

---

## Admin User Fields

| Option | Description | Selected |
|--------|-------------|----------|
| 用户名 + 密码 + 角色 + 权限配置 | 创建用户时同时配置该用户能查看哪些投资账户、持有人，以及收益系数 | ✓ |
| 用户名 + 密码 + 角色 | 仅创建用户和分配角色(admin/user)，权限配置仍然通过后端硬编码或后续再实现 | |
| 仅用户名 + 密码 | 新用户默认都是普通 user 角色，admin 是预先存在的固定账号 | |

**User's choice:** 用户名 + 密码 + 角色 + 权限配置
**Notes:** 用户选择最完整的权限配置方案，与现有 USER_PERMISSIONS 逻辑对齐。

---

## Admin CRUD Scope

| Option | Description | Selected |
|--------|-------------|----------|
| 完整的 CRUD — 列出、编辑、删除用户 | admin.html 显示用户列表表格，可以编辑用户信息、删除用户 | ✓ |
| 仅列出 + 添加用户 | 显示用户列表，可以添加新用户，编辑和删除暂时不做 | |
| 只添加用户，不显示列表 | 最简单的 admin 页面：一个添加用户的表单即可 | |

**User's choice:** 完整的 CRUD — 列出、编辑、删除用户
**Notes:** 用户选择完整 CRUD，Phase 3 admin 页面需要实现列出用户列表、添加新用户、编辑现有用户、删除用户四个功能。

---

## Admin Access Control

| Option | Description | Selected |
|--------|-------------|----------|
| 仅 admin 角色可访问，非 admin 直接重定向到 dashboard | 后端通过 JWT token 判断，前端也做双重检查 | ✓ |
| 后端返回 403，前端显示无权限提示 | 更安全的做法：后端严格校验，非 admin 访问返回 403 Forbidden | |

**User's choice:** 仅 admin 角色可访问，非 admin 直接重定向到 dashboard
**Notes:** 选择更友好的 UX：非 admin 用户访问 /admin.html 时自动重定向到 dashboard，而不是显示错误页面。

---

## Claude's Discretion

- Shared layout handling: duplicate HTML structure across pages vs JS template injection
- Reports page exact feature set (ROADMAP is vague)
- Dashboard page tab navigation style adaptation
- Permission configuration UI form design
- Whether to keep existing nav-link tab pattern or adapt for multi-page navigation

## Deferred Ideas

- Reports page exact features (export formats, batch operations) — needs more clarity
- Mobile-responsive improvements
- Frontend caching/offline support
- Real-time data updates via WebSockets/SSE
