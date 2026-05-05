# Codebase Concerns

**Analysis Date:** 2026-05-05

## Tech Debt

**Monolithic Backend (`web/main.py`):**
- Issue: Single 1172-line file mixes FastAPI app setup, database connection, JWT auth, Pydantic models, permission logic, SQL query construction, and 10+ route handlers.
- Files: `web/main.py`
- Impact: Impossible to unit test in isolation; changes to one route risk breaking others; merge conflicts are guaranteed on any concurrent work.
- Fix approach: Split into `routes/`, `services/`, `models/`, `auth/`, `db/` packages. Use FastAPI APIRouter.

**Monolithic Data Processing Script (`database/update_investment_summary_value - 20260207.py`):**
- Issue: 1208-line procedural pandas script with no functions, no modules, no tests. Global state (e.g., `processed_codes`, `engine`) is mutated throughout.
- Files: `database/update_investment_summary_value - 20260207.py`
- Impact: Cannot unit test logic; retrying a failed run requires re-running the entire script; no way to validate correctness before touching production data.
- Fix approach: Extract pure functions for net-value lookup, daily income calculation, XIRR computation. Add a `main()` entry point. Write unit tests with small fixture DataFrames.

**Massive SQL Duplication:**
- Issue: The `total_income` calculation in `/api/data` repeats nearly identical complex subquery SQL four times per part (Part 1, 2, 3) for each permutation of `account`/`holder` presence. Lines 833-998 contain ~160 lines of duplicated SQL string construction.
- Files: `web/main.py` (lines 833-998)
- Impact: Any schema change to `investment_summary` requires editing 8+ query variants. High risk of inconsistency.
- Fix approach: Build a single query builder function that conditionally appends `WHERE` clauses. Or use an ORM/SQLAlchemy.

**No Package Manifest:**
- Issue: No `requirements.txt`, `pyproject.toml`, or `Pipfile` exists. Dependencies are imported directly (`fastapi`, `mysql.connector`, `jose`, `passlib`, etc.) with no pinned versions.
- Files: Project root
- Impact: Reproducible builds are impossible; deployment will break when dependencies release breaking changes.
- Fix approach: Generate `requirements.txt` with `pip freeze` or create a `pyproject.toml` with `setuptools`/`poetry`.

**No Database Migrations:**
- Issue: Schema changes are applied manually. There is no Alembic, Django migrations, or any versioning tooling.
- Impact: Cannot rollback schema changes; dev/prod schema drift is inevitable.
- Fix approach: Add Alembic and version every table.

**Deprecated API Usage:**
- Issue: `datetime.utcnow()` is used in `create_access_token()` (line 292-294). Deprecated in Python 3.12, removed in future versions.
- Files: `web/main.py`
- Impact: Will break on newer Python runtimes.
- Fix approach: Replace with `datetime.now(timezone.utc)`.

## Known Bugs

**Undefined Variable in Frontend Error Handler:**
- Issue: Inside the search button click handler, `showError(data.message || '获取数据失败')` references `data`, but the response variable is named `result`.
- Files: `web/index.html` (~line 1291)
- Trigger: Any non-OK response from `/api/data` where `result.success` is false.
- Workaround: Change `data.message` to `result.message`.

**Unused `searchData` Function:**
- Issue: `searchData()` is defined (~line 1622) but never bound to the search button. The actual handler is an anonymous async function attached directly to the button element (~line 1242).
- Files: `web/index.html`
- Impact: Dead code; fixes applied to `searchData` will never take effect.
- Fix approach: Remove `searchData` and consolidate logic into the bound handler.

**Python Comment Embedded in SQL String:**
- Issue: The query in `/api/daily-收益` contains `# 确保同时包含三个市场` inside a triple-quoted SQL string (line 1047). MySQL may interpret `#` as a comment delimiter depending on SQL mode, potentially truncating the query.
- Files: `web/main.py` (line 1047)
- Trigger: Depends on MySQL server SQL mode configuration.
- Fix approach: Remove the comment or use SQL-safe `/* */` comment syntax.

## Security Considerations

**Hardcoded JWT Fallback Secret:**
- Risk: `SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "your-default-secret-key-keep-it-safe")` (line 32) allows the app to start with a predictable, published secret if the env var is missing.
- Files: `web/main.py`
- Current mitigation: Comment suggests env var is preferred.
- Recommendations: Remove the fallback entirely. Raise on startup if `JWT_SECRET_KEY` is unset.

**Database Credentials in Plaintext File:**
- Risk: `database/sqlserver.txt` contains a full MySQL connection string with username and password in plaintext (`mysql+pymysql://2e8e9MhOo1:fe7RjxE6nDWd5GTT@59.110.169.47:3306/household_assets`).
- Files: `database/sqlserver.txt`
- Current mitigation: None; file is committed to git.
- Recommendations: Rotate credentials immediately. Move to environment variables. Add `sqlserver.txt` to `.gitignore`.

