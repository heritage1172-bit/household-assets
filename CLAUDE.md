<!-- GSD:project-start source:PROJECT.md -->
## Project

**Project: Household Assets — Multi-Page Optimization**

An investment/asset management dashboard for tracking household financial holdings. Existing codebase is a functional single-page application (SPA) with FastAPI backend and vanilla HTML/JS frontend. This project optimizes it into a multi-page structure for better maintainability, performance, and role-based access control.

### Constraints

- **No framework migration** — keep vanilla JS/Tailwind, no React/Vue rewrite
- **No database migration** — use existing MySQL schema
- **Keep CDN dependencies** — don't add build tools or bundlers
- **Backward compatible** — existing API endpoints continue working
<!-- GSD:project-end -->

<!-- GSD:stack-start source:codebase/STACK.md -->
## Technology Stack

## Languages
- Python 3.x - Backend API and data processing scripts
- HTML5/CSS3/JavaScript (ES6+) - Frontend single-page application
- SQL - MySQL database queries (embedded in Python)
## Runtime
- Python 3.x (ASGI via Uvicorn)
- No virtual environment or lockfile detected
- Not detected - No `requirements.txt`, `pyproject.toml`, or `Pipfile` present
- Dependencies appear to be manually installed
## Frameworks
- FastAPI - ASGI web framework for REST API (`web/main.py`)
- Pydantic - Request/response data validation and serialization (`web/main.py`)
- python-jose - JWT token encoding/decoding (`web/main.py`)
- passlib (bcrypt) - Password hashing and verification (`web/main.py`)
- Tailwind CSS (via CDN) - Utility-first CSS framework (`web/index.html`)
- Chart.js 4.4.8 (via CDN) - Data visualization charts (`web/index.html`)
- Flatpickr (via CDN) - Date picker component (`web/index.html`)
- Font Awesome 4.7.0 (via CDN) - Icon library (`web/index.html`)
- Moment.js 2.29.4 (via CDN) - Date manipulation (`web/index.html`)
- pandas - Data manipulation and SQL result processing (`database/update_investment_summary_value - 20260207.py`)
- SQLAlchemy - ORM and database engine for data scripts (`database/update_investment_summary_value - 20260207.py`)
- NumPy - Numerical operations (`database/update_investment_summary_value - 20260207.py`)
- Uvicorn - ASGI server for FastAPI (`web/main.py` line 1157)
## Key Dependencies
- `fastapi` - REST API framework
- `mysql-connector-python` - MySQL database driver
- `pydantic` - Data validation
- `python-jose` - JWT implementation
- `passlib[bcrypt]` - Password hashing
- `uvicorn` - ASGI server
- `pandas` - Data processing in scripts
- `sqlalchemy` - Database ORM for scripts
- `numpy` - Numerical computing
- `tailwindcss` (CDN) - CSS framework
- `chart.js@4.4.8` - Charts
- `flatpickr` - Date picker
- `moment@2.29.4` - Date parsing/formatting
- `font-awesome@4.7.0` - Icons
## Configuration
- `JWT_SECRET_KEY` - JWT signing secret (falls back to hardcoded default)
- `Web_DB_HOST` - MySQL host (default: localhost)
- `Web_DB_USER` - MySQL username
- `Web_DB_PASS` - MySQL password
- `Web_DB_NAME` - MySQL database name
- `API_HOST` - Server bind host (default: 0.0.0.0)
- `API_PORT` - Server port (default: 8000)
- `API_RELOAD` - Uvicorn reload mode (default: false)
- `API_WORKERS` - Uvicorn worker count (default: 2)
- No build step or bundler detected
- Frontend is a single static HTML file with CDN dependencies
- Backend runs directly via `python main.py`
- `database/sqlserver.txt` - Contains MySQL connection string (read by data processing script)
## Platform Requirements
- Python 3.x with pip
- MySQL server access
- Modern web browser for frontend
- ASGI-compatible server (Uvicorn)
- MySQL database (external IP referenced: 59.110.169.47:3306)
- Static file server for `index.html` (can be served directly)
<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->
## Conventions

