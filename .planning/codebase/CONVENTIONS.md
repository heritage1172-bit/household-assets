# Coding Conventions

**Analysis Date:** 2026-05-05

## Naming Patterns

**Files:**
- Python backend files use `snake_case.py`: `main.py`
- Database scripts include date suffixes: `update_investment_summary_value - 20260207.py`
- Frontend is a single monolithic HTML file: `index.html`

**Functions:**
- Backend (Python): `snake_case`
  - Examples: `get_db_connection()`, `build_permission_where()`, `safe_float()`, `apply_coefficient_to_record()`
- Frontend (JavaScript): `camelCase`
  - Examples: `showLoading()`, `fetchWithErrorHandling()`, `sortAndDisplayData()`, `initializeDatePicker()`

**Variables:**
- Backend: `snake_case`
  - Examples: `db_config`, `perm_where`, `query_params`, `total_income_part1`
- Frontend: `camelCase`
  - Examples: `tokenExpirationTimer`, `currentSortField`, `apiBaseUrl`
- Global state variables are declared at module scope
  - Python: `USER_PERMISSIONS`, `logger`, `pwd_context`
  - JS: `tokenExpirationTimer`, `loginPageInited`, `currentFilteredData`

**Types / Classes:**
- Pydantic models use `CamelCase`
  - Examples: `LoginModel`, `DateParam`, `FilterParams`, `AccountParam`, `DateRangeParam`, `PasswordChangeModel`

**Database Columns (Chinese names):**
- The codebase uses Chinese column names in SQL and pandas DataFrames
  - Examples: `账户`, `持有人`, `代码`, `日期`, `净值`, `计算金额`, `日收益`, `累计收益`

## Code Style

**Formatting:**
- No automated formatter configured (no Black, Ruff, Prettier, or similar)
- No linting configuration files present (no `.flake8`, `.pylintrc`, `eslint.config.*`, etc.)
- Indentation is 4 spaces in both Python and JavaScript

**Comments:**
- Comments are written primarily in Chinese
- Section dividers use repeated dashes: `# ---------------------- 基础配置 ----------------------`
- JSDoc-style block comments are used in JavaScript:
  ```javascript
  /**
   * 初始化页面数据（下拉框、默认日期等）
   */
  async function initializePage() { ... }
  ```
- Inline comments explain business logic and security considerations

**Type Hints:**
- Used extensively in `web/main.py`:
  ```python
  def get_db_connection() -> mysql.connector.connection.MySQLConnection:
  def safe_float(value, default=0.0):
  def create_access_token(subject: str, expires_delta: Optional[timedelta] = None) -> str:
  ```
- Not used in database scripts (`database/update_investment_summary_value - 20260207.py`)

## Import Organization

**Python imports (top of `web/main.py`):**
1. FastAPI framework imports
2. Pydantic models
3. Database drivers (`mysql.connector`)
4. Typing imports
5. Middleware
6. Standard library (`logging`, `datetime`, `os`)
7. JWT/auth libraries (`jose`, `passlib`)

No `__init__.py` or package structure exists; all code is flat.

## Error Handling

**Backend Patterns:**
- FastAPI `HTTPException` is the primary error signaling mechanism
- Status codes used: `400` (validation), `401` (auth), `404` (not found), `500` (server error)
- Global exception handlers are registered on the FastAPI app in `web/main.py`:
  ```python
  @app.exception_handler(HTTPException)
  async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
      ...

  @app.exception_handler(RequestValidationError)
  async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
      ...

  @app.exception_handler(Exception)
  async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
      ...
  ```
- Database connections use `try` / `finally` blocks to ensure closure:
  ```python
  conn = None
  try:
      conn = get_db_connection()
      cursor = conn.cursor(dictionary=True)
      ...
  finally:
      if conn and conn.is_connected():
          cursor.close()
          conn.close()
  ```