**SQL Injection in Data Processing Script:**
- Risk: `update_investment_summary_value` builds SQL via f-string interpolation of DataFrame row values (lines 60-78) and f-string `IN` clause construction (lines 99-103).
- Files: `database/update_investment_summary_value - 20260207.py`
- Current mitigation: None.
- Recommendations: Use SQLAlchemy parameter binding or pandas `read_sql` with parameterized queries.

**Unauthenticated User Registration:**
- Risk: The `/api/register` endpoint (line 445) has no authentication or authorization guard. Anyone who discovers the endpoint can create new users.
- Files: `web/main.py`
- Current mitigation: Docstring says "仅管理员可用" but no code enforces it.
- Recommendations: Require an admin JWT token to access registration. Or remove the endpoint entirely and create users via a secure admin CLI.

**Hardcoded User Permissions:**
- Risk: `USER_PERMISSIONS` dictionary (lines 130-143) contains usernames, account names, and coefficients baked into source code. Changing permissions requires a code deploy.
- Files: `web/main.py`
- Current mitigation: None.
- Recommendations: Move permissions to a database table with an admin management interface.

**Brittle Plaintext Password Detection:**
- Risk: `change_password` detects plaintext stored passwords by checking `len(user["密码"]) != 60` (line 509). This is bcrypt-specific and will break if the hash algorithm or rounds change.
- Files: `web/main.py` (lines 509-518)
- Current mitigation: Auto-upgrade to bcrypt on first password change.
- Recommendations: Add a `password_version` column to `access_users`. Backfill all legacy plaintext hashes in a one-time migration.

**No Rate Limiting:**
- Risk: `/api/login` and `/api/register` have no rate limiting. Susceptible to brute-force and credential-stuffing attacks.
- Files: `web/main.py`
- Recommendations: Add `slowapi` or nginx-level rate limiting.

**No HTTPS Enforcement / Missing SRI:**
- Risk: `index.html` loads Tailwind, Font Awesome, Chart.js, Moment, and Flatpickr from public CDNs with no Subresource Integrity (SRI) hashes.
- Files: `web/index.html` (lines 7-15)
- Recommendations: Add SRI hashes to all `<script>` and `<link>` tags, or vendor the assets.

## Performance Bottlenecks

**No Database Connection Pooling:**
- Problem: Every API call and every loop iteration in the data script creates a fresh `mysql.connector.connect()` or `create_engine()` call.
- Files: `web/main.py` (`get_db_connection`), `database/update_investment_summary_value - 20260207.py` (lines 42, 1161)
- Cause: `mysql.connector` is used directly without a connection pool. The pandas script even creates a new `batch_engine` per retry.
- Improvement path: Switch to `mysql-connector-python` pooling or SQLAlchemy `QueuePool` with persistent session/connection reuse.

**Brute-Force XIRR Solver:**
- Problem: `force_xirr()` performs a 990-step brute-force scan (`for rate in [-round(x * 0.001, 3) for x in range(0, 990)]`), followed by Newton-Raphson and bisection with `max_iter=5000`. This is called once per row via `.apply()`.
- Files: `database/update_investment_summary_value - 20260207.py` (lines 921-964)
- Cause: Row-wise `.apply()` invoking an iterative numerical solver.
- Improvement path: Vectorize where possible, or use `numpy.roots` / `scipy.optimize.newton` with vectorized inputs. Cache XIRR results per group instead of recomputing per row.

**Full-Table Memory Loading:**
- Problem: The update script loads entire tables (`SELECT * FROM investment_summary WHERE 净值 IS NULL`, `SELECT * FROM investment_records`, `SELECT * FROM net_value`) into pandas DataFrames.
- Files: `database/update_investment_summary_value - 20260207.py` (lines 43, 112, 113)
- Cause: No chunking or server-side cursors.
- Improvement path: Use `pd.read_sql` with `chunksize`, or process one account/holder/code group at a time directly in SQL.

**Expensive Total-Income Subqueries:**
- Problem: `/api/data` computes `total_income` by issuing multiple `INNER JOIN` subqueries with `GROUP BY` and `MAX(日期)` for every request, with permutations for account/holder filters.
- Files: `web/main.py` (lines 833-998)
- Cause: Dynamic SQL generation for a complex analytical query executed on every request.
- Improvement path: Pre-compute `total_income` in a materialized view or summary table updated nightly.

## Fragile Areas

**Frontend Single-File Architecture:**
- Files: `web/index.html` (1927 lines)
- Why fragile: HTML, CSS, and JavaScript are all inline in one file. No module bundler, no type checking, no linter. Changing any DOM ID requires manual global search.
- Safe modification: Always search the entire file for ID or class name references before renaming. Test both login and main-content flows.
- Test coverage: No automated tests. Manual browser testing is the only validation.

