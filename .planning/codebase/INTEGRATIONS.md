# External Integrations

**Analysis Date:** 2026-05-05

## APIs & External Services

**No third-party APIs or external services detected.**

The application is self-contained with no integrations to:
- Payment processors
- Cloud providers (AWS, Azure, GCP)
- Messaging services
- Email services
- External data feeds

## Data Storage

**Databases:**
- MySQL (via mysql-connector-python in API, via SQLAlchemy/pymysql in scripts)
  - Connection string location: `database/sqlserver.txt`
  - Driver: `mysql+pymysql` for scripts, `mysql.connector` for API
  - Host: 59.110.169.47:3306 (external IP)
  - Database name: `household_assets`
  - Client: `mysql.connector.MySQLConnection` in API; `sqlalchemy.create_engine` in scripts

**Tables referenced:**
- `investment_summary` - Core investment data table
- `access_users` - User authentication table
- `trade_date` - Trading calendar table

**File Storage:**
- Local filesystem only
- No cloud object storage (S3, etc.)

**Caching:**
- None detected

## Authentication & Identity

**Auth Provider:**
- Custom JWT-based authentication (not OAuth/SAML/third-party)

**Implementation:**
- JWT tokens generated with `python-jose` (`web/main.py`)
- Password hashing with `passlib` using bcrypt (`web/main.py`)
- Token expiration: 1 hour (`ACCESS_TOKEN_EXPIRE_HOURS`)
- Algorithm: HS256
- Secret key from `JWT_SECRET_KEY` environment variable (with hardcoded fallback)

**User Management:**
- Hardcoded user permissions in `web/main.py` (`USER_PERMISSIONS` dict)
- Users stored in `access_users` MySQL table
- Role-based access: `all` (admin) and `restricted` (limited to specific account/holder combinations)

## Monitoring & Observability

**Error Tracking:**
- None detected (no Sentry, Rollbar, etc.)

**Logs:**
- Python standard `logging` module
- Console output only (`logging.StreamHandler`)
- Debug level logging enabled globally
- Log format: `%(asctime)s - %(name)s - %(levelname)s - %(message)s`

**Health Check:**
- `/health` endpoint in FastAPI (`web/main.py`)
- Checks database connectivity

## CI/CD & Deployment

**Hosting:**
- Not detected
- No Docker, Kubernetes, or platform-specific config files found

**CI Pipeline:**
- None detected
- No GitHub Actions, GitLab CI, or similar configs

## Environment Configuration

**Required env vars for API runtime:**
- `Web_DB_USER` - MySQL username
- `Web_DB_PASS` - MySQL password
- `Web_DB_NAME` - MySQL database name
- `JWT_SECRET_KEY` - JWT signing secret (has hardcoded fallback)

**Optional env vars:**
- `Web_DB_HOST` (default: localhost)
- `API_HOST` (default: 0.0.0.0)
- `API_PORT` (default: 8000)
- `API_RELOAD` (default: false)
- `API_WORKERS` (default: 2)

**Secrets location:**
- Environment variables for API
- `database/sqlserver.txt` file for data processing script (contains full connection URI with credentials)

## Webhooks & Callbacks

**Incoming:**
- None

**Outgoing:**
- None

## CORS Configuration

**Allowed origins (hardcoded in `web/main.py`):**
- `https://desertspire.chat` - Production domain
- `http://localhost:8080` - Development domain

**Allowed methods:** GET, POST, OPTIONS
**Allowed headers:** Authorization, Content-Type

## Frontend API Communication

**API Base URL logic (`web/index.html`):**
- Development (localhost/127.0.0.1): `http://localhost:8000`
- Production: relative path (same origin)

**Endpoints consumed by frontend:**
- `POST /api/login` - Authentication
- `GET /api/me` - Current user info
- `GET /api/init` - Dropdown initialization data
- `GET /api/available-dates` - All available dates
- `POST /api/filters-by-date` - Filter options for specific date
- `POST /api/holders-by-account` - Holders for specific account
- `POST /api/data` - Investment detail query
- `POST /api/daily-收益` - Daily profit statistics
- `GET /health` - Health check

---

*Integration audit: 2026-05-05*
