# Phase 1 — Foundation & Security Baseline

## Phase Overview

This phase establishes a clean, reproducible project structure with dependency management and removes all hardcoded secrets from the codebase. It is purely structural and security-focused — no behavioral changes to the application logic.

**What this phase accomplishes:**
- Creates a pinned `requirements.txt` so the project can be rebuilt on any machine
- Documents every required environment variable in `.env.example`
- Adds a comprehensive `.gitignore` to prevent secrets and cache files from being committed
- Reorganizes the flat `web/` and `database/` directories into the canonical `backend/`, `frontend/`, `scripts/`, and `tests/` layout
- Removes the hardcoded JWT secret fallback (API-06)
- Deletes the plaintext credential file `database/sqlserver.txt` and migrates the batch script to read from an environment variable (SEC-01)
- Adds pytest and pytest-asyncio to dependencies (TEST-01)

**Requirements covered:** INFRA-01, INFRA-02, INFRA-03, INFRA-04, API-06, TEST-01, SEC-01

---

## Pre-conditions

Before starting this phase, confirm the following:

1. You have write access to the project root (`/Users/damo/Projects/household_assets/`).
2. The following source files exist and are readable:
   - `web/main.py` (~1173 lines)
   - `web/index.html` (~1928 lines)
   - `database/update_investment_summary_value - 20260207.py` (~1209 lines)
   - `database/sqlserver.txt` (contains MySQL connection string)
3. Python 3.x and `pip` are available in your shell.
4. You are on a branch where it is safe to move and delete files.

---

## Tasks

### Task 1: Create Dependency and Configuration Files

**Objective:** Create `requirements.txt`, `.env.example`, and `.gitignore` at the project root.

**Files created:**
- `/Users/damo/Projects/household_assets/requirements.txt`
- `/Users/damo/Projects/household_assets/.env.example`
- `/Users/damo/Projects/household_assets/.gitignore`

**Step-by-step:**

1. **Create `requirements.txt`**
   Audit all Python imports across `web/main.py` and `database/update_investment_summary_value - 20260207.py`. Produce a pinned dependency manifest. Use the following content (these are current stable versions compatible with the existing code):

   ```text
   # Backend API
   fastapi==0.115.0
   uvicorn==0.32.0
   pydantic==2.9.2
   python-jose[cryptography]==3.3.0
   passlib[bcrypt]==1.7.4
   mysql-connector-python==9.0.0

   # Batch data processing
   pandas==2.2.3
   sqlalchemy==2.0.36
   numpy==2.1.3

   # Testing
   pytest==8.3.3
   pytest-asyncio==0.24.0
   httpx==0.27.2
   ```

   Save this file to the project root.

2. **Create `.env.example`**
   Document every environment variable referenced in the codebase. Use the following exact content (preserve comments; they are documentation):

   ```bash
   # ==============================================
   # JWT Configuration (REQUIRED)
   # ==============================================
   # Strong random secret for signing JWT tokens.
   # Generate with: openssl rand -hex 32
   JWT_SECRET_KEY=

   # ==============================================
   # Web API Database (REQUIRED)
   # ==============================================
   Web_DB_HOST=
   Web_DB_USER=
   Web_DB_PASS=
   Web_DB_NAME=

   # ==============================================
   # API Server Settings (OPTIONAL)
   # ==============================================
   API_HOST=0.0.0.0
   API_PORT=8000
   API_RELOAD=false
   API_WORKERS=2

   # ==============================================
   # Batch Script Database (REQUIRED for scripts)
   # ==============================================
   # Full SQLAlchemy connection string.
   # Example: mysql+pymysql://user:pass@host:3306/dbname
   BATCH_DB_URL=
   ```

   Save this file to the project root.