**Mixed-Language Identifiers:**
- Files: `web/main.py`, `web/index.html`, `database/update_investment_summary_value - 20260207.py`
- Why fragile: Function names like `get_daily_收益`, `calc_xirr_base`, and database columns like `计算金额(本币)` mix Chinese and English. Refactoring tools and linters struggle with non-ASCII identifiers. Some filesystems or CI environments may encode these differently.
- Safe modification: Avoid renaming existing identifiers unless absolutely necessary; always use exact Unicode strings.

**Credentials File Path Dependency:**
- Files: `database/update_investment_summary_value - 20260207.py` (line 22)
- Why fragile: Script reads `sqlserver.txt` from the current working directory via relative path. Running the script from any other directory causes immediate failure.
- Safe modification: Always `cd` into `database/` before running, or refactor to accept a `--config` CLI argument.

**Nested Function Definition:**
- Files: `web/main.py` (line 728)
- Why fragile: `sum_field()` is defined inside `get_investment_data()`. It cannot be reused or tested independently, and closures may capture unexpected state.
- Safe modification: Move `sum_field` to module level.

## Scaling Limits

**Current Capacity:**
- API: Single-process Uvicorn with default `workers=2` (line 1162). No horizontal scaling configuration.
- Database: Single MySQL instance accessed directly. No read replicas.
- Data Script: Processes all data in memory on a single machine.

**Limit:**
- API will bottleneck on CPU for the `/api/data` total-income subqueries under concurrent load.
- Data script will OOM when `investment_summary` or `net_value` tables grow beyond available RAM.

**Scaling Path:**
- Add SQLAlchemy connection pooling and horizontal Uvicorn workers.
- Move heavy analytical queries (`total_income`, XIRR) to pre-computed summary tables or a data warehouse.
- Run the pandas script as an Airflow/Dagster job with chunking instead of a one-off Python file.

## Dependencies at Risk

**mysql-connector-python + SQLAlchemy Dialect Mismatch:**
- Risk: `web/main.py` imports `mysql.connector` directly, while the data script uses `mysql+pymysql` SQLAlchemy dialect. Two different MySQL drivers with potentially different behavior for Unicode, time zones, and connection errors.
- Impact: Subtle data inconsistencies or connection-handling bugs.
- Migration plan: Standardize on one driver (`pymysql` or `mysql-connector-python`) across both backend and data scripts.

**Passlib Deprecation:**
- Risk: `passlib` is in maintenance mode and has compatibility issues with newer Python versions.
- Impact: Password hashing may break on Python 3.13+.
- Migration plan: Evaluate migrating to `bcrypt` directly or `argon2-cffi`.

## Missing Critical Features

**Zero Automated Tests:**
- Problem: No unit tests, integration tests, or frontend tests exist in the repository.
- Blocks: Safe refactoring, CI/CD deployment, and regression prevention.

**No CI/CD Pipeline:**
- Problem: No GitHub Actions, GitLab CI, or equivalent. Deployments are manual.
- Blocks: Automated testing, automated linting, and reliable releases.

**No Linting or Formatting Configuration:**
- Problem: No `.eslintrc`, `pyproject.toml` with `black`/`ruff`, or `pre-commit` hooks.
- Blocks: Consistent code style and early bug detection.

**No API Documentation Beyond Auto-Generated:**
- Problem: FastAPI generates Swagger UI, but there is no external API contract or versioning strategy.
- Blocks: Third-party integrations and safe API evolution.

**No Health Check for Data Pipeline:**
- Problem: The `update_investment_summary_value` script has no success/failure alerting, no idempotency guard, and no run history.
- Blocks: Operational confidence in data correctness.

## Test Coverage Gaps

**Authentication Flow:**
- What's not tested: JWT generation, token expiration edge cases, permission filtering (`build_permission_where`), coefficient application.
- Files: `web/main.py` (lines 146-230)
- Risk: A bug in permission logic could expose restricted user data to unauthorized viewers.
- Priority: High

**Financial Calculation Logic:**
- What's not tested: `calc_total_income_for_combination`, `apply_coefficient_to_record`, XIRR solver, daily income formula.
- Files: `web/main.py`, `database/update_investment_summary_value - 20260207.py`
- Risk: Incorrect financial calculations lead to wrong investment reports.
- Priority: High

**Data Processing Script Core Logic:**
- What's not tested: Net-value lookup (`get_net_value`), calculated net-value fallback, exchange-rate lookup, cumulative income computation.
- Files: `database/update_investment_summary_value - 20260207.py`
- Risk: Batch-updated database rows may contain incorrect values with no audit trail.
- Priority: High

**Frontend JavaScript:**
- What's not tested: All DOM manipulation, API error handling, sorting, date-picker initialization, auto-logout timer.
- Files: `web/index.html`
- Risk: UI bugs only surface during manual user interaction.
- Priority: Medium

---

*Concerns audit: 2026-05-05*
