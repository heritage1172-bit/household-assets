# Technology Stack

**Analysis Date:** 2026-05-05

## Languages

**Primary:**
- Python 3.x - Backend API and data processing scripts
- HTML5/CSS3/JavaScript (ES6+) - Frontend single-page application

**Secondary:**
- SQL - MySQL database queries (embedded in Python)

## Runtime

**Environment:**
- Python 3.x (ASGI via Uvicorn)
- No virtual environment or lockfile detected

**Package Manager:**
- Not detected - No `requirements.txt`, `pyproject.toml`, or `Pipfile` present
- Dependencies appear to be manually installed

## Frameworks

**Core Backend:**
- FastAPI - ASGI web framework for REST API (`web/main.py`)
- Pydantic - Request/response data validation and serialization (`web/main.py`)
- python-jose - JWT token encoding/decoding (`web/main.py`)
- passlib (bcrypt) - Password hashing and verification (`web/main.py`)

**Core Frontend:**
- Tailwind CSS (via CDN) - Utility-first CSS framework (`web/index.html`)
- Chart.js 4.4.8 (via CDN) - Data visualization charts (`web/index.html`)
- Flatpickr (via CDN) - Date picker component (`web/index.html`)
- Font Awesome 4.7.0 (via CDN) - Icon library (`web/index.html`)
- Moment.js 2.29.4 (via CDN) - Date manipulation (`web/index.html`)

**Data Processing:**
- pandas - Data manipulation and SQL result processing (`database/update_investment_summary_value - 20260207.py`)
- SQLAlchemy - ORM and database engine for data scripts (`database/update_investment_summary_value - 20260207.py`)
- NumPy - Numerical operations (`database/update_investment_summary_value - 20260207.py`)

**Server:**
- Uvicorn - ASGI server for FastAPI (`web/main.py` line 1157)

## Key Dependencies

**Critical (from import analysis):**
- `fastapi` - REST API framework
- `mysql-connector-python` - MySQL database driver
- `pydantic` - Data validation
- `python-jose` - JWT implementation
- `passlib[bcrypt]` - Password hashing
- `uvicorn` - ASGI server
- `pandas` - Data processing in scripts
- `sqlalchemy` - Database ORM for scripts
- `numpy` - Numerical computing

**Frontend CDN Libraries:**
- `tailwindcss` (CDN) - CSS framework
- `chart.js@4.4.8` - Charts
- `flatpickr` - Date picker
- `moment@2.29.4` - Date parsing/formatting
- `font-awesome@4.7.0` - Icons

## Configuration

**Environment Variables (Backend):**
- `JWT_SECRET_KEY` - JWT signing secret (falls back to hardcoded default)
- `Web_DB_HOST` - MySQL host (default: localhost)
- `Web_DB_USER` - MySQL username
- `Web_DB_PASS` - MySQL password
- `Web_DB_NAME` - MySQL database name
- `API_HOST` - Server bind host (default: 0.0.0.0)
- `API_PORT` - Server port (default: 8000)
- `API_RELOAD` - Uvicorn reload mode (default: false)
- `API_WORKERS` - Uvicorn worker count (default: 2)

**Build:**
- No build step or bundler detected
- Frontend is a single static HTML file with CDN dependencies
- Backend runs directly via `python main.py`

**Database Connection File:**
- `database/sqlserver.txt` - Contains MySQL connection string (read by data processing script)

## Platform Requirements

**Development:**
- Python 3.x with pip
- MySQL server access
- Modern web browser for frontend

**Production:**
- ASGI-compatible server (Uvicorn)
- MySQL database (external IP referenced: 59.110.169.47:3306)
- Static file server for `index.html` (can be served directly)

---

*Stack analysis: 2026-05-05*