3. **Create `.gitignore`**
   Prevent Python cache, virtual environments, secrets, and OS files from being committed. Use the following content:

   ```gitignore
   # Python
   __pycache__/
   *.py[cod]
   *$py.class
   *.so
   .Python
   .pytest_cache/
   .mypy_cache/
   *.egg-info/
   dist/
   build/

   # Virtual environments
   venv/
   .venv/
   env/
   ENV/

   # Secrets & local config
   .env
   *.env
   .env.local
   sqlserver.txt

   # IDE
   .idea/
   .vscode/
   *.swp
   *.swo
   *~

   # OS
   .DS_Store
   Thumbs.db

   # Logs
   *.log
   ```

   Save this file to the project root.

**Verification:**
```bash
cd /Users/damo/Projects/household_assets
test -f requirements.txt && echo "requirements.txt exists"
test -f .env.example && echo ".env.example exists"
test -f .gitignore && echo ".gitignore exists"
grep -q "pytest==" requirements.txt && echo "pytest pinned"
grep -q "pytest-asyncio==" requirements.txt && echo "pytest-asyncio pinned"
grep -q "JWT_SECRET_KEY=" .env.example && echo "JWT_SECRET_KEY documented"
grep -q "BATCH_DB_URL=" .env.example && echo "BATCH_DB_URL documented"
grep -q "sqlserver.txt" .gitignore && echo "sqlserver.txt ignored"
```

**Expected outcome:**
- All three files exist at the project root.
- `requirements.txt` contains all backend, script, and testing dependencies with pinned versions.
- `.env.example` documents every environment variable used in `main.py` and the batch script.
- `.gitignore` ignores `.env`, `sqlserver.txt`, Python cache, and virtual environments.

---

### Task 2: Reorganize Project Directory Structure

**Objective:** Move all source files from the flat `web/` and `database/` directories into the canonical `backend/`, `frontend/`, `scripts/`, and `tests/` layout. Delete the plaintext credential file.

**Files affected:**
- `web/main.py` → `backend/main.py`
- `web/index.html` → `frontend/index.html`
- `web/.claude/settings.local.json` → `frontend/.claude/settings.local.json`
- `database/update_investment_summary_value - 20260207.py` → `scripts/update_investment_summary_value - 20260207.py`
- `database/sqlserver.txt` → **deleted**
- `tests/__init__.py` → **created**

**Step-by-step:**

1. **Create the four target directories:**
   ```bash
   mkdir -p /Users/damo/Projects/household_assets/backend
   mkdir -p /Users/damo/Projects/household_assets/frontend
   mkdir -p /Users/damo/Projects/household_assets/frontend/.claude
   mkdir -p /Users/damo/Projects/household_assets/scripts
   mkdir -p /Users/damo/Projects/household_assets/tests
   ```

2. **Move backend source:**
   ```bash
   mv /Users/damo/Projects/household_assets/web/main.py /Users/damo/Projects/household_assets/backend/main.py
   ```

3. **Move frontend source and IDE settings:**
   ```bash
   mv /Users/damo/Projects/household_assets/web/index.html /Users/damo/Projects/household_assets/frontend/index.html
   mv /Users/damo/Projects/household_assets/web/.claude/settings.local.json /Users/damo/Projects/household_assets/frontend/.claude/settings.local.json
   ```

4. **Move batch script:**
   ```bash
   mv "/Users/damo/Projects/household_assets/database/update_investment_summary_value - 20260207.py" \
      "/Users/damo/Projects/household_assets/scripts/update_investment_summary_value - 20260207.py"
   ```

5. **Delete the plaintext credential file (SEC-01):**
   ```bash
   rm -f /Users/damo/Projects/household_assets/database/sqlserver.txt
   ```

6. **Create the tests package:**
   ```bash
   touch /Users/damo/Projects/household_assets/tests/__init__.py
   ```

7. **Remove empty old directories:**
   ```bash
   rmdir /Users/damo/Projects/household_assets/web/.claude 2>/dev/null
   rmdir /Users/damo/Projects/household_assets/web 2>/dev/null
   rmdir /Users/damo/Projects/household_assets/database 2>/dev/null
   ```

