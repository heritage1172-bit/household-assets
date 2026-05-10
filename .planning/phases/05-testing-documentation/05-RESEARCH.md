---
name: "Phase 5 Research"
description: "Testing and documentation patterns for FastAPI + MySQL project"
phase: 5
phase_name: "Testing & Documentation"
date: "2026-05-06"
---

# Phase 5: Testing & Documentation — Research

**Gathered:** 2026-05-06
**Status:** Ready for planning
**Source:** Manual codebase analysis (agent API limit fallback)

---

## Domain Context

The Household Assets project is a FastAPI backend with MySQL, serving a vanilla-JS frontend. The codebase was modularized in Phase 2 (main.py → routes/, auth/, db/, models/, middleware/) and hardened in Phase 4 (security headers, rate limiting, input validation).

**Testing scope is backend-only.** The frontend is static HTML+JS with no build step — no frontend test framework needed. The "critical paths" are:
1. **Authentication**: login success/failure, JWT lifecycle, role-based access
2. **Investment API**: data queries with permission filtering, stats, charts
3. **Admin API**: CRUD operations with admin-only guards
4. **Security middleware**: rate limiting behavior, header injection

**Existing test infrastructure:**
- `requirements.txt` includes: `pytest==8.3.3`, `pytest-asyncio==0.24.0`, `httpx==0.27.2`
- `tests/` directory exists with empty `__init__.py` only
- No `pytest.ini`, `conftest.py`, or CI configuration exists
- No pre-commit hooks configured for test running

---

## Testing Approach

### 1. FastAPI TestClient (not async httpx)

Use `from fastapi.testclient import TestClient` — it's sync, works with all our sync route handlers, and handles lifespan events automatically. The route handlers are all sync (no `async def`), so TestClient is the natural choice.

```python
from fastapi.testclient import TestClient
from main import app
client = TestClient(app)
```

**Why not httpx async:** Our routes use sync `def` handlers and `get_db_connection()` calls. TestClient handles this correctly. Async testing adds complexity with no benefit.

### 2. Database Isolation Strategy: Dependency Override + In-Memory SQLite

The project uses `mysql.connector` directly in route handlers. For tests:

