# Architecture

**Analysis Date:** 2026-05-05

## Pattern Overview

**Overall:** Single-Page Application (SPA) with monolithic REST API backend and standalone batch data processing scripts.

**Key Characteristics:**
- Entire frontend is a single vanilla HTML/JS file with CDN dependencies
- Entire backend API is a single FastAPI Python file (~1173 lines)
- No frontend framework (React/Vue/etc.) -- raw DOM manipulation with vanilla JavaScript
- No build pipeline or bundler for the web layer
- Batch data processing scripts run independently of the web server
- Role-based access control (RBAC) is hardcoded in Python, not in database

## Layers

**Presentation Layer (Frontend):**
- Purpose: Renders the investment dashboard UI, handles user interactions, displays charts and tables
- Location: `/Users/damo/Projects/household_assets/web/index.html`
- Contains: HTML markup, inline CSS/Tailwind utilities, inline JavaScript (~1600+ lines), CDN library imports
- Depends on: FastAPI backend via `fetch()` REST calls
- Used by: Browser clients

**API Layer (Backend):**
- Purpose: Exposes REST endpoints for authentication, investment data queries, filtering, and statistics
- Location: `/Users/damo/Projects/household_assets/web/main.py`
- Contains: FastAPI app definition, Pydantic models, route handlers, JWT auth, MySQL queries, permission logic
- Depends on: MySQL database (`mysql.connector`), environment variables for DB credentials
- Used by: Frontend SPA (`index.html`)

**Data Processing Layer (Batch):**
- Purpose: Backfills and computes derived financial fields (net values, returns, XIRR) in the database
- Location: `/Users/damo/Projects/household_assets/database/update_investment_summary_value - 20260207.py`
- Contains: Pandas/SQLAlchemy batch processing, currency conversion, cumulative return calculations, XIRR solver
- Depends on: MySQL database via SQLAlchemy (`sqlserver.txt` for connection string)
- Used by: Run manually or via scheduler; not invoked by the web app

**Data Storage Layer:**
- Purpose: Persistent storage for investment records, daily holdings, net values, trade dates, and user access
- Location: External MySQL server
- Contains: Tables `investment_summary`, `investment_records`, `net_value`, `trade_date`, `access_users`
- Depends on: Nothing
- Used by: API layer and batch processing layer

## Data Flow

**User Login Flow:**
1. Browser loads `index.html` and displays login form
2. User submits credentials; frontend POSTs to `/api/login`
3. `main.py` validates against `access_users` table (bcrypt hashed passwords)
4. Server returns JWT token; frontend stores in `localStorage`
5. Frontend sets auto-logout timer based on token expiry

**Investment Detail Query Flow:**
1. Frontend calls `/api/init` and `/api/available-dates` on page load
2. User selects date/account/holder filters and clicks "Search"
3. Frontend POSTs `/api/data` with filter params
4. `main.py` applies JWT auth, builds permission-aware SQL, queries `investment_summary`
5. Server applies coefficient scaling for restricted users
6. Server calculates statistics (total amount, daily return, cumulative income via multi-part SQL)
7. Frontend renders table and stat cards with the response

**Daily Return Chart Flow:**
1. User navigates to "投资收益" tab
2. Frontend POSTs `/api/daily-收益` with date range (last 30 days)
3. Server queries `trade_date` for dates where all 3 markets (A股/港股/美股) are open
4. Server queries `investment_summary` for daily profit sums on those dates
5. Frontend renders bar chart using Chart.js

**Batch Update Flow (Offline):**
1. Script reads DB connection from `database/sqlserver.txt`
2. Fetches rows from `investment_summary` where `净值 IS NULL`
3. Looks up net values from `net_value` table (with forward-fill logic)
4. Calculates derived fields: `计算净值`, `计算金额(本币)`, `日收益(本币)`, `累计收益(本币)`, `年化收益率(本币)`, `计算金额`, `日收益`, `累计收益`, `年化收益率`
5. Handles currency conversion via `USDCNH.FXCM` and `USDHKD.FXCM` rates
6. Computes XIRR (internal rate of return) using a custom brute-force + Newton + bisection solver
7. Updates `investment_summary` in batches via parameterized SQLAlchemy UPDATEs

## Key Abstractions

**Permission System:**
- Purpose: Row-level access control based on hardcoded user definitions
- Examples: `main.py` lines 130-143 (`USER_PERMISSIONS` dict), `build_permission_where()`, `apply_coefficient_to_record()`
- Pattern: JWT token identifies user; Python dict maps username to "all" or "restricted" with allowed account/holder/coefficient combinations

**Pydantic Request Models:**
- Purpose: Validate and type incoming API payloads
- Examples: `LoginModel`, `FilterParams`, `DateParam`, `AccountParam`, `DateRangeParam` in `main.py`
- Pattern: FastAPI dependency injection auto-validates JSON body against model schemas

**Database Connection Factory:**
- Purpose: Centralized MySQL connection creation with environment-driven config
- Examples: `get_db_connection()` in `main.py`
- Pattern: Reads `Web_DB_HOST`, `Web_DB_USER`, `Web_DB_PASS`, `Web_DB_NAME` from env; validates required fields; returns `mysql.connector.connection.MySQLConnection`

**Global Exception Handlers:**
- Purpose: Uniform error responses across all endpoints
- Examples: `http_exception_handler`, `validation_exception_handler`, `global_exception_handler` in `main.py`
- Pattern: FastAPI `@app.exception_handler` decorators returning `JSONResponse` with `{success, code, message}` envelope

## Entry Points

**Web Frontend:**
- Location: `/Users/damo/Projects/household_assets/web/index.html`
- Triggers: Served by any static file server (or opened directly in browser during dev)
- Responsibilities: Renders login page or main dashboard; makes authenticated fetch calls to API

**API Server:**
- Location: `/Users/damo/Projects/household_assets/web/main.py` (lines 1156-1173)
- Triggers: `python main.py` or `uvicorn main:app`
- Responsibilities: Starts FastAPI/ASGI server on configurable host/port/workers

**Batch Processor:**
- Location: `/Users/damo/Projects/household_assets/database/update_investment_summary_value - 20260207.py`
- Triggers: Run manually via `python "update_investment_summary_value - 20260207.py"`
- Responsibilities: Backfills missing net values and recalculates all derived financial metrics

## Error Handling

**Strategy:** Layered exception handling with structured JSON error responses.

**Patterns:**
- FastAPI global exception handlers catch `HTTPException`, `RequestValidationError`, and uncaught `Exception`
- All API responses use a unified envelope: `{"success": bool, "code": int, "message": str, "data": ...}`
- Database connection errors map MySQL error codes to user-friendly messages (e.g., 1045 -> "数据库认证失败")
- Batch script wraps DB connections in `try/except` and logs timestamped errors to stdout
- Frontend catches `fetch` errors and displays them in `#errorState` or alert modals

## Cross-Cutting Concerns

**Logging:** Python `logging` module with `StreamHandler`; DEBUG level; includes timestamps, logger name, level, message. Used in `main.py` throughout endpoints.

**Validation:** Pydantic models for API request bodies; custom `validate_date_format()` for date strings.

**Authentication:** JWT (`python-jose`) with HS256; Bearer token in `Authorization` header; 1-hour expiry; token stored in browser `localStorage`.

**Authorization:** Hardcoded `USER_PERMISSIONS` dict in `main.py` supports two roles: `"all"` (full access) and `"restricted"` (filtered by account/holder with optional coefficient scaling).

**CORS:** Explicit allowlist in `main.py`: `https://desertspire.chat` and `http://localhost:8080`.

---

*Architecture analysis: 2026-05-05*