**Verification:**
```bash
cd /Users/damo/Projects/household_assets
ls -la backend/ frontend/ scripts/ tests/
test -f backend/main.py && echo "backend/main.py exists"
test -f frontend/index.html && echo "frontend/index.html exists"
test -f scripts/"update_investment_summary_value - 20260207.py" && echo "script exists"
test -f tests/__init__.py && echo "tests/__init__.py exists"
test ! -f database/sqlserver.txt && echo "sqlserver.txt deleted"
test ! -d web && echo "old web/ removed"
test ! -d database && echo "old database/ removed"
```

**Expected outcome:**
- `backend/main.py`, `frontend/index.html`, `scripts/update_investment_summary_value - 20260207.py`, and `tests/__init__.py` all exist.
- `database/sqlserver.txt` no longer exists.
- Old `web/` and `database/` directories are removed.

---

### Task 3: Remove Hardcoded Secrets and Fix Imports for New Structure

**Objective:** Remove all hardcoded secrets and defaults from source code, update the batch script to use environment variables instead of the deleted `sqlserver.txt`, and ensure imports work after reorganization.

**Files modified:**
- `/Users/damo/Projects/household_assets/backend/main.py`
- `/Users/damo/Projects/household_assets/scripts/update_investment_summary_value - 20260207.py`

**Step-by-step:**

#### 3a. Update `backend/main.py`

1. **Remove JWT secret fallback (API-06):**
   Find line 32:
   ```python
   SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "your-default-secret-key-keep-it-safe")
   ```
   Replace with:
   ```python
   SECRET_KEY = os.environ.get("JWT_SECRET_KEY")
   ```

2. **Add runtime validation for JWT secret:**
   Find the `create_access_token` function (around line 289). Add a guard at the top:
   ```python
   def create_access_token(subject: str, expires_delta: Optional[timedelta] = None) -> str:
       """生成JWT访问令牌"""
       if not SECRET_KEY:
           raise HTTPException(status_code=500, detail="服务器配置错误：JWT密钥未设置")
       ...
   ```

3. **Fix deprecated `datetime.utcnow()` usage:**
   Change the import block at the top of the file from:
   ```python
   from datetime import datetime, timedelta
   ```
   to:
   ```python
   from datetime import datetime, timedelta, timezone
   ```
   Then inside `create_access_token`, replace both occurrences of `datetime.utcnow()` with `datetime.now(timezone.utc)`.

4. **Remove hardcoded `localhost` default for DB host (SEC-01):**
   Find line 51 inside `get_db_connection()`:
   ```python
   "host": os.environ.get("Web_DB_HOST", "localhost")
   ```
   Replace with:
   ```python
   "host": os.environ.get("Web_DB_HOST")
   ```
   Then update the `required_fields` list on line 60 from:
   ```python
   required_fields = ["user", "password", "database"]
   ```
   to:
   ```python
   required_fields = ["host", "user", "password", "database"]
   ```

#### 3b. Update `scripts/update_investment_summary_value - 20260207.py`

1. **Add `os` import:**
   At the top of the file, add `import os` if it is not already present (it is not in the current file).

2. **Replace `sqlserver.txt` read with environment variable (SEC-01):**
   Find lines 21-23:
   ```python
   # 从文本文件读取数据库连接信息
   with open('sqlserver.txt', 'r') as f:
       db_config = f.read().strip()
   ```
   Replace with:
   ```python
   # 从环境变量读取数据库连接信息
   db_config = os.environ.get("BATCH_DB_URL")
   if not db_config:
       raise ValueError("BATCH_DB_URL environment variable is required")
   ```