## Naming Patterns
- Python backend files use `snake_case.py`: `main.py`
- Database scripts include date suffixes: `update_investment_summary_value - 20260207.py`
- Frontend is a single monolithic HTML file: `index.html`
- Backend (Python): `snake_case`
- Frontend (JavaScript): `camelCase`
- Backend: `snake_case`
- Frontend: `camelCase`
- Global state variables are declared at module scope
- Pydantic models use `CamelCase`
- The codebase uses Chinese column names in SQL and pandas DataFrames
## Code Style
- No automated formatter configured (no Black, Ruff, Prettier, or similar)
- No linting configuration files present (no `.flake8`, `.pylintrc`, `eslint.config.*`, etc.)
- Indentation is 4 spaces in both Python and JavaScript
- Comments are written primarily in Chinese
- Section dividers use repeated dashes: `# ---------------------- 基础配置 ----------------------`
- JSDoc-style block comments are used in JavaScript:
- Inline comments explain business logic and security considerations
- Used extensively in `web/main.py`:
- Not used in database scripts (`database/update_investment_summary_value - 20260207.py`)
## Import Organization
## Error Handling
- FastAPI `HTTPException` is the primary error signaling mechanism
- Status codes used: `400` (validation), `401` (auth), `404` (not found), `500` (server error)
- Global exception handlers are registered on the FastAPI app in `web/main.py`:
- Database connections use `try` / `finally` blocks to ensure closure:
- Responses follow a standardized envelope format:
- `try` / `catch` around `async` fetch operations
- Generic user-facing alerts on failure: `alert('数据查询失败，请稍后重试')`
- `fetchWithErrorHandling()` wrapper adds auth headers and throws on non-OK responses
- `parseResponse()` safely handles non-JSON responses from the server
- Uses `try` / `except` for connection testing and batch updates
- Implements retry logic with `max_retries = 3` and `time.sleep(5)` between attempts
- Rollback on session failure:
## Logging
- Uses Python's built-in `logging` module
- Configured at `DEBUG` level with a custom format:
- Logger name: `logger = logging.getLogger(__name__)`
- Levels used: `logger.info()` for successes, `logger.warning()` for validation/auth failures, `logger.error()` for exceptions, `logger.debug()` for connection close events
- Uses `print()` statements with timestamp prefixes for all logging
- Uses `console.error()` for debugging failed requests
- No structured logging framework
## Function Design
- Functions in `main.py` are large (many exceed 100 lines)
- The investment data query endpoint (`get_investment_data`) contains nested helper functions and extensive SQL generation logic inline
- Frontend functions are moderately sized, typically 10-40 lines
- Backend route handlers accept Pydantic models for request bodies:
- Optional parameters use `Optional[type] = None` pattern
- Backend endpoints return `Dict[str, Any]` containing the standardized response envelope
- Helper functions return typed values when practical
## Security Patterns
- JWT tokens stored in `localStorage` on the frontend
- `Authorization: Bearer <token>` header sent with every API request
- Token expiration handled via `setupAutoLogout()` timer
- `web/main.py` uses parameterized queries (`%s` placeholders) to prevent SQL injection
- **CRITICAL EXCEPTION:** `database/update_investment_summary_value - 20260207.py` constructs SQL via f-strings with user data:
- Bcrypt hashing via `passlib.context.CryptContext`
- Plaintext password migration logic present in `/api/change-password`
## Module Design
- No explicit module exports; Python files run as scripts or modules
- FastAPI app instance is module-level: `app = FastAPI(...)`
- Not applicable; project has no package structure
## Configuration
- Backend configuration is entirely environment-variable driven:
- Fallback defaults are provided for some vars (e.g., `localhost`, `8000`)
- Missing required DB fields raise `ValueError` early
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->
## Architecture

