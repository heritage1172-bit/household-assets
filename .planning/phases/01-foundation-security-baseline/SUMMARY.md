# Phase 1 Summary — Foundation & Security Baseline

## What Was Done

### Task 1: Dependency and Configuration Files
- Created `requirements.txt` with all Python dependencies pinned to current stable versions
- Created `.env.example` documenting all required and optional environment variables
- Created `.gitignore` excluding secrets, Python cache, virtual environments, IDE files

### Task 2: Directory Reorganization
- Moved `web/main.py` → `backend/main.py`
- Moved `web/index.html` → `frontend/index.html`
- Moved `database/*.py` → `scripts/`
- Deleted `database/sqlserver.txt` (plaintext credentials)
- Created `tests/__init__.py`
- Removed old `web/` and `database/` directories

### Task 3: Secret Removal
- Removed JWT_SECRET_KEY fallback default (`"your-default-secret-key-keep-it-safe"`)
- Removed Web_DB_HOST fallback default (`"localhost"`)
- Added runtime validation: raises HTTPException if JWT secret is missing
- Replaced deprecated `datetime.utcnow()` with `datetime.now(timezone.utc)`
- Batch script now reads `BATCH_DB_URL` from environment instead of `sqlserver.txt`

## Commits

| Hash | Message |
|------|---------|
| 1e28d7f | infra: add requirements.txt, .env.example, .gitignore |
| 24078e1 | infra: reorganize project directory structure |
| 3b4a461 | security: remove hardcoded secrets and fix datetime usage |

## Verification Results

| Check | Result |
|-------|--------|
| No hardcoded JWT secret | PASS |
| No sqlserver.txt references | PASS |
| No DB host localhost fallback | PASS |
| utcnow replaced with timezone-aware | PASS |
| Script uses BATCH_DB_URL | PASS |
| Python syntax valid (backend) | PASS |
| Python syntax valid (script) | PASS |

## Notes

- `pip install -r requirements.txt` was not run during execution (no virtual environment)
- Import verification (`python -c "import main"`) deferred until dependencies are installed
- Credential rotation recommended: `sqlserver.txt` may exist in git history if previously committed

## Next Phase

**Phase 2: Backend Modularization** — Decompose `backend/main.py` (~1173 lines) into `routes/`, `models/`, `auth/`, `db/` modules.