**Verification:**
```bash
cd /Users/damo/Projects/household_assets

# Verify no hardcoded JWT fallback remains
grep -r "your-default-secret-key" backend/ scripts/ || echo "PASS: no default JWT secret"

# Verify no sqlserver.txt references remain in source
grep -r "sqlserver.txt" backend/ scripts/ || echo "PASS: no sqlserver.txt references"

# Verify JWT_SECRET_KEY has no fallback in main.py
grep "JWT_SECRET_KEY" backend/main.py | grep -v "os.environ.get" || echo "PASS: JWT_SECRET_KEY uses env var"
grep "JWT_SECRET_KEY" backend/main.py | grep -q 'os.environ.get("JWT_SECRET_KEY")' && echo "PASS: fallback removed"

# Verify BATCH_DB_URL is used in script
grep "BATCH_DB_URL" scripts/*.py && echo "PASS: script uses BATCH_DB_URL"

# Verify import works from backend directory
cd backend && python -c "import main" && echo "PASS: import main succeeds"

# Verify UTC timezone fix is present
grep -q "datetime.now(timezone.utc)" backend/main.py && echo "PASS: utcnow replaced"
```

**Expected outcome:**
- No occurrence of `your-default-secret-key` exists anywhere in `backend/` or `scripts/`.
- No occurrence of `sqlserver.txt` exists anywhere in `backend/` or `scripts/`.
- `backend/main.py` reads `JWT_SECRET_KEY` without a fallback default.
- `backend/main.py` reads `Web_DB_HOST` without a fallback default, and it is included in required-field validation.
- The batch script reads `BATCH_DB_URL` from the environment and raises a clear error if missing.
- `python -c "import main"` executed from the `backend/` directory completes without import errors.
- `datetime.utcnow()` is replaced with `datetime.now(timezone.utc)`.

---

## File Structure (Target)

After this phase completes, the project root should look like this:

```
household_assets/
├── backend/
│   └── main.py                 # FastAPI backend (moved from web/)
├── frontend/
│   ├── index.html              # SPA frontend (moved from web/)
│   └── .claude/
│       └── settings.local.json # IDE settings (moved from web/)
├── scripts/
│   └── update_investment_summary_value - 20260207.py
│                                 # Batch processor (moved from database/)
├── tests/
│   └── __init__.py             # Test package marker (new)
├── .planning/
│   └── phases/
│       └── 01-foundation-security-baseline/
│           └── PLAN.md         # This file
├── requirements.txt            # Pinned Python dependencies (new)
├── .env.example                # Documented environment variables (new)
├── .gitignore                  # Python/cache/secret exclusions (new)
```

**Note:** The old directories `web/` and `database/` must no longer exist. The file `database/sqlserver.txt` must be permanently deleted.

---

## Verification Checklist

Run these checks in order after all tasks are complete.

| # | Success Criterion | Verification Command | Expected Result |
|---|-------------------|----------------------|-----------------|
| 1 | `pip install -r requirements.txt` installs all dependencies successfully | `cd /Users/damo/Projects/household_assets && pip install -r requirements.txt` | Command exits with code 0; all packages install without errors. |
| 2 | `python -c "import main"` runs without import errors after reorganization | `cd /Users/damo/Projects/household_assets/backend && python -c "import main"` | Command exits with code 0 and no traceback. |
| 3 | No hardcoded secrets exist in source code (verified by grep) | `cd /Users/damo/Projects/household_assets && grep -ri "your-default-secret-key" backend/ scripts/ || true` | Grep finds zero matches. |
| 4 | Project directory has clear separation | `ls /Users/damo/Projects/household_assets/backend/main.py /Users/damo/Projects/household_assets/frontend/index.html /Users/damo/Projects/household_assets/scripts/*.py /Users/damo/Projects/household_assets/tests/__init__.py` | All four paths exist. |
| 5 | `.env.example` documents every required environment variable | `grep -E "^(JWT_SECRET_KEY\|Web_DB_HOST\|Web_DB_USER\|Web_DB_PASS\|Web_DB_NAME\|BATCH_DB_URL\|API_HOST\|API_PORT\|API_RELOAD\|API_WORKERS)=" /Users/damo/Projects/household_assets/.env.example \| wc -l` | Count equals 10 (all vars documented). |
| 6 | `sqlserver.txt` is deleted and ignored | `test ! -f /Users/damo/Projects/household_assets/database/sqlserver.txt && grep -q "sqlserver.txt" /Users/damo/Projects/household_assets/.gitignore && echo "PASS"` | Prints `PASS`. |
| 7 | Batch script uses environment variable, not file | `grep -q "BATCH_DB_URL" /Users/damo/Projects/household_assets/scripts/*.py && echo "PASS"` | Prints `PASS`. |
| 8 | JWT secret has no fallback | `grep "JWT_SECRET_KEY" /Users/damo/Projects/household_assets/backend/main.py \| grep -qv "your-default-secret-key" && echo "PASS"` | Prints `PASS`. |
| 9 | DB host has no fallback default | `grep "Web_DB_HOST" /Users/damo/Projects/household_assets/backend/main.py \| grep -qv "localhost" && echo "PASS"` | Prints `PASS`. |

