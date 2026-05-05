# Codebase Structure

**Analysis Date:** 2026-05-05

## Directory Layout

```
household_assets/
├── web/                              # Web application (frontend + backend API)
│   ├── .claude/
│   │   └── settings.local.json       # Claude IDE local settings
│   ├── index.html                    # Single-page frontend (vanilla JS + Tailwind)
│   └── main.py                       # FastAPI backend monolith
├── database/                         # Batch data processing scripts
│   ├── sqlserver.txt                 # MySQL connection string (external file)
│   └── update_investment_summary_value - 20260207.py
│                                     # Net value backfill & financial metrics batch script
└── .planning/
    └── codebase/                     # GSD codebase documentation
```

## Directory Purposes

**web:**
- Purpose: Houses the entire user-facing application layer
- Contains: Frontend HTML, backend API Python file, IDE settings
- Key files: `web/index.html`, `web/main.py`

**database:**
- Purpose: Offline batch processing and database configuration
- Contains: Connection string file, pandas/SQLAlchemy data processing script
- Key files: `database/sqlserver.txt`, `database/update_investment_summary_value - 20260207.py`

**.planning/codebase:**
- Purpose: GSD-generated codebase reference documents
- Contains: Markdown analysis files consumed by planning/execution phases
- Key files: `ARCHITECTURE.md`, `STRUCTURE.md`, `CONCERNS.md`, etc.

## Key File Locations

**Entry Points:**
- `web/index.html`: Browser entry point; loads the SPA and CDN assets
- `web/main.py`: ASGI server entry point; run with `python main.py` or `uvicorn main:app`
- `database/update_investment_summary_value - 20260207.py`: Batch job entry point; run manually

**Configuration:**
- `database/sqlserver.txt`: MySQL connection string read by batch script
- `web/main.py` lines 32-43: JWT secret, CORS origins, token expiry configured inline
- `web/main.py` lines 46-91: Database connection config via environment variables (`Web_DB_HOST`, `Web_DB_USER`, `Web_DB_PASS`, `Web_DB_NAME`)

**Core Logic:**
- `web/main.py`: All API routes, auth, permission system, SQL query construction
- `web/index.html`: All frontend rendering, event handling, chart drawing, table sorting/resizing
- `database/update_investment_summary_value - 20260207.py`: Net value lookup, currency conversion, daily/cumulative return calculations, XIRR computation

**Testing:**
- Not detected in this codebase

## Naming Conventions

**Files:**
- Python scripts: descriptive names with spaces and dates, e.g. `update_investment_summary_value - 20260207.py`
- HTML: `index.html` for the SPA entry point
- Config: flat `.txt` for secrets/connection strings

**Directories:**
- Lowercase with hyphens not used; simple lowercase names (`web`, `database`, `.planning`)

**Database Columns (Chinese):**
- Table `investment_summary` uses Chinese column names: `账户`, `持有人`, `代码`, `净值`, `计算净值`, `计算金额(本币)`, `日收益(本币)`, `累计收益(本币)`, `年化收益率(本币)`, `计算金额`, `日收益`, `累计收益`, `年化收益率`, `币种`, `清仓次数`, `日期`
- Table `investment_records` uses: `操作`, `金额`, `手续费`, `行号`, `备注`
- Table `net_value` uses: `代码`, `日期`, `净值`

**API Endpoints:**
- Prefix: `/api/`
- Kebab-case with some Chinese characters: `/api/daily-收益`
- RESTful-ish POST/GET mix: POST for queries with body params, GET for simple reads

## Where to Add New Code

**New API Endpoint:**
- Implementation: `web/main.py` -- add new Pydantic model near line 93-128, then add `@app.post()` / `@app.get()` handler after existing routes
- No separate router files; all routes live in the single `main.py`

**New Frontend Page/Tab:**
- Implementation: `web/index.html` -- add new `<div id="{page}-page" class="page-content hidden">` inside `#mainContent`, add nav link in the navbar, add route handler in the navigation click listener (around line 653)

**New Batch Processing Script:**
- Implementation: `database/` directory -- create new `.py` file following the pattern of reading `sqlserver.txt` and using `pandas` + `sqlalchemy`

**New Database Migration/Schema Change:**
- Not applicable -- no migration tool detected (Alembic, Flyway, etc.); schema changes managed manually

**Utilities/Shared Helpers:**
- If needed for backend: add functions to `web/main.py` in the "工具函数" section (around line 280-307)
- If needed for frontend: add functions to the inline `<script>` block in `web/index.html`

## Special Directories

**.claude:**
- Purpose: Claude IDE settings
- Generated: No
- Committed: Yes (contains `settings.local.json`)

**.planning:**
- Purpose: GSD command workspace for plans and codebase docs
- Generated: Yes (by GSD commands)
- Committed: Typically yes, as it contains implementation plans

---

*Structure analysis: 2026-05-05*
