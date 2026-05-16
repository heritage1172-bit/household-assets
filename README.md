# Household Assets — Investment Dashboard

A FastAPI-backed investment portfolio dashboard for tracking household financial holdings. Features multi-role access control, real-time data filtering, and chart visualization.

## Prerequisites

- Python 3.10+
- MySQL 8.0+
- Modern web browser (Chrome, Firefox, Safari, Edge)

## Quick Start (10 minutes)

### 1. Clone and Install

```bash
git clone <repo-url>
cd household_assets
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
# Edit .env with your MySQL credentials
```

Required environment variables:

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `JWT_SECRET_KEY` | Yes | — | JWT signing secret (generate with `openssl rand -hex 32`) |
| `Web_DB_HOST` | Yes | localhost | MySQL host |
| `Web_DB_USER` | Yes | — | MySQL username |
| `Web_DB_PASS` | Yes | — | MySQL password |
| `Web_DB_NAME` | Yes | — | MySQL database name |
| `API_HOST` | No | 0.0.0.0 | Server bind address |
| `API_PORT` | No | 8000 | Server port |
| `API_RELOAD` | No | false | Uvicorn auto-reload (dev only) |
| `API_WORKERS` | No | 2 | Uvicorn worker count |

### 3. Prepare Database

Ensure your MySQL database has the required tables (`daily_asset_snapshots`, `daily_asset_snapshots_rmb`, `investment_records`, `net_value`, `trade_date`, `access_users`).

### 4. Run the Application

```bash
cd backend
python main.py
```

The server starts on `http://localhost:8000`.

Open `http://localhost:8000` in your browser to access the login page.

### 5. Run Tests

```bash
pytest -q
```

Expected: 15+ tests passing.

## Project Structure

```
household_assets/
├── backend/
│   ├── main.py              # FastAPI app factory
│   ├── auth/
│   │   └── jwt.py           # JWT auth, permissions, password hashing
│   ├── db/
│   │   └── connection.py    # MySQL connection
│   ├── middleware/
│   │   └── security.py      # Security headers, rate limiting, HTTPS redirect
│   ├── models/
│   │   └── schemas.py       # Pydantic request/response models
│   ├── routes/
│   │   ├── auth.py          # Login, register, change-password
│   │   ├── investments.py   # Investment data queries, stats, charts
│   │   └── admin.py         # User management (admin only)
│   └── tests/               # Pytest test suite
├── frontend/
│   ├── index.html           # Legacy SPA (deprecated)
│   ├── login.html           # Login page
│   ├── dashboard.html       # Investment dashboard
│   ├── admin.html           # User management
│   ├── reports.html         # Export and batch operations
│   └── static/
│       ├── css/
│       │   └── shared.css   # Shared styles
│       └── js/
│           ├── auth.js      # Auth utilities
│           ├── api.js       # API client
│           ├── charts.js    # Chart rendering
│           ├── tables.js    # Table rendering
│           └── filters.js   # Filter controls
├── database/
│   └── update_investment_summary_value*.py  # Batch data processing
├── tests/                   # Pytest test suite
├── requirements.txt         # Python dependencies
├── pytest.ini              # Pytest configuration
└── README.md               # This file
```

## API Overview

| Endpoint | Method | Auth | Description |
|----------|--------|------|-------------|
| `/api/login` | POST | No | Login with username/password |
| `/api/me` | GET | Yes | Get current user info |
| `/api/register` | POST | Admin | Register new user |
| `/api/change-password` | POST | Yes | Change password |
| `/api/init` | GET | Yes | Get filter options (accounts, holders, etc.) |
| `/api/data` | POST | Yes | Query investment records |
| `/api/stats` | POST | Yes | Get aggregated statistics |
| `/api/admin/users` | GET | Admin | List all users |
| `/api/admin/users` | POST | Admin | Create user |
| `/api/admin/users/{username}` | PUT | Admin | Update user |
| `/api/admin/users/{username}` | DELETE | Admin | Delete user |
| `/health` | GET | No | Health check |

Full API documentation is available at `http://localhost:8000/docs` (auto-generated OpenAPI).

## Testing

```bash
# Run all tests
pytest -q

# Run specific test file
pytest tests/test_auth.py -q

# Run with coverage
pytest --cov=backend --cov-report=term-missing
```

## Technology Stack

- **Backend:** FastAPI, Pydantic, mysql-connector-python, python-jose, passlib (bcrypt), slowapi
- **Frontend:** Vanilla JavaScript, Tailwind CSS (CDN), Chart.js 4.4.8, Flatpickr, Font Awesome
- **Database:** MySQL 8.0+
- **Testing:** pytest, pytest-asyncio
- **Server:** Uvicorn (ASGI)

## Deployment

See [DEPLOYMENT.md](DEPLOYMENT.md) for production deployment instructions.

## License

MIT
