---
phase: 05-testing-documentation
reviewed: 2026-05-10T22:30:00Z
depth: standard
files_reviewed: 12
files_reviewed_list:
  - pytest.ini
  - tests/conftest.py
  - tests/test_dummy.py
  - requirements.txt
  - tests/test_auth.py
  - tests/test_investments.py
  - tests/test_admin.py
  - tests/test_middleware.py
  - tests/test_health.py
  - README.md
  - DEPLOYMENT.md
  - API.md
  - .github/workflows/test.yml
findings:
  critical: 0
  warning: 5
  info: 6
  total: 11
status: issues_found
---

# Phase 05: Code Review Report

**Reviewed:** 2026-05-10T22:30:00Z
**Depth:** standard
**Files Reviewed:** 12
**Status:** issues_found

## Summary

Reviewed the test suite, CI workflow, requirements, and documentation artifacts for the Household Assets project. The tests provide good coverage of auth, investments, admin, middleware, and health endpoints. However, several documentation files contain endpoint paths and response shapes that do not match the actual backend implementation. One middleware test has a tautological assertion that can never fail, and the README documents a pytest plugin that is not declared in `requirements.txt`.

No critical security vulnerabilities were found in the reviewed files.

## Critical Issues

None.

## Warnings

### WR-01: Rate-limit test never verifies 429 behavior

**File:** `tests/test_middleware.py:29-51`
**Issue:** `test_rate_limit_enforced_when_enabled` claims to verify that rate limiting returns 429, but it sends only 2 requests to `/api/login`, which has a 5/minute limit. Two requests can never exhaust the bucket, so both responses will always be 401. The assertion `resp.status_code in (401, 429)` is a tautology — the test cannot fail and does not actually exercise rate limiting.
**Fix:** Send 6+ rapid requests and assert that at least one returns 429, or mock the limiter storage to simulate exhaustion.

### WR-02: Global limiter singleton mutated without restoration

**File:** `tests/test_middleware.py:36-47`
**Issue:** The test sets `original_limiter.enabled = True` on the module-level `limiter` object imported from `middleware.security`. It later restores `app.state.limiter` to a disabled instance, but it never restores `original_limiter.enabled` to its prior value. If any subsequent code checks `middleware.security.limiter.enabled` directly, it will see an unexpectedly enabled limiter.
**Fix:**
```python
original_enabled = original_limiter.enabled
try:
    original_limiter.enabled = True
    # ... test code ...
finally:
    original_limiter.enabled = original_enabled
```

### WR-03: README documents pytest-cov but dependency is missing

**File:** `README.md:136-137`
**Issue:** The README instructs users to run `pytest --cov=backend --cov-report=term-missing`, but `pytest-cov` is not listed in `requirements.txt`. Following this instruction results in `ERROR: unrecognized arguments: --cov=backend`.
**Fix:** Add `pytest-cov` to `requirements.txt`, or remove the coverage command example from the README.

### WR-04: API.md documents non-existent endpoints

**File:** `API.md`
**Issue:** API.md documents four endpoints that do not exist in the backend:

| Documented endpoint | Actual backend endpoint |
|---------------------|------------------------|
| `POST /api/stats` | `POST /api/daily-收益` |
| `GET /api/dates` | `GET /api/available-dates` and `POST /api/filters-by-date` |
| `POST /api/accounts` | `POST /api/holders-by-account` |
| `GET /api/portfolio-types` | Not implemented (returned by `/api/init`) |

This misleads API consumers and breaks client code written against the documented contract.
**Fix:** Update `API.md` to match the actual route definitions in `backend/routes/investments.py`.

### WR-05: API.md auth response role values mismatch backend

**File:** `API.md:38-44, 70-79`
**Issue:** The login (`POST /api/login`) and user-info (`GET /api/me`) response examples show `"role": "admin"`, but the backend returns `user_perms["type"]` which is `"all"` for administrators. The admin list endpoint (`GET /api/admin/users`) correctly maps `"all"` to `"admin"`, but the auth endpoints do not. API consumers parsing `"role"` will see unexpected values.
**Fix:** Change the login and `/api/me` response examples in `API.md` to show `"role": "all"` (or update the backend to normalize the role string).

## Info

### IN-01: Misleading test name

**File:** `tests/test_investments.py:81`
**Issue:** `test_future_date_rejected` implies future dates are rejected with an error status, but the endpoint returns HTTP 200 with an empty list. The docstring clarifies the behavior, but the test name is confusing for maintainers.
**Fix:** Rename to `test_future_date_returns_empty`.

### IN-02: Shallow copy of nested permissions dict

**File:** `tests/conftest.py:91-108`
**Issue:** `dict(USER_PERMISSIONS)` copies only the top-level dictionary. The nested dicts and lists inside (e.g., `allowed_combinations`) are shared references. A test that mutates a nested structure would leak changes into the original global state.
**Fix:** Use `copy.deepcopy(USER_PERMISSIONS)` instead of `dict(USER_PERMISSIONS)`.

### IN-03: README shows backend/tests as discovered but pytest.ini excludes it

**File:** `README.md:83, 102`
**Issue:** The README lists `backend/tests/` as part of the pytest suite, but `pytest.ini` sets `testpaths = tests`, which means `backend/tests/` is not discovered by `pytest -q`. The schema validation tests in `backend/tests/test_schemas_validation.py` will not run in the default configuration.
**Fix:** Add `backend/tests` to `testpaths` in `pytest.ini`, or remove `backend/tests/` from the README project structure.

### IN-04: Duplicate JWT secret configuration

**File:** `pytest.ini:9`, `tests/conftest.py:11`
**Issue:** `JWT_SECRET_KEY` is set in both `pytest.ini` (via `env =`) and in `conftest.py` (via `os.environ.setdefault`). This redundancy makes it unclear which source takes precedence and creates maintenance burden if the secret needs rotation.
**Fix:** Keep the value in `pytest.ini` only and remove the `setdefault` line from `conftest.py`.

### IN-05: Over-configured mock side_effects

**File:** `tests/test_auth.py:76`, `tests/test_admin.py:34`
**Issue:** `mock_db.fetchone.side_effect = [None, None]` provides two return values when the corresponding endpoint only calls `fetchone()` once. This is harmless but confusing to readers.
**Fix:** Use `mock_db.fetchone.return_value = None` for single-call mocks.

### IN-06: DEPLOYMENT.md shows mysqldump password on command line

**File:** `DEPLOYMENT.md:170`
**Issue:** The backup example uses `mysqldump -u household_user -p'your_password'`, which exposes the password in shell history and process listings (`ps`).
**Fix:** Reference a `~/.my.cnf` credentials file or use an environment variable instead.

---

_Reviewed: 2026-05-10T22:30:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
