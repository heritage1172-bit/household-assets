---
phase: 3
wave: 1-4
depends_on: []
files_modified:
  - backend/main.py
  - backend/routes/admin.py
  - backend/models/schemas.py
  - frontend/static/css/shared.css
  - frontend/static/js/auth.js
  - frontend/static/js/api.js
  - frontend/static/js/charts.js
  - frontend/static/js/tables.js
  - frontend/static/js/filters.js
  - frontend/login.html
  - frontend/dashboard.html
  - frontend/admin.html
  - frontend/reports.html
  - frontend/index.html
autonomous: false
requirements_addressed:
  - UI-01
  - UI-02
  - UI-03
  - UI-04
  - UI-05
  - UI-06
  - UI-07
  - UI-08
  - UI-09
---

# Phase 3: Frontend Multi-Page Migration — Execution Plan

## Objective

Split the 1927-line monolithic `frontend/index.html` into role-based static HTML pages with modular JavaScript. Create backend admin APIs. Preserve all existing functionality.

## must_haves

1. `/login` displays a standalone login page that does NOT load Chart.js
2. `/dashboard` shows investment data with all existing charts, tables, and filters
3. `/admin` is accessible only to admin users and shows user management CRUD
4. `/reports` provides export and batch operation UI (minimum viable)
5. JavaScript is split into `frontend/static/js/` modules (auth, api, charts, tables, filters)
6. Unauthenticated users are redirected to `/login` on any protected page
7. Page refresh preserves login state (via JWT in localStorage)
8. All existing filter, sort, and chart interactions work identically to before
9. Backend admin CRUD endpoints exist and are functional

---

## Wave 1: Backend Infrastructure

### Task 1.1: Mount static files and add root redirects in backend/main.py

<read_first>
- backend/main.py
- backend/routes/auth.py
</read_first>

<action>
1. Add `from fastapi.staticfiles import StaticFiles` import to backend/main.py
2. Add `from fastapi.responses import RedirectResponse` import
3. Mount static file serving BEFORE router registration:
   ```python
   app.mount("/static", StaticFiles(directory="frontend/static"), name="static")
   ```
4. Add root redirect: `@app.get("/")` → redirect to `/login.html`
5. Add protected page redirects for unauthenticated access:
   - Any request to `/dashboard.html`, `/admin.html`, `/reports.html` without valid JWT should redirect to `/login.html`
   - Use a middleware or dependency approach
6. Update CORS `allow_origins` to include the frontend origin if needed
</action>

<acceptance_criteria>
- `backend/main.py` contains `from fastapi.staticfiles import StaticFiles`
- `backend/main.py` contains `app.mount("/static", StaticFiles(directory="frontend/static"), name="static")`
- `backend/main.py` contains a root route `@app.get("/")` that returns `RedirectResponse(url="/login.html")`
- `python3 -m py_compile backend/main.py` exits 0
</acceptance_criteria>

### Task 1.2: Create admin user management API endpoints

<read_first>
- backend/routes/admin.py
- backend/auth/jwt.py
- backend/models/schemas.py
- backend/routes/auth.py
- backend/db/connection.py
</read_first>

