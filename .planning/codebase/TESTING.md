# Testing Patterns

**Analysis Date:** 2026-05-05

## Test Framework

**Runner:** Not detected. No test runner is configured.

**Assertion Library:** Not detected.

**Config files searched:**
- `pytest.ini` — not found
- `jest.config.*` — not found
- `vitest.config.*` — not found
- `setup.py` / `pyproject.toml` — not found
- `tox.ini` — not found

**Run Commands:**
No test commands exist. The project has no `package.json` scripts, `Makefile`, or `requirements.txt` that would define test entry points.

## Test File Organization

**Location:** No test files exist.

**Naming:** Not applicable.

**Files searched:**
```bash
find /Users/damo/Projects/household_assets -name "*.test.*" -o -name "*test*" -o -name "*spec*"
# (no results)
```

## Current State

**This codebase has zero automated tests.**

- `web/main.py` (1,172 lines): no tests
- `database/update_investment_summary_value - 20260207.py` (1,208 lines): no tests
- `web/index.html` (1,927 lines of HTML/CSS/JS): no tests

## Recommended Testing Approach

Given the current stack (FastAPI backend, vanilla JS frontend, pandas scripts), the following framework choices are recommended:

**Backend Tests:**
Use `pytest` with `httpx` for FastAPI async endpoint testing.

Install dependencies:
```bash
pip install pytest pytest-asyncio httpx
```

Recommended file layout:
```
web/
  main.py
  test_main.py          # API endpoint tests
  test_auth.py          # JWT and permission tests
database/
  test_update_script.py # Data processing logic tests
```

**Suggested test patterns for FastAPI routes:**
```python
import pytest
from httpx import AsyncClient
from main import app

@pytest.fixture
async def client():
    async with AsyncClient(app=app, base_url="http://test") as ac:
        yield ac

@pytest.mark.asyncio
async def test_health_check(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json()["success"] is True
```

**Suggested auth test patterns:**
```python
@pytest.mark.asyncio
async def test_login_success(client):
    response = await client.post("/api/login", json={
        "username": "damo",
        "password": "known_password"
    })
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "token" in data["data"]
```

**Database Script Tests:**
For `database/update_investment_summary_value - 20260207.py`, extract pure functions and test them in isolation:
```python
import pytest
import pandas as pd
from update_investment_summary_value import get_net_value, calculate_daily_income

def test_calculate_daily_income():
    row = {
        '计算金额(本币)': 1000.0,
        '卖出金额': 0.0,
        '分红金额': 0.0,
        '前日计算金额': 900.0,
        '买入金额': 0.0,
        '买入手续费': 0.0,
        '卖出手续费': 0.0,
        '计算比例': 1.0
    }
    result = calculate_daily_income(row)
    assert result == 100.0
```

## Mocking

**Framework:** Not configured. Recommend `unittest.mock` (stdlib) or `pytest-mock` / `monkeypatch`.

**What to Mock:**
- `mysql.connector.connect` in unit tests (use an in-memory SQLite or mock cursor)
- `jwt.decode` / `jwt.encode` for auth endpoint tests
- `os.environ.get` for configuration tests
- External HTTP calls (none currently, but any future additions)

**What NOT to Mock:**
- Pydantic model validation (FastAPI handles this natively)
- FastAPI request/response cycles (use `AsyncClient` instead)

## Fixtures and Factories

**Test Data:**
Create fixtures for common test data in `web/conftest.py`:
```python
import pytest

@pytest.fixture
def mock_user():
    return {"username": "testuser", "password": "testpass"}

@pytest.fixture
def auth_headers(mock_user):
    # Return a valid Authorization header for authenticated endpoints
    return {"Authorization": "Bearer test-jwt-token"}
```

For database script tests, use small synthetic DataFrames:
```python
@pytest.fixture
def sample_net_value_df():
    return pd.DataFrame({
        '代码': ['000001'],
        '日期': pd.to_datetime(['2024-01-01']),
        '净值': [1.5]
    })
```

## Coverage

**Requirements:** None enforced.

**Recommended target:** 70% for `web/main.py`, with priority on:
- Auth endpoints (`/api/login`, `/api/change-password`)
- Permission filtering (`build_permission_where`, `apply_coefficient_to_record`)
- Data endpoints (`/api/data`, `/api/daily-收益`)

**View Coverage:**
```bash
pip install pytest-cov
pytest --cov=web --cov-report=html
```

## Test Types

**Unit Tests:**
- Not present. Should be added for:
  - `safe_float()` edge cases
  - `validate_date_format()`
  - `apply_coefficient_to_record()`
  - `build_permission_where()` with various permission types

**Integration Tests:**
- Not present. Should be added for:
  - Full request/response cycles through FastAPI
  - Database connection and query execution
  - JWT token generation and validation

**E2E Tests:**
- Not used. Could be added with Playwright for the frontend in `index.html`.

## Critical Untested Areas

**Permission System (`web/main.py` lines 129-230):**
- `USER_PERMISSIONS` is a hardcoded dictionary
- `build_permission_where()` generates SQL fragments
- `apply_coefficient_to_record()` modifies financial data
- No tests verify that restricted users cannot see unauthorized data

**Database Script SQL Injection Risk (`database/update_investment_summary_value - 20260207.py`):**
- f-string SQL construction at lines 60-78 is a security vulnerability
- No tests verify safe SQL generation

**Financial Calculations:**
- `calculate_daily_income()` in the database script has complex arithmetic
- `calc_total_income_for_combination()` in `main.py` aggregates across multiple SQL queries
- Errors in these functions directly impact reported financial results

---

*Testing analysis: 2026-05-05*