## Pattern Overview
- Entire frontend is a single vanilla HTML/JS file with CDN dependencies
- Entire backend API is a single FastAPI Python file (~1173 lines)
- No frontend framework (React/Vue/etc.) -- raw DOM manipulation with vanilla JavaScript
- No build pipeline or bundler for the web layer
- Batch data processing scripts run independently of the web server
- Role-based access control (RBAC) is hardcoded in Python, not in database
## Layers
- Purpose: Renders the investment dashboard UI, handles user interactions, displays charts and tables
- Location: `/Users/damo/Projects/household_assets/web/index.html`
- Contains: HTML markup, inline CSS/Tailwind utilities, inline JavaScript (~1600+ lines), CDN library imports
- Depends on: FastAPI backend via `fetch()` REST calls
- Used by: Browser clients
- Purpose: Exposes REST endpoints for authentication, investment data queries, filtering, and statistics
- Location: `/Users/damo/Projects/household_assets/web/main.py`
- Contains: FastAPI app definition, Pydantic models, route handlers, JWT auth, MySQL queries, permission logic
- Depends on: MySQL database (`mysql.connector`), environment variables for DB credentials
- Used by: Frontend SPA (`index.html`)
- Purpose: Backfills and computes derived financial fields (net values, returns, XIRR) in the database
- Location: `/Users/damo/Projects/household_assets/database/update_investment_summary_value - 20260207.py`
- Contains: Pandas/SQLAlchemy batch processing, currency conversion, cumulative return calculations, XIRR solver
- Depends on: MySQL database via SQLAlchemy (`sqlserver.txt` for connection string)
- Used by: Run manually or via scheduler; not invoked by the web app
- Purpose: Persistent storage for investment records, daily holdings, net values, trade dates, and user access
- Location: External MySQL server
- Contains: Tables `investment_summary`, `investment_records`, `net_value`, `trade_date`, `access_users`
- Depends on: Nothing
- Used by: API layer and batch processing layer
## Data Flow
## Key Abstractions
- Purpose: Row-level access control based on hardcoded user definitions
- Examples: `main.py` lines 130-143 (`USER_PERMISSIONS` dict), `build_permission_where()`, `apply_coefficient_to_record()`
- Pattern: JWT token identifies user; Python dict maps username to "all" or "restricted" with allowed account/holder/coefficient combinations
- Purpose: Validate and type incoming API payloads
- Examples: `LoginModel`, `FilterParams`, `DateParam`, `AccountParam`, `DateRangeParam` in `main.py`
- Pattern: FastAPI dependency injection auto-validates JSON body against model schemas
- Purpose: Centralized MySQL connection creation with environment-driven config
- Examples: `get_db_connection()` in `main.py`
- Pattern: Reads `Web_DB_HOST`, `Web_DB_USER`, `Web_DB_PASS`, `Web_DB_NAME` from env; validates required fields; returns `mysql.connector.connection.MySQLConnection`
- Purpose: Uniform error responses across all endpoints
- Examples: `http_exception_handler`, `validation_exception_handler`, `global_exception_handler` in `main.py`
- Pattern: FastAPI `@app.exception_handler` decorators returning `JSONResponse` with `{success, code, message}` envelope
## Entry Points
- Location: `/Users/damo/Projects/household_assets/web/index.html`
- Triggers: Served by any static file server (or opened directly in browser during dev)
- Responsibilities: Renders login page or main dashboard; makes authenticated fetch calls to API
- Location: `/Users/damo/Projects/household_assets/web/main.py` (lines 1156-1173)
- Triggers: `python main.py` or `uvicorn main:app`
- Responsibilities: Starts FastAPI/ASGI server on configurable host/port/workers
- Location: `/Users/damo/Projects/household_assets/database/update_investment_summary_value - 20260207.py`
- Triggers: Run manually via `python "update_investment_summary_value - 20260207.py"`
- Responsibilities: Backfills missing net values and recalculates all derived financial metrics
## Error Handling
- FastAPI global exception handlers catch `HTTPException`, `RequestValidationError`, and uncaught `Exception`
- All API responses use a unified envelope: `{"success": bool, "code": int, "message": str, "data": ...}`
- Database connection errors map MySQL error codes to user-friendly messages (e.g., 1045 -> "数据库认证失败")
- Batch script wraps DB connections in `try/except` and logs timestamped errors to stdout
- Frontend catches `fetch` errors and displays them in `#errorState` or alert modals
## Cross-Cutting Concerns
<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->
## Project Skills

No project skills found. Add skills to any of: `.claude/skills/`, `.agents/skills/`, `.cursor/skills/`, or `.github/skills/` with a `SKILL.md` index file.
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->
## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:
- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->



<!-- GSD:profile-start -->
## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->
