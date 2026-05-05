# Phase 3: Frontend Multi-Page Migration - Context

**Gathered:** 2026-05-05
**Status:** Ready for planning

<domain>
## Phase Boundary

Split the 1927-line single-page `frontend/index.html` into role-based static HTML pages with modular JavaScript. Keep vanilla JS/Tailwind, no framework migration, no build tools.

Deliverables per ROADMAP.md:
- `/login` — standalone login page (no chart.js loaded)
- `/dashboard` — investment data with all existing charts and tables
- `/admin` — user management (admin only)
- `/reports` — export and batch operation UI
- JavaScript modules in `frontend/static/js/` (auth, api, charts, tables, filters)
- Shared CSS in `frontend/static/css/`
- Auth routing guard + role-based nav

</domain>

<decisions>
## Implementation Decisions

### Admin Page (D-01 to D-06)
- **D-01:** Admin page includes **full CRUD** for user management: list users, add new user, edit user, delete user
- **D-02:** "Add user" form includes: username, password, role (admin/user), and **permission configuration** (investment accounts, holders, coefficient — mapping to existing USER_PERMISSIONS logic)
- **D-03:** No open registration — only admin can create users manually
- **D-04:** Regular users can change their own password via existing `/api/change-password` endpoint
- **D-05:** Admin page access control: **redirect non-admin users to dashboard** (backend validates JWT role, frontend double-checks)
- **D-06:** Admin API endpoints needed: `GET /api/admin/users`, `POST /api/admin/users`, `PUT /api/admin/users/{id}`, `DELETE /api/admin/users/{id}`

### Page Structure (Default from ROADMAP)
- **D-07:** `login.html` — standalone page, loads only essential CDN (Tailwind, Font Awesome), no Chart.js
- **D-08:** `dashboard.html` — main investment dashboard, migrates all existing functionality from index.html (投资明细 + 投资收益 tabs)
- **D-09:** `admin.html` — user management CRUD, admin-only
- **D-10:** `reports.html` — placeholder for export/batch operations UI (exact features TBD in implementation or later phase)

### JavaScript Modularization (Default from ROADMAP)
- **D-11:** Split JS into: `auth.js`, `api.js`, `charts.js`, `tables.js`, `filters.js`
- **D-12:** Use vanilla JS `<script>` tags (no ES6 modules / bundlers per constraint)
- **D-13:** Each page loads only the JS modules it needs (login.html loads only auth.js + api.js)

### Shared Layout (Default — Claude's Discretion)
- **D-14:** Navigation bar, CDN imports, and Tailwind config will be duplicated across pages (simplest approach, consistent with no-build-tool constraint)

### Auth & Routing
- **D-15:** Unauthenticated users redirected to `/login` on any protected page
- **D-16:** JWT token continues to be stored in localStorage
- **D-17:** Page refresh preserves login state via localStorage token check
- **D-18:** Role-based nav: hide admin link for non-admin users

### Claude's Discretion
- Shared layout handling: duplicate HTML structure across pages vs JS template injection — Claude decides based on simplicity
- Reports page exact feature set — ROADMAP is vague, implement basic export UI or placeholder
- Dashboard page tab navigation style — keep existing nav-link pattern or adapt for multi-page
- Permission configuration UI form design (multi-select dropdowns, checkboxes, etc.)
- Whether to use a shared `layout.html` template with server-side includes (not possible with static files) vs client-side duplication

### Folded Todos
(None — no matching todos found)

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Existing Frontend
- `frontend/index.html` — Original monolithic SPA (1927 lines), source of all migrated functionality
- `frontend/index.html` § Lines 294-375 — Login page DOM structure
- `frontend/index.html` § Lines 377-589 — Investment detail page (投资明细) with filters and table
- `frontend/index.html` § Lines 590+ — Investment returns page (投资收益) with charts

### Backend APIs
- `backend/routes/admin.py` — Empty placeholder, admin endpoints to be added
- `backend/routes/auth.py` — Existing auth endpoints (login, me, register, change-password)
- `backend/auth/jwt.py` — JWT logic, USER_PERMISSIONS, permission helpers
- `backend/models/schemas.py` — Pydantic models for request/response validation
- `backend/db/connection.py` — MySQL connection factory

### Requirements
- `.planning/REQUIREMENTS.md` § UI-01 to UI-09 — Frontend requirements
- `.planning/ROADMAP.md` § Phase 3 — Phase goal and success criteria

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `index.html` contains complete auth flow (login form, auto-logout, isLoggedIn, JWT handling)
- `index.html` contains full filter UI (date, portfolio type, account, holder dropdowns)
- `index.html` contains data table rendering with sortable columns
- `index.html` contains Chart.js chart initialization (收益 chart)
- `index.html` contains Flatpickr date picker configuration with trade date highlighting
- Tailwind custom config (colors, animations, font) in `<script>` block

### Established Patterns
- Page visibility controlled by `classList.add/remove('hidden')` on DOM sections
- Navigation uses `data-page` attributes with click handlers
- API calls use `fetchWithErrorHandling()` wrapper + `parseResponse()` helper
- Error states use `#errorState` div with icon + message
- Loading states use `#loadingState` div
- Empty states use `#emptyState` div
- All data fetching is async/await with try/catch
- Chinese comments and UI labels throughout

### Integration Points
- New admin endpoints need to be added to `backend/routes/admin.py`
- Admin router needs mounting in `backend/main.py`
- `frontend/static/` directory needs to be served by FastAPI static files middleware
- Auth guard logic (isLoggedIn, check admin role) will be in `auth.js` module
- API base URL detection logic (`detectApiBaseUrl()`) will be in `api.js` module

</code_context>

<specifics>
## Specific Ideas

- Admin page should reuse existing styling patterns (Tailwind classes, card layout, form styling)
- User list table should follow same table pattern as investment detail table (sortable, striped rows)
- Permission config UI: multi-select for accounts and holders, number input for coefficient
- Admin page should show current logged-in admin's username in header (consistent with dashboard)
- Keep Chinese UI labels consistent with existing application language

</specifics>

<deferred>
## Deferred Ideas

### Reviewed Todos (not folded)
(None)

### Other Deferred
- Reports page exact features (export formats, batch operations) — needs more clarity, can be expanded in Phase 3 execution or deferred to later phase
- Mobile-responsive improvements beyond existing Tailwind responsive classes
- Frontend caching/offline support
- Real-time data updates via WebSockets/SSE

</deferred>

---

*Phase: 03-frontend-multi-page-migration*
*Context gathered: 2026-05-05*