---

## Rollback Plan

If anything goes wrong during execution, use the following rollback steps. These assume you have not yet committed the changes to git.

1. **If files were moved but should be restored:**
   ```bash
   cd /Users/damo/Projects/household_assets
   mkdir -p web database
   mv backend/main.py web/main.py 2>/dev/null
   mv frontend/index.html web/index.html 2>/dev/null
   mv frontend/.claude/settings.local.json web/.claude/settings.local.json 2>/dev/null
   mv scripts/*.py database/ 2>/dev/null
   ```

2. **If `sqlserver.txt` was deleted but needs to be recovered:**
   If the file was tracked by git, restore it with:
   ```bash
   git checkout -- database/sqlserver.txt
   ```
   If it was never tracked, you must recreate it manually from your credential store. **Rotate the password immediately** because the plaintext credential may have been exposed in git history.

3. **If new config files need to be removed:**
   ```bash
   rm -f requirements.txt .env.example .gitignore
   ```

4. **If `tests/` or other new directories need to be removed:**
   ```bash
   rm -rf backend/ frontend/ scripts/ tests/
   ```

---

## Dependencies — What Later Phases Need From This One

| Phase | Depends On | Why |
|-------|-----------|-----|
| Phase 2 (Backend Refactor) | `backend/main.py` location | API-01 through API-05 assume the backend lives in `backend/`. |
| Phase 2 (Backend Refactor) | `requirements.txt` | New dependencies (e.g. `slowapi` for rate limiting) will be added to the same file. |
| Phase 3 (Frontend Multi-Page) | `frontend/index.html` location | UI-01 through UI-09 assume the frontend lives in `frontend/`. |
| Phase 5 (Testing) | `tests/` directory | TEST-02 through TEST-06 create test files inside `tests/`. |
| Phase 5 (Testing) | `pytest` in `requirements.txt` | TEST-01 adds the test runner; later phases write the actual tests. |
| Phase 4 (Security Hardening) | `.env.example` + no hardcoded secrets | SEC-02 through SEC-05 build on the clean config baseline established here. |

---

## Notes for the Executor

- **Do not change any API endpoint logic, SQL queries, or frontend JavaScript behavior.** This phase is strictly about structure, dependencies, and secrets removal.
- **The batch script filename contains spaces and a date.** Preserve the exact filename when moving it to `scripts/`.
- **If `pip install -r requirements.txt` fails** because a pinned version is incompatible with your Python version, update the version in `requirements.txt` to a compatible one and document the change in the phase summary.
- **Credential rotation:** The deleted `database/sqlserver.txt` contained a live MySQL password. While this phase deletes the file from the working tree, if the repository has prior commits, the credential may exist in git history. Inform the project owner that password rotation is strongly recommended.
- **Running the app after reorganization:** The backend is now in `backend/`. To start the server, run:
  ```bash
  cd /Users/damo/Projects/household_assets/backend
  python main.py
  ```
  Or from the project root:
  ```bash
  uvicorn backend.main:app --host 0.0.0.0 --port 8000
  ```