**Option A (Recommended): Override `get_db_connection`** with a SQLite-backed version using `sqlite3` module. SQLite supports most MySQL syntax used in queries (parameterized `%s` won't work — need `?` for SQLite). However, the project has many complex SQL queries with Chinese column names and MySQL-specific syntax.

**Option B: Mock database layer.** Create a mock `get_db_connection` that returns a mock cursor with configurable return values. This is simpler and avoids SQL dialect differences.

**Recommended: Option B (Mock) for most tests, with a small subset of integration tests against a real MySQL test DB.**

Mock pattern:
```python
@pytest.fixture
def mock_db():
    with patch("routes.auth.get_db_connection") as mock:
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_conn.cursor.return_value = mock_cursor
        mock.return_value = mock_conn
        yield mock_cursor
```

### 3. JWT / Auth Test Patterns

The JWT secret is read from `JWT_SECRET_KEY` env var (no fallback since Phase 1). For tests:
- Set `JWT_SECRET_KEY` in `pytest.ini` or `conftest.py` fixture
- Hardcode test users matching `USER_PERMISSIONS` dict in `jwt.py`: `damo` (admin), `huxf` (restricted)
- Generate tokens with `create_access_token()` for authenticated test requests
- Test expiry by creating expired tokens or monkey-patching `datetime.now()`

```python
def test_login_success(mock_db, monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret")
    # ... seed mock_db with user record, call client.post("/api/login")
```

### 4. Rate Limiting in Tests

Phase 4 added `@limiter.limit("5/minute")` on auth endpoints via SlowAPI. In tests:
- **Option 1:** Override `limiter` in app.state with a no-op limiter
- **Option 2:** Mock the `@limiter.limit` decorator globally
- **Option 3:** Test with rate limiting enabled (hit the limit, verify 429)

**Recommendation:** Use a no-op limiter for most auth tests, and add dedicated rate-limiting tests.

```python
from slowapi import Limiter
from slowapi.util import get_remote_address

@pytest.fixture(autouse=True)
def disable_rate_limiting():
    """Disable rate limiting for most tests."""
    app.state.limiter = Limiter(key_func=get_remote_address, enabled=False)
    yield
    app.state.limiter = limiter  # restore
```

### 5. Hardcoded RBAC Test Fixtures

`USER_PERMISSIONS` in `jwt.py` is a module-level dict:
- `damo` → `type: "all"` (admin)
- `huxf` → `type: "restricted"` with allowed combinations

Test fixtures should:
- Create JWT tokens for both users
- Verify admin-only routes return 403 for `huxf`
- Verify restricted user data is filtered correctly

### 6. Bcrypt Performance

Bcrypt default rounds = 12, which is ~250ms per hash. For tests:
- Monkey-patch `pwd_context` with `rounds=4` (or use a fixture that does this)
- Alternatively, pre-compute hashes in conftest.py

### 7. Test Organization

```
tests/
├── __init__.py
├── conftest.py          # Shared fixtures, TestClient, auth helpers
├── test_auth.py         # Login, register, JWT, change-password
├── test_investments.py  # /api/init, /api/data, /api/stats, etc.
├── test_admin.py        # CRUD with admin guards
├── test_middleware.py   # Security headers, rate limiting
└── test_health.py       # /health endpoint
```

Target: **15+ tests** (roadmap requirement)
- test_auth.py: 5-6 tests (login success, login failure, register admin-only, JWT expiry, change-password, me)
- test_investments.py: 4-5 tests (init, data query, stats, permission filtering, date validation)
- test_admin.py: 3-4 tests (list users, create user, update user, delete user, non-admin rejection)
- test_middleware.py: 2-3 tests (security headers, rate limit exceeded, HTTPS redirect)
- test_health.py: 1 test

Total: 15-19 tests.

### 8. Environment Setup for Tests

Required env vars for tests (same as production):
- `JWT_SECRET_KEY` — any test value
- `Web_DB_HOST` — not needed if using mocks
- `Web_DB_USER` — not needed if using mocks
- `Web_DB_PASS` — not needed if using mocks
- `Web_DB_NAME` — not needed if using mocks

Use a `pytest.ini` or `conftest.py` `autouse` fixture to set these.

### 9. CI / Pre-Commit Test Runner

Options:
- **GitHub Actions:** `.github/workflows/test.yml` — standard Python + pytest setup
- **Pre-commit hook:** `pytest -q` in a local hook (requires pre-commit framework or manual)

**Recommendation:** GitHub Actions is more reliable. The project has no existing CI. The pre-commit framework is heavy for a Python project. Use a simple GitHub Actions workflow.

---

## Documentation Approach

### README.md Structure

For a FastAPI + MySQL + vanilla-JS project:

```
1. Project Overview (1 paragraph)
2. Prerequisites (Python 3.x, MySQL, Node.js — only if pre-commit)
3. Installation (pip install, env setup)
4. Environment Variables (table: var | required | default | description)
5. Database Setup (SQL to create tables, or reference)
6. Running the Application (python backend/main.py, uvicorn command)
7. Running Tests (pytest, coverage)
8. Project Structure (tree of backend/, frontend/, tests/, database/)
9. API Overview (list of key endpoints)
10. Deployment Notes (brief)
```

### DEPLOYMENT.md Structure

```
1. Environment Setup (production env vars)
2. Database Preparation (MySQL schema, connection string)
3. Application Launch (systemd/uvicorn)
4. Reverse Proxy (nginx config for HTTPS)
5. SSL/TLS (certbot)
6. Health Checks (/health endpoint)
7. Log Rotation
8. Backup Strategy
9. Troubleshooting
```

### API Documentation (DOCS-03)

FastAPI auto-generates OpenAPI docs at `/docs`. Two approaches:
1. **Leverage FastAPI docs** — enhance endpoint docstrings/summaries for better OpenAPI output
2. **Write manual API.md** — markdown reference with request/response examples

**Recommendation:** Both. Enhance existing route docstrings (minimal effort, big OpenAPI payoff) AND create a manual `API.md` for offline reference with concrete examples.

---

## Known Pitfalls

1. **Import path issues** — `backend/` is not a package. Tests need to import from `backend.main` or run with `python -m pytest tests/` from repo root. Alternatively add `backend/` to PYTHONPATH in pytest.ini.
2. **mysql.connector mock complexity** — cursor.fetchall() returns list of dicts (dictionary=True). Mock must return consistent dict structure.
3. **Chinese column names in SQL** — tests must match exactly: `账户`, `持有人`, `密码`, etc.
4. **Logging noise** — DEBUG level logging in production code floods test output. Configure pytest.ini with `log_cli = false` or caplog fixture.
5. **SlowAPI rate limiter on app.state** — must set before TestClient is created, or the limiter won't be registered.
6. **JWT secret requirement** — `create_access_token` raises HTTPException(500) if `JWT_SECRET_KEY` is unset. Tests MUST set it before importing modules.
7. **USER_PERMISSIONS mutation** — admin routes mutate the dict. Tests must restore state or use fresh app instances.

---

## Validation Architecture

```
## Test Categories

| Category | Count | Target |
|----------|-------|--------|
| Unit (auth) | 5-6 | ≥80% |
| Unit (investments) | 4-5 | ≥60% |
| Unit (admin) | 3-4 | ≥80% |
| Integration (middleware) | 2-3 | — |
| Health | 1 | — |
| **Total** | **15-19** | **≥15** |

## Coverage Targets
- Auth module: 80%+
- Routes: 60%+
- Middleware: 100% (small, testable)
- Overall: 50%+

## Verification Commands
- `pytest` — run all tests
- `pytest -q` — quick run
- `pytest --cov=backend --cov-report=term-missing` — coverage (requires pytest-cov)
- `pytest -k auth` — filter by keyword
```

---

*Research completed: 2026-05-06*
*Phase: 05-testing-documentation*