<action>
1. In `backend/routes/admin.py`, implement the following endpoints:

   **GET /api/admin/users** — List all users from `access_users` table
   - Require admin role (check JWT token + USER_PERMISSIONS type == "all")
   - Return: `{success, code, message, data: [{username, role, permissions}]}`

   **POST /api/admin/users** — Create new user with permissions
   - Require admin role
   - Request body: `{username, password, role, permissions: [{account, holder, coefficient}]}`
   - Hash password with `get_password_hash()`
   - Insert into `access_users` table
   - Update `USER_PERMISSIONS` dict in `auth/jwt.py` (this is a runtime update; note that it won't persist across restarts without a proper persistence mechanism — for Phase 3, document this limitation)
   - Return success response

   **PUT /api/admin/users/{username}** — Update user (password, role, permissions)
   - Require admin role
   - Request body: `{password?, role?, permissions?}`
   - Update database and `USER_PERMISSIONS`

   **DELETE /api/admin/users/{username}** — Delete user
   - Require admin role
   - Prevent self-deletion
   - Delete from database and `USER_PERMISSIONS`

2. Add a new Pydantic model `AdminUserCreate` and `AdminUserUpdate` to `backend/models/schemas.py`:
   ```python
   class AdminUserCreate(BaseModel):
       username: str
       password: str
       role: str  # "admin" or "user"
       permissions: Optional[list] = None  # list of {account, holder, coefficient}
   ```

3. Create a helper function `require_admin()` in `backend/auth/jwt.py` that raises HTTPException(403) if user is not admin.

4. Update `backend/routes/admin.py` to use `require_admin()` dependency on all admin endpoints.

5. Update `backend/main.py` to ensure admin router is properly included (already done, but verify prefix).
</action>

<acceptance_criteria>
- `backend/routes/admin.py` contains at least 4 endpoint handlers: list_users, create_user, update_user, delete_user
- `backend/routes/admin.py` contains `from auth.jwt import require_admin`
- `backend/auth/jwt.py` contains `def require_admin(request: Request)` that checks `get_user_permissions(username)["type"] == "all"`
- `backend/models/schemas.py` contains `class AdminUserCreate(BaseModel)`
- `python3 -m py_compile backend/main.py backend/routes/admin.py backend/auth/jwt.py backend/models/schemas.py` exits 0
</acceptance_criteria>

---

## Wave 2: Shared Frontend Assets

### Task 2.1: Extract shared CSS to frontend/static/css/shared.css

<read_first>
- frontend/index.html (the `<style>` block and Tailwind config)
</read_first>

<action>
1. Create `frontend/static/css/shared.css`
2. Extract ALL custom CSS from `frontend/index.html` `<style type="text/tailwindcss">` and `<style>` blocks:
   - `@layer utilities` content (`.content-auto`, `.gradient-bg`, `.card-shadow`, `.hover-lift`)
   - All `@keyframes` definitions (`fadeIn`, `slideUp`, `bounceSubtle`, `spin`)
   - Utility classes (`.scrollbar-hide`, `.table-container`, `.filter-container`, `.stat-card`, `.loading-spinner`, `.modal-backdrop`, `.resizable-th`, `.resize-handle`, `.sortable-header`, `.sort-indicator`, `.nav-link`)
   - Custom flatpickr overrides (`#dateFilter`, `.flatpickr-calendar`, `.flatpickr-day`, `#portfolioTypeFilter`, `#accountFilter`, `#holderFilter`)

3. Add a comment header indicating this is shared CSS for all pages.

4. Keep Tailwind config inline in each HTML page (since it uses CDN and needs to be before Tailwind loads).
</action>

<acceptance_criteria>
- `frontend/static/css/shared.css` exists and contains `.gradient-bg` definition
- `frontend/static/css/shared.css` contains `@keyframes fadeIn`
- `frontend/static/css/shared.css` contains `.nav-link` definition
- `frontend/static/css/shared.css` contains `.stat-card` definition
- `frontend/static/css/shared.css` size is > 3KB (substantial content extracted)
</acceptance_criteria>

### Task 2.2: Create auth.js module

<read_first>
- frontend/index.html (the auth-related JavaScript: `setupAutoLogout`, `isLoggedIn`, `showLoginPage`, `showMainContent`, `logoutBtn` handler)
</read_first>

<action>
Create `frontend/static/js/auth.js` with the following functions:

```javascript
// Auth module — JWT handling, auto-logout, role checking

let tokenExpirationTimer = null;
const TOKEN_KEY = 'authToken';
const EXPIRES_KEY = 'tokenExpiresAt';
const USERNAME_KEY = 'username';
const ROLE_KEY = 'userRole';

function setupAutoLogout(expiresInSeconds) { ... }

function isLoggedIn() { ... }

function getAuthToken() { ... }

function getUserRole() { ... }

function isAdmin() {
    return getUserRole() === 'admin';
}

function requireAuth() {
    if (!isLoggedIn()) {
        window.location.href = '/login.html';
        return false;
    }
    return true;
}

function requireAdmin() {
    if (!requireAuth()) return false;
    if (!isAdmin()) {
        window.location.href = '/dashboard.html';
        return false;
    }
    return true;
}

function logout() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(EXPIRES_KEY);
    localStorage.removeItem(USERNAME_KEY);
    localStorage.removeItem(ROLE_KEY);
    if (tokenExpirationTimer) {
        clearTimeout(tokenExpirationTimer);
        tokenExpirationTimer = null;
    }
    window.location.href = '/login.html';
}

function saveAuth(token, expiresIn, username, role) { ... }
```

Include all logic from the original `index.html` auth section, adapted for module usage.
</action>

<acceptance_criteria>
- `frontend/static/js/auth.js` exists
- `frontend/static/js/auth.js` contains `function isLoggedIn()`
- `frontend/static/js/auth.js` contains `function isAdmin()`
- `frontend/static/js/auth.js` contains `function requireAuth()`
- `frontend/static/js/auth.js` contains `function requireAdmin()`
- `frontend/static/js/auth.js` contains `function logout()`
- `frontend/static/js/auth.js` contains `function saveAuth(`
</acceptance_criteria>

### Task 2.3: Create api.js module

<read_first>
- frontend/index.html (fetch wrappers: `fetchWithErrorHandling`, `parseResponse`, `detectApiBaseUrl`, `apiBaseUrl`)
</read_first>

<action>
Create `frontend/static/js/api.js` with:

```javascript
// API module — fetch wrappers and endpoint helpers

let apiBaseUrl = '';

async function detectApiBaseUrl() { ... }

async function fetchWithErrorHandling(endpoint, options = {}) {
    // Add Authorization header from localStorage
    // Add Content-Type: application/json for POST/PUT
    // Throw on non-OK
    // Return response
}

async function parseResponse(response) {
    // Parse JSON, handle non-JSON gracefully
    // Return parsed data
}

async function apiGet(endpoint) { ... }
async function apiPost(endpoint, body) { ... }
async function apiPut(endpoint, body) { ... }
async function apiDelete(endpoint) { ... }

// Admin API helpers
async function getUsers() { return apiGet('/api/admin/users'); }
async function createUser(userData) { return apiPost('/api/admin/users', userData); }
async function updateUser(username, userData) { return apiPut(`/api/admin/users/${username}`, userData); }
async function deleteUser(username) { return apiDelete(`/api/admin/users/${username}`); }
```

Include all logic from original `index.html` fetch patterns.
</action>

<acceptance_criteria>
- `frontend/static/js/api.js` exists
- `frontend/static/js/api.js` contains `function fetchWithErrorHandling(`
- `frontend/static/js/api.js` contains `function parseResponse(`
- `frontend/static/js/api.js` contains `async function apiGet(`
- `frontend/static/js/api.js` contains `async function createUser(`
- `frontend/static/js/api.js` contains `async function deleteUser(`
</acceptance_criteria>

---

## Wave 3: Core Pages

### Task 3.1: Create login.html

<read_first>
- frontend/index.html (the login page section: `<div id="loginPage">` and its JavaScript)
- frontend/static/js/auth.js
- frontend/static/js/api.js
</read_first>

<action>
Create `frontend/login.html`:

1. **Head:**
   - Meta charset, viewport
   - Title: "登录 - 数据分析"
   - Load Tailwind CDN only (NO Chart.js, NO Flatpickr, NO Moment.js)
   - Load Font Awesome CDN
   - Inline Tailwind config (same as original)
   - Link shared.css: `<link rel="stylesheet" href="/static/css/shared.css">`

2. **Body:**
   - Single centered card with login form (same structure as original loginPage)
   - Username input, password input, login button, error display
   - No navigation bar, no sidebar
   - Clean white card on gray-50 background

3. **Scripts (at bottom):**
   - Load `auth.js`
   - Load `api.js`
   - Inline script for login page initialization:
     ```javascript
     document.addEventListener('DOMContentLoaded', function() {
         // If already logged in, redirect to dashboard
         if (isLoggedIn()) {
             window.location.href = '/dashboard.html';
             return;
         }
         // Setup login form handler
         document.getElementById('loginBtn').addEventListener('click', async function() {
             // Same logic as original index.html login handler
             // On success: saveAuth(token, expiresIn, username, role)
             // Then redirect to /dashboard.html
         });
     });
     ```

4. Do NOT include any investment-related HTML, charts, or filters.
</action>

<acceptance_criteria>
- `frontend/login.html` exists and is valid HTML
- `frontend/login.html` does NOT contain `chart.js` (grep returns 0 matches)
- `frontend/login.html` does NOT contain `flatpickr` (grep returns 0 matches)
- `frontend/login.html` contains `<script src="/static/js/auth.js">`
- `frontend/login.html` contains `<script src="/static/js/api.js">`
- `frontend/login.html` contains a form with id `loginForm`
- `frontend/login.html` contains `window.location.href = '/dashboard.html'` for redirect after login
- `frontend/login.html` contains redirect to dashboard if already logged in
</acceptance_criteria>

### Task 3.2: Create dashboard.html

<read_first>
- frontend/index.html (ALL content from `<div id="mainContent">` through all JavaScript)
- frontend/static/js/auth.js
- frontend/static/js/api.js
</read_first>

<action>
Create `frontend/dashboard.html`:

1. **Head:**
   - Same CDN imports as original (Tailwind, Font Awesome, Chart.js, Moment.js, Flatpickr)
   - Inline Tailwind config
   - Link shared.css

2. **Body:**
   - Navigation bar (same as original mainContent nav)
   - Filter section with date, portfolio type, account, holder dropdowns
   - Investment detail table section
   - Investment returns chart section
   - Statistics cards section
   - Loading, error, empty states

3. **Scripts:**
   - Load `auth.js` — call `requireAuth()` at page load
   - Load `api.js`
   - Inline all the investment-related JavaScript from original index.html:
     - `initializePage()`, `setLatestDateAsDefault()`
     - `populateDropdowns()`
     - `getFiltersByDate()`
     - `setupEventListeners()`
     - `renderTable()`, `renderStatistics()`, `renderChart()`
     - All data fetching and rendering logic
   - Adapt all DOM queries to match dashboard.html element IDs
   - Add logout button handler that calls `logout()` from auth.js

4. Keep ALL existing functionality: filters, sorting, table rendering, chart rendering, statistics calculation, flatpickr integration with trade date highlighting.
</action>

<acceptance_criteria>
- `frontend/dashboard.html` exists and is valid HTML
- `frontend/dashboard.html` contains `<script src="/static/js/auth.js">`
- `frontend/dashboard.html` contains `<script src="/static/js/api.js">`
- `frontend/dashboard.html` contains `requireAuth()` call
- `frontend/dashboard.html` contains `chart.js` CDN import
- `frontend/dashboard.html` contains `flatpickr` CDN import
- `frontend/dashboard.html` contains filter elements: `dateFilter`, `portfolioTypeFilter`, `accountFilter`, `holderFilter`
- `frontend/dashboard.html` contains table rendering logic
- `frontend/dashboard.html` contains Chart.js chart initialization
- `frontend/dashboard.html` is > 500 lines (substantial migration of original content)
</acceptance_criteria>

---

## Wave 4: Admin, Reports, and JS Modules

### Task 4.1: Create admin.html

<read_first>
- frontend/static/js/auth.js
- frontend/static/js/api.js
- frontend/index.html (nav bar structure for reference)
- .planning/phases/03-frontend-multi-page-migration/03-CONTEXT.md (admin decisions)
</read_first>

<action>
Create `frontend/admin.html`:

1. **Head:**
   - Tailwind CDN, Font Awesome CDN
   - Inline Tailwind config
   - Link shared.css
   - NO Chart.js needed

2. **Body:**
   - Navigation bar (same structure as dashboard, with "用户管理" link active)
   - Admin content area:

   **User List Section:**
   - Table with columns: 用户名, 角色, 权限数量, 操作 (编辑/删除)
   - "添加用户" button opening a modal/form

   **Add/Edit User Modal:**
   - Form fields: 用户名, 密码, 角色 (下拉: admin/user)
   - Permission configuration section:
     - Dynamic rows for account/holder/coefficient
     - "添加权限" button to add more rows
     - Each row: 账户 (input), 持有人 (input), 系数 (number input 0-1)
   - Save/Cancel buttons

   **Delete Confirmation:**
   - Modal with "确定要删除用户 {username} 吗？此操作不可撤销。"
   - Confirm/Cancel buttons

3. **Scripts:**
   - Load `auth.js` — call `requireAdmin()` at page load (redirects non-admin to dashboard)
   - Load `api.js`
   - Inline admin page JavaScript:
     - `loadUsers()` — fetch and render user list
     - `showAddUserModal()`, `showEditUserModal(username)`
     - `saveUser()`, `deleteUser(username)`
     - `renderUserTable(users)`
     - Permission row add/remove handlers
</action>

<acceptance_criteria>
- `frontend/admin.html` exists and is valid HTML
- `frontend/admin.html` contains `<script src="/static/js/auth.js">`
- `frontend/admin.html` contains `requireAdmin()` call
- `frontend/admin.html` contains a table for user listing
- `frontend/admin.html` contains an "添加用户" button or form
- `frontend/admin.html` contains permission configuration form (account, holder, coefficient inputs)
- `frontend/admin.html` contains delete confirmation logic
- `frontend/admin.html` uses `apiGet('/api/admin/users')` or similar API call
</acceptance_criteria>

### Task 4.2: Create reports.html

<read_first>
- frontend/static/js/auth.js
- frontend/index.html (nav structure)
</read_first>

<action>
Create `frontend/reports.html`:

1. **Head:**
   - Tailwind CDN, Font Awesome CDN
   - Inline Tailwind config
   - Link shared.css
   - NO Chart.js

2. **Body:**
   - Navigation bar (same as dashboard, with "报表" link active)
   - Content area with placeholder sections:
     - "数据导出" section with export buttons (Excel, CSV)
     - "批量操作" section with placeholder batch job controls
     - Each section in a card with descriptive text
   - Include a note that full export functionality will be implemented in a future phase

3. **Scripts:**
   - Load `auth.js` — call `requireAuth()` at page load
   - Minimal inline script for any interactive elements
</action>

<acceptance_criteria>
- `frontend/reports.html` exists and is valid HTML
- `frontend/reports.html` contains `<script src="/static/js/auth.js">`
- `frontend/reports.html` contains `requireAuth()` call
- `frontend/reports.html` contains "数据导出" section
- `frontend/reports.html` contains "批量操作" section
</acceptance_criteria>

### Task 4.3: Create charts.js, tables.js, filters.js modules

<read_first>
- frontend/index.html (all JavaScript functions related to charts, tables, and filters)
- frontend/dashboard.html (after it's created in Task 3.2)
</read_first>

<action>
Extract remaining inline JavaScript from dashboard.html into separate modules:

1. **Create `frontend/static/js/filters.js`:**
   - `populateDropdowns(data)`
   - `getFiltersByDate(date, portfolioType)`
   - `setupEventListeners()`
   - All filter-related state and handlers

2. **Create `frontend/static/js/tables.js`:**
   - `renderTable(data)`
   - `renderStatistics(data)`
   - `sortTable(field)`
   - `formatNumber(value)`
   - All table rendering and sorting logic

3. **Create `frontend/static/js/charts.js`:**
   - Chart.js chart initialization and update functions
   - `renderChart(data)`
   - `updateChart(data)`
   - Chart configuration (colors, axes, tooltips)

4. Update `frontend/dashboard.html` to load these modules instead of inline scripts.

5. Ensure global variables needed across modules are properly managed (e.g., `allData`, `currentFilteredData`).
</action>

<acceptance_criteria>
- `frontend/static/js/filters.js` exists and contains `function populateDropdowns(`
- `frontend/static/js/tables.js` exists and contains `function renderTable(`
- `frontend/static/js/charts.js` exists and contains `function renderChart(` or Chart.js usage
- `frontend/dashboard.html` loads all three modules via `<script src="...">`
- `frontend/dashboard.html` no longer contains the extracted functions inline
</acceptance_criteria>

### Task 4.4: Update or remove old index.html

<read_first>
- frontend/index.html
- frontend/login.html
- frontend/dashboard.html
</read_first>

<action>
1. After login.html and dashboard.html are working, update `frontend/index.html` to be a redirect page:
   ```html
   <!DOCTYPE html>
   <html>
   <head>
       <meta http-equiv="refresh" content="0; url=/login.html">
       <script>window.location.href = '/login.html';</script>
   </head>
   <body>Redirecting...</body>
   </html>
   ```

2. OR rename `frontend/index.html` to `frontend/index.html.bak` as backup and let the root redirect handle it.

3. Ensure the old index.html doesn't conflict with new pages.
</action>

<acceptance_criteria>
- Old `frontend/index.html` is either a redirect page or renamed to `.bak`
- Accessing `/` redirects to `/login.html`
</acceptance_criteria>

---

## Verification Criteria

After all waves complete, verify:

1. **Backend compilation:** `python3 -m py_compile backend/main.py backend/routes/*.py backend/auth/*.py backend/models/*.py backend/db/*.py` — all pass
2. **Frontend files exist:** All 4 HTML files and 5 JS files and 1 CSS file exist
3. **Login page loads without Chart.js:** `grep -c "chart.js" frontend/login.html` == 0
4. **Dashboard page has Chart.js:** `grep -c "chart.js" frontend/dashboard.html` >= 1
5. **Auth guards present:** `grep -c "requireAuth" frontend/dashboard.html frontend/reports.html` >= 2
6. **Admin guard present:** `grep -c "requireAdmin" frontend/admin.html` >= 1
7. **JS modules exist:** `ls frontend/static/js/*.js | wc -l` >= 5
8. **Shared CSS exists:** `test -f frontend/static/css/shared.css`
9. **Admin API endpoints exist:** `grep -c "def " backend/routes/admin.py` >= 4

## must_haves (Goal-Backward Verification)

| # | Must Have | How Verified |
|---|-----------|-------------|
| 1 | Login page standalone, no Chart.js | grep login.html for chart.js → 0 |
| 2 | Dashboard has all charts, tables, filters | dashboard.html contains chart.js, flatpickr, table rendering |
| 3 | Admin page admin-only | admin.html calls requireAdmin() |
| 4 | Reports page exists | reports.html exists with export section |
| 5 | JS modules split | 5+ files in frontend/static/js/ |
| 6 | Auth redirect on protected pages | requireAuth() in dashboard, reports |
| 7 | Refresh preserves login | auth.js reads localStorage token on load |
| 8 | All existing functionality preserved | dashboard.html contains all original interactive elements |
| 9 | Admin CRUD APIs work | admin.py has 4+ endpoints, py_compile passes |
