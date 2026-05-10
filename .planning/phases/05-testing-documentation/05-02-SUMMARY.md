---
phase: 05-testing-documentation
plan: 05-02
subsystem: testing
tags: [pytest, fastapi, unittest.mock, jwt, passlib]

# Dependency graph
requires:
  - phase: 05-01
    provides: pytest.ini, conftest.py fixtures (client, mock_db, auth headers)
provides:
  - tests/test_auth.py with 11 passing tests for login, JWT, /me, register, change-password
  - tests/test_investments.py with 7 passing tests for init, data query, daily-收益, validation
  - 18 total API tests covering auth and investment endpoints
affects:
  - 05-03
  - 05-04

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Mock get_db_connection across route modules via conftest.py mock_db fixture"
    - "Patch pwd_context.verify for bypassing bcrypt in auth tests"
    - "Use fetchall.side_effect for multi-query endpoint mocking"

key-files:
  created:
    - tests/test_auth.py
    - tests/test_investments.py
  modified: []

key-decisions:
  - "Adapted test_stats_endpoint to use existing /api/daily-收益 instead of non-existent /api/stats"

patterns-established:
  - "Auth tests: patch pwd_context.verify to avoid real bcrypt verification"
  - "Investment tests: side_effect on fetchall for endpoints with multiple DB queries"

requirements-completed: [TEST-02, TEST-03]

# Metrics
duration: 3m 15s
completed: 2026-05-10
---

# Phase 05 Plan 02: Auth and Investment API Tests Summary

**18 passing pytest cases covering authentication (login, JWT, register, change-password, /me) and investment data (init, query, daily-收益, validation) endpoints with mocked MySQL**

## Performance

- **Duration:** 3m 15s
- **Started:** 2026-05-10T13:58:23Z
- **Completed:** 2026-05-10T14:01:38Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments

- 11 auth endpoint tests (login success/failure, JWT expiry/invalid, /me, register admin-only, change-password)
- 7 investment endpoint tests (init admin/restricted, data query with filters, unauthenticated rejection, daily-收益 stats, invalid date validation, future date empty result)
- All tests use mock_db fixture -- zero real MySQL dependencies during test runs

## Task Commits

Each task was committed atomically:

1. **Task 1: Write tests/test_auth.py** - `85d3afb` (test)
2. **Task 2: Write tests/test_investments.py** - `757580b` (test)

## Files Created/Modified

- `tests/test_auth.py` - 11 tests for /api/login, /api/me, /api/register, /api/change-password, JWT validation
- `tests/test_investments.py` - 7 tests for /api/init, /api/data, /api/daily-收益, input validation

## Decisions Made

- Adapted `test_stats_endpoint` to use existing `/api/daily-收益` endpoint rather than `/api/stats` which does not exist in the codebase

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed role assertion in test_get_current_user_info**
- **Found during:** Task 1 (Write tests/test_auth.py)
- **Issue:** Test expected `data["data"]["role"] == "admin"` but backend returns permission `type` field which is `"all"` for admin users
- **Fix:** Changed assertion to `data["data"]["role"] == "all"`
- **Files modified:** `tests/test_auth.py`
- **Verification:** `pytest tests/test_auth.py -q` passes
- **Committed in:** `85d3afb`

**2. [Rule 1 - Bug] Fixed bcrypt hash length in change-password tests**
- **Found during:** Task 1 (Write tests/test_auth.py)
- **Issue:** Test hash was 61 characters; backend checks `len(user["密码"]) != 60` to branch between plaintext and hashed password handling. 61-char hash fell into the plaintext branch, causing "旧密码不正确" error.
- **Fix:** Trimmed test hash to exactly 60 characters (`$2b$12$testhashvaluefortestpurposesonly123456789012345678901`)
- **Files modified:** `tests/test_auth.py`
- **Verification:** `pytest tests/test_auth.py::TestChangePassword -q` passes
- **Committed in:** `85d3afb`

**3. [Rule 3 - Blocking] Replaced non-existent /api/stats endpoint in test_stats_endpoint**
- **Found during:** Task 2 (Write tests/test_investments.py)
- **Issue:** Plan specified `POST /api/stats` which returns 404; no such endpoint exists in backend/routes/investments.py or admin.py
- **Fix:** Changed test to use existing `POST /api/daily-收益` endpoint and adjusted mock_db setup (side_effect for date query + profit query)
- **Files modified:** `tests/test_investments.py`
- **Verification:** `pytest tests/test_investments.py -q` passes
- **Committed in:** `757580b`

---

**Total deviations:** 3 auto-fixed (2 bugs, 1 blocking)
**Impact on plan:** All auto-fixes necessary for tests to pass against actual backend behavior. No scope creep.

## Issues Encountered

None beyond the auto-fixed deviations above.

## Known Stubs

None -- all tests are fully wired with mock data and assert real endpoint behavior.

## Threat Flags

None -- no new network endpoints, auth paths, file access patterns, or schema changes introduced.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Auth and investment test foundation is solid
- Ready for Plan 05-03 (additional endpoint tests) and 05-04 (admin access control tests)
- mock_db fixture pattern established and reusable

---
*Phase: 05-testing-documentation*
*Completed: 2026-05-10*

## Self-Check: PASSED

- tests/test_auth.py exists
- tests/test_investments.py exists
- 05-02-SUMMARY.md exists
- Commit 85d3afb found
- Commit 757580b found
- pytest tests/test_auth.py tests/test_investments.py -q exits 0 with 18 passing tests
