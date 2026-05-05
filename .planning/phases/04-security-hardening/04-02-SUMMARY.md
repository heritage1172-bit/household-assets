---
phase: 04-security-hardening
plan: 02
subsystem: api
tags: [fastapi, slowapi, pydantic, rate-limiting, input-validation, frontend-validation]

requires:
  - phase: 04-01
    provides: SecurityHeadersMiddleware, slowapi Limiter, rate limit exception handler
provides:
  - Rate limit decorators on /api/login and /api/change-password (5/minute per IP)
  - Pydantic Field validators on all request models (password length, date format, coefficient range, role enum)
  - Frontend password length validation on login and admin forms
  - Frontend coefficient range validation on admin permission form
  - HTTP 429 error handling with Retry-After in api.js
affects:
  - 04-03-PLAN.md (input validation layer now enforced)

tech-stack:
  added: []
  patterns:
    - TDD cycle for Pydantic validators (RED test -> GREEN implementation)
    - FastAPI decorator stacking: @limiter.limit before @router.post
    - Dual validation (frontend UX + backend enforcement)

key-files:
  created:
    - backend/tests/test_schemas_validation.py
  modified:
    - backend/routes/auth.py
    - backend/models/schemas.py
    - frontend/login.html
    - frontend/admin.html
    - frontend/static/js/api.js

key-decisions:
  - "Date validation requires both regex pattern AND calendar validation via datetime.strptime — regex alone accepts invalid dates like 2024-13-01"
  - "Pydantic v2 field_validator used for calendar date checks; Field(pattern=...) used for format checks"
  - "Frontend validation is UX-only and does not replace backend enforcement per D-07"

patterns-established:
  - "TDD for schema validation: write failing test, add validator, verify pass"
  - "Rate limit decorators stacked immediately above route decorators"
  - "Frontend forms validate before API call for better UX; backend is source of truth"

requirements-completed:
  - API-08
  - SEC-02
  - SEC-03

duration: 4min
completed: 2026-05-05
---

# Phase 04 Plan 02: Route-Level Rate Limiting and Input Validation Summary

**Rate-limited auth endpoints with per-IP 5/minute caps, comprehensive Pydantic validators on all request models, and frontend form validation for passwords and coefficients**

## Performance

- **Duration:** 4 min
- **Started:** 2026-05-05T15:21:19Z
- **Completed:** 2026-05-05T15:25:26Z
- **Tasks:** 3
- **Files modified:** 6

## Accomplishments

- Applied `@limiter.limit("5/minute")` to `/api/login` and `/api/change-password` endpoints
- Added Pydantic `Field` validators to all request models: password min_length=8, date regex+calendar validation, coefficient ge=0.0/le=1.0, role pattern `^(admin|user)$`
- Added frontend password length validation (min 8 chars) on login and admin forms
- Added frontend coefficient range validation (0-1) on admin permission form
- Added HTTP 429 handling in `api.js` with user-friendly Chinese message and Retry-After display
- Created first automated test file (`backend/tests/test_schemas_validation.py`) with 5 validation test cases

## Task Commits

Each task was committed atomically:

1. **Task 1: Add rate limiting to auth endpoints** - `603ef97` (feat)
2. **Task 2: Add Pydantic validators (TDD)** - `7307290` (test, RED), `0c0b6d2` (feat, GREEN)
3. **Task 3: Add frontend validation and rate limit error handling** - `0f96031` (feat)

**Plan metadata:** `04-02` (route-level rate limiting and input validation)

## Files Created/Modified

- `backend/routes/auth.py` - Added `@limiter.limit("5/minute")` decorators on login and change-password; imported limiter from middleware.security
- `backend/models/schemas.py` - Added `Field(...)` validators to all models: `LoginModel`, `DateParam`, `FilterParams`, `AccountParam`, `DateRangeParam`, `PasswordChangeModel`, `PermissionEntry`, `AdminUserCreate`, `AdminUserUpdate`
- `backend/tests/test_schemas_validation.py` - 5 TDD test cases covering password length, date validity, coefficient range, and role enum
- `frontend/login.html` - `minlength="8"` on password input, JS length check before API call
- `frontend/admin.html` - `minlength="8"` on password input, coefficient range validation with `hasInvalidCoeff` flag
- `frontend/static/js/api.js` - HTTP 429 detection with `Retry-After` header extraction and Chinese error message

## Decisions Made

- Followed plan exactly for rate limiting scope (auth endpoints only, 5/minute per IP)
- Added calendar date validation beyond regex pattern because `2024-13-01` passes `^\d{4}-\d{2}-\d{2}$` but is not a real date
- Used Pydantic v2 `field_validator` for calendar checks and `Field(pattern=...)` for format checks

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Date regex pattern accepts invalid calendar dates**
- **Found during:** Task 2 (Pydantic validators GREEN phase)
- **Issue:** `Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")` accepts `2024-13-01` (month 13 doesn't exist). The test `test_date_invalid_month` failed because regex alone cannot validate calendar correctness.
- **Fix:** Added `@field_validator` methods on `DateParam`, `FilterParams`, and `DateRangeParam` that call `datetime.strptime(v, "%Y-%m-%d")` to verify the date is actually valid on the calendar.
- **Files modified:** `backend/models/schemas.py`
- **Verification:** All 5 TDD tests pass after fix
- **Committed in:** `0c0b6d2` (Task 2 GREEN commit)

---

**Total deviations:** 1 auto-fixed (1 bug)
**Impact on plan:** Minor — the plan specified `pattern=r"^\d{4}-\d{2}-\d{2}$"` for date validation, but this is insufficient for calendar correctness. The `@field_validator` addition is a necessary correctness fix, not scope creep.

## Issues Encountered

- `python` command not found in environment; used `python3` for all verification commands. This is a local environment quirk, not a code issue.

## Known Stubs

None. All components are fully implemented and functional.

## Threat Flags

None. All security surface introduced in this plan is explicitly covered by the threat model in 04-02-PLAN.md.

## Next Phase Readiness

- **04-03 (Input Sanitization / SQL Injection Audit):** Ready. Pydantic validators are in place; next phase can focus on query-level safety and additional sanitization.

---
*Phase: 04-security-hardening*
*Completed: 2026-05-05*
