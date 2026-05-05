---
phase: 03-frontend-multi-page-migration
reviewed: 2026-05-05T21:15:00Z
depth: standard
files_reviewed: 19
files_reviewed_list:
  - backend/auth/jwt.py
  - backend/db/connection.py
  - backend/main.py
  - backend/models/schemas.py
  - backend/routes/admin.py
  - backend/routes/auth.py
  - backend/routes/investments.py
  - frontend/admin.html
  - frontend/dashboard.html
  - frontend/index.html
  - frontend/login.html
  - frontend/reports.html
  - frontend/static/css/shared.css
  - frontend/static/js/api.js
  - frontend/static/js/auth.js
  - frontend/static/js/charts.js
  - frontend/static/js/filters.js
  - frontend/static/js/tables.js
findings:
  critical: 1
  warning: 7
  info: 4
  total: 12
status: issues_found
---

# Phase 03: Frontend Multi-page Migration - Code Review Report

**Reviewed:** 2026-05-05T21:15:00Z
**Depth:** standard
**Files Reviewed:** 19
**Status:** issues_found

## Summary

This review covers the multi-page frontend migration of the Household Assets investment dashboard. The codebase has been successfully refactored from a single-page application to a multi-page structure with proper routing. While the overall architecture is sound, several issues were identified related to security, code duplication, and functionality gaps.

---

## Critical Issues

### CR-01: User Permission Data Stored in Memory (Not Persisted)

**File:** `backend/auth/jwt.py`, `backend/routes/admin.py`
**Lines:** `jwt.py:22-35`, `admin.py:72-91`

**Issue:** User permissions are stored in the `USER_PERMISSIONS` dictionary in memory. When the server restarts, any changes made via the admin panel are lost. Additionally, permissions are only loaded once at module import time.

**Root Cause:** The `USER_PERMISSIONS` dictionary is a module-level variable that gets modified in the admin routes but never persisted to a database.

**Impact:**
- Permission changes are not durable across server restarts
- Multi-worker deployments will have inconsistent permission states
- Data loss risk for user management changes

**Fix:**
```python
# In backend/auth/jwt.py - add functions to load/save permissions from database
def load_user_permissions():
    """Load permissions from database"""
    conn = get_db_connection()
    try:
        cursor = conn.cursor(dictionary=True)
        # You'll need to create a proper permissions table
        cursor.execute("SELECT username, permission_data FROM user_permissions")
        rows = cursor.fetchall()
        permissions = {}
        for row in rows:
            permissions[row["username"]] = json.loads(row["permission_data"])
        return permissions
    finally:
        conn.close()

# Initialize from database
USER_PERMISSIONS = load_user_permissions()

def save_user_permissions():
    """Save permissions to database"""
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        for username, perms in USER_PERMISSIONS.items():
            cursor.execute(
                "REPLACE INTO user_permissions (username, permission_data) VALUES (%s, %s)",
                (username, json.dumps(perms))
            )
        conn.commit()
    finally:
        conn.close()

# In backend/routes/admin.py - call save_user_permissions() after modifications
```

---

## Warnings

### WR-01: XSS Vulnerability in Dashboard Data Rendering

**File:** `frontend/dashboard.html`
**Lines:** `726-734`

**Issue:** User data is rendered directly into the DOM using `innerHTML` without proper sanitization.

**Code:**
```javascript
sortedData.forEach(item => {
    const row = document.createElement('tr');
    row.innerHTML = `
        <td class="px-4 py-3 whitespace-nowrap text-sm text-gray-900">${item['账户']}</td>
        <td class="px-4 py-3 whitespace-nowrap text-sm text-gray-900">${item['持有人']}</td>
        ...
    `;
});
```

**Impact:** Malicious data in the database could execute arbitrary JavaScript in users' browsers.

**Fix:**
```javascript
// Create text nodes instead of using innerHTML
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// Usage:
row.innerHTML = `
    <td class="px-4 py-3 whitespace-nowrap text-sm text-gray-900">${escapeHtml(item['账户'])}</td>
    ...
`;
```

### WR-02: Missing `api/investment-data` Endpoint

**File:** `frontend/static/js/api.js`, `backend/routes/investments.py`
**Lines:** `api.js:162-166`

**Issue:** The frontend has a `getInvestmentData()` function that calls `/api/investment-data`, but this endpoint doesn't exist in the backend.

**Impact:** This function cannot be used without backend implementation.

**Fix:** Either implement the missing endpoint or remove the unused function. The existing `/api/data` endpoint seems to provide the same functionality.

### WR-03: Missing Error Handling in Login Role Assignment

**File:** `frontend/login.html`
**Lines:** `107`

