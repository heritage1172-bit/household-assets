# Requirements

## v1 Requirements

### Infrastructure (INFRA)

- [ ] **INFRA-01**: Create `requirements.txt` with all Python dependencies and pinned versions
- [ ] **INFRA-02**: Add `.env.example` documenting all required environment variables
- [ ] **INFRA-03**: Add `.gitignore` for Python/cache/secret files
- [ ] **INFRA-04**: Reorganize project directory: `backend/`, `frontend/`, `scripts/`, `tests/`

### Backend Refactor (API)

- [ ] **API-01**: Split `main.py` into modules: `routes/`, `models/`, `auth/`, `db/`
- [ ] **API-02**: Extract database connection logic into reusable `db/connection.py`
- [ ] **API-03**: Extract JWT auth into `auth/jwt.py`
- [ ] **API-04**: Extract Pydantic models into `models/schemas.py`
- [ ] **API-05**: Organize routes by domain: `routes/auth.py`, `routes/investments.py`, `routes/admin.py`
- [ ] **API-06**: Remove hardcoded JWT secret fallback — require env var
- [x] **API-07**: Add security headers middleware (CORS, CSP, HSTS, X-Frame-Options)
- [x] **API-08**: Add request validation and error handling middleware

### Frontend Multi-Page (UI)

- [ ] **UI-01**: Create `frontend/login.html` — standalone login/register page
- [ ] **UI-02**: Create `frontend/dashboard.html` — main investment dashboard (migrate from index.html)
- [ ] **UI-03**: Create `frontend/admin.html` — user management and access control (admin only)
- [ ] **UI-04**: Create `frontend/reports.html` — export and batch operations
- [ ] **UI-05**: Create `frontend/static/js/` modules: `auth.js`, `api.js`, `charts.js`, `tables.js`, `filters.js`
- [ ] **UI-06**: Create `frontend/static/css/` for shared styles
- [ ] **UI-07**: Add page routing guard — redirect unauthenticated users to login
- [ ] **UI-08**: Add role-based page access — hide/show nav based on user role
- [ ] **UI-09**: Preserve all existing chart, table, and filter functionality

### Testing (TEST)

- [ ] **TEST-01**: Add pytest and pytest-asyncio to dependencies
- [x] **TEST-02**: Create `tests/test_auth.py` — login, register, JWT validation
- [x] **TEST-03**: Create `tests/test_investments.py` — investment query endpoints
- [ ] **TEST-04**: Create `tests/test_admin.py` — admin-only endpoint access control
- [x] **TEST-05**: Add test database setup/teardown with SQLite or test MySQL instance
- [ ] **TEST-06**: Add GitHub Actions or pre-commit hook for running tests

### Security (SEC)

- [ ] **SEC-01**: Remove all hardcoded secrets and defaults from source code
- [x] **SEC-02**: Add input sanitization on all user-provided parameters
- [x] **SEC-03**: Add rate limiting on auth endpoints
- [x] **SEC-04**: Add HTTPS redirect middleware (when not in dev mode)
- [x] **SEC-05**: Audit and fix SQL injection risks in raw query construction

### Documentation (DOCS)

- [ ] **DOCS-01**: Add `README.md` with setup, run, and deployment instructions
- [ ] **DOCS-02**: Add `DEPLOYMENT.md` with environment variable reference
- [ ] **DOCS-03**: Document API endpoints with request/response examples

## v2 Requirements (Deferred)

- API documentation with OpenAPI/Swagger UI enhancement
- Frontend caching and offline support
- WebSocket real-time updates for investment data
- OAuth/social login integration
- Mobile-responsive design improvements
- Database migration tooling (Alembic)

## Out of Scope

- **React/Vue/Angular migration** — vanilla JS is sufficient and limits rewrite scope
- **Database schema changes** — existing MySQL schema is adequate
- **Mobile native app** — responsive web is the target
- **Real-time data streaming** — polling is sufficient for investment data
- **Third-party OAuth providers** — email/password auth is sufficient for v1

## Traceability

| REQ-ID | Phase | Status |
|--------|-------|--------|
| INFRA-01 | 1 | — |
| INFRA-02 | 1 | — |
| INFRA-03 | 1 | — |
| INFRA-04 | 1 | — |
| API-01 | 2 | — |
| API-02 | 2 | — |
| API-03 | 2 | — |
| API-04 | 2 | — |
| API-05 | 2 | — |
| API-06 | 1 | — |
| API-07 | 4 | — |
| API-08 | 4 | — |
| UI-01 | 3 | — |
| UI-02 | 3 | — |
| UI-03 | 3 | — |
| UI-04 | 3 | — |
| UI-05 | 3 | — |
| UI-06 | 3 | — |
| UI-07 | 3 | — |
| UI-08 | 3 | — |
| UI-09 | 3 | — |
| TEST-01 | 1 | — |
| TEST-02 | 5 | — |
| TEST-03 | 5 | — |
| TEST-04 | 5 | — |
| TEST-05 | 5 | — |
| TEST-06 | 5 | — |
| SEC-01 | 1 | — |
| SEC-02 | 4 | — |
| SEC-03 | 4 | — |
| SEC-04 | 4 | — |
| SEC-05 | 4 | — |
| DOCS-01 | 5 | — |
| DOCS-02 | 5 | — |
| DOCS-03 | 5 | — |