- Responses follow a standardized envelope format:
  ```python
  {
      "success": True | False,
      "code": 200 | 400 | 401 | 500,
      "message": "human-readable string",
      "data": { ... } | [ ... ]
  }
  ```

**Frontend Patterns:**
- `try` / `catch` around `async` fetch operations
- Generic user-facing alerts on failure: `alert('数据查询失败，请稍后重试')`
- `fetchWithErrorHandling()` wrapper adds auth headers and throws on non-OK responses
- `parseResponse()` safely handles non-JSON responses from the server

**Database Script (`database/update_investment_summary_value - 20260207.py`):**
- Uses `try` / `except` for connection testing and batch updates
- Implements retry logic with `max_retries = 3` and `time.sleep(5)` between attempts
- Rollback on session failure:
  ```python
  try:
      session.execute(sql, update_data)
      session.commit()
      break
  except Exception as e:
      session.rollback()
      raise e
  ```

## Logging

**Backend (`web/main.py`):**
- Uses Python's built-in `logging` module
- Configured at `DEBUG` level with a custom format:
  ```python
  logging.basicConfig(
      level=logging.DEBUG,
      format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
      handlers=[logging.StreamHandler()]
  )
  ```
- Logger name: `logger = logging.getLogger(__name__)`
- Levels used: `logger.info()` for successes, `logger.warning()` for validation/auth failures, `logger.error()` for exceptions, `logger.debug()` for connection close events

**Database Script:**
- Uses `print()` statements with timestamp prefixes for all logging
  ```python
  print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] investment_summary表读取成功")
  ```

**Frontend:**
- Uses `console.error()` for debugging failed requests
- No structured logging framework

## Function Design

**Size:**
- Functions in `main.py` are large (many exceed 100 lines)
- The investment data query endpoint (`get_investment_data`) contains nested helper functions and extensive SQL generation logic inline
- Frontend functions are moderately sized, typically 10-40 lines

**Parameters:**
- Backend route handlers accept Pydantic models for request bodies:
  ```python
  def login(login_data: LoginModel, request: Request) -> Dict[str, Any]:
  ```
- Optional parameters use `Optional[type] = None` pattern

**Return Values:**
- Backend endpoints return `Dict[str, Any]` containing the standardized response envelope
- Helper functions return typed values when practical

## Security Patterns

**Authentication:**
- JWT tokens stored in `localStorage` on the frontend
- `Authorization: Bearer <token>` header sent with every API request
- Token expiration handled via `setupAutoLogout()` timer

**Database Queries:**
- `web/main.py` uses parameterized queries (`%s` placeholders) to prevent SQL injection
- **CRITICAL EXCEPTION:** `database/update_investment_summary_value - 20260207.py` constructs SQL via f-strings with user data:
  ```python
  pre_investment_summary_sql = f"""
  ... WHERE (t.账户, t.持有人, t.代码, t.清仓次数) IN (
      {','.join([f"('{row['账户']}','{row['持有人']}','{row['代码']}',{row['清仓次数']})" for _, row in unique_groups.iterrows()])}
  )
  """
  ```

**Passwords:**
- Bcrypt hashing via `passlib.context.CryptContext`
- Plaintext password migration logic present in `/api/change-password`

## Module Design

**Exports:**
- No explicit module exports; Python files run as scripts or modules
- FastAPI app instance is module-level: `app = FastAPI(...)`

**Barrel Files:**
- Not applicable; project has no package structure

## Configuration

**Environment Variables:**
- Backend configuration is entirely environment-variable driven:
  - `JWT_SECRET_KEY`
  - `Web_DB_HOST`, `Web_DB_USER`, `Web_DB_PASS`, `Web_DB_NAME`
  - `API_HOST`, `API_PORT`, `API_RELOAD`, `API_WORKERS`
- Fallback defaults are provided for some vars (e.g., `localhost`, `8000`)
- Missing required DB fields raise `ValueError` early

---

*Convention analysis: 2026-05-05*