**Issue:** The login code assumes `data.data.role` exists without checking.

**Code:**
```javascript
const role = data.data.role || 'user'; // This could fail if data.data is undefined
```

**Impact:** If the backend response format changes, login could break unexpectedly.

**Fix:**
```javascript
const tokenData = data.data || {};
const expiresIn = tokenData.expires_in || 3600;
const role = tokenData.role || 'user';
const username = tokenData.username || '';
```

### WR-04: Admin User Creation Doesn't Validate Required Fields

**File:** `backend/routes/admin.py`, `backend/models/schemas.py`
**Lines:** `admin.py:51-91`, `schemas.py:55-61`

**Issue:** The `AdminUserCreate` schema doesn't validate that `permissions` are provided when `role="user"`, and it doesn't validate that permissions have the required fields (`account`, `holder`, `coefficient`).

**Impact:** Could create users with invalid permission configurations.

**Fix:**
```python
# In backend/models/schemas.py
class PermissionEntry(BaseModel):
    account: str
    holder: str
    coefficient: float = 1.0

class AdminUserCreate(BaseModel):
    username: str
    password: str
    role: str  # "admin" or "user"
    permissions: Optional[List[PermissionEntry]] = None
    
    @root_validator
    def check_permissions(cls, values):
        role = values.get('role')
        permissions = values.get('permissions')
        if role == 'user' and not permissions:
            raise ValueError('permissions are required for user role')
        return values
```

### WR-05: Dashboard HTML Contains Duplicate Event Listeners

**File:** `frontend/dashboard.html`
**Lines:** Multiple places

**Issue:** The dashboard has inline script code that duplicates functionality from the extracted `filters.js`, `charts.js`, and `tables.js` files. The `setupEventListeners()` function is defined but never called.

**Impact:** Code is confusing and could lead to conflicts or double-registration of events.

**Fix:** Remove duplicate inline code and properly initialize the extracted modules.

### WR-06: Dashboard Initialization Logic Has Timing Issues

**File:** `frontend/dashboard.html`
**Lines:** `644-664`

**Issue:** The DOMContentLoaded listener and IIFE both try to initialize the page, potentially creating race conditions.

**Code:**
```javascript
// Inline:
document.addEventListener('DOMContentLoaded', async function () { ... });

// Later:
<script>
document.addEventListener('DOMContentLoaded', function() {
    if (!requireAuth()) {
        return;
    }
    initializePage();
});
</script>
```

**Impact:** Functions could be called twice or in the wrong order.

**Fix:** Consolidate initialization into a single location.

### WR-07: Extracted JS Modules Have Unmet Dependencies on Global Variables

**Files:** `frontend/static/js/charts.js`, `frontend/static/js/tables.js`, `frontend/static/js/filters.js`

**Issue:** The extracted modules reference global variables (`currentFilteredData`, `window.currentStats`, `originalDropdownData`, etc.) that are only defined in the dashboard HTML.

**Impact:** These modules can't be used independently and are tightly coupled to the dashboard page.

**Fix:** Refactor to use proper module patterns with dependency injection.

```javascript
// Example:
function createTableManager(options) {
    const { currentFilteredData, currentStats } = options;
    
    return {
        updateTable: function(data) { ... },
        sortAndDisplayData: function() { ... }
    };
}
```

---

## Info

### IN-01: Inconsistent API Endpoint Naming

**File:** `backend/routes/investments.py`
**Lines:** `360`

**Issue:** One endpoint uses Chinese characters in the path: `/api/daily-收益` (收益 means "profit").

**Suggestion:** Use English for all API paths for consistency:
```python
@router.post("/api/daily-profits", ...)
```

### IN-02: Missing Type Hints in Some Functions

**File:** `backend/routes/investments.py`
**Lines:** `22-37`

**Suggestion:** Add type hints to all functions for better IDE support and type safety.

```python
def safe_float(value: Any, default: float = 0.0) -> float:
    ...

def validate_date_format(date_str: str) -> bool:
    ...
```

### IN-03: Hardcoded Tailwind Config in Every HTML File

**Files:** All HTML files

**Suggestion:** Extract the Tailwind config to a shared JS file.

```javascript
// frontend/static/js/tailwind-config.js
tailwind.config = {
    theme: {
        extend: {
            colors: {
                primary: '#1e40af',
                secondary: '#3b82f6',
                ...
            }
        }
    }
};
```

### IN-04: Dashboard Page Still Contains Most Logic Inline

**File:** `frontend/dashboard.html`
**Lines:** Entire file

**Suggestion:** Complete the refactoring by moving all remaining inline JavaScript to appropriate module files.

---

_Reviewed: 2026-05-05T21:15:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
