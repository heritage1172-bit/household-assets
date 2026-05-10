# Roadmap

## Overview

| Metric | Value |
|--------|-------|
| Phases | 5 |
| v1 Requirements | 35 |
| Estimated Duration | 5-7 sessions |

## Phase 1: Foundation & Security Baseline

**Goal:** Establish a clean, reproducible project structure with dependency management and remove all hardcoded secrets.

**Requirements:** INFRA-01, INFRA-02, INFRA-03, INFRA-04, API-06, TEST-01, SEC-01

**Success Criteria:**
1. `pip install -r requirements.txt` installs all dependencies successfully
2. `python -c "import main"` runs without import errors after reorganization
3. No hardcoded secrets exist in source code (verified by grep)
4. Project directory has clear `backend/`, `frontend/`, `scripts/`, `tests/` separation
5. `.env.example` documents every required environment variable

**UI hint:** no

---

## Phase 2: Backend Modularization

**Goal:** Decompose the monolithic `main.py` into maintainable modules with clear separation of concerns.

**Requirements:** API-01, API-02, API-03, API-04, API-05

**Success Criteria:**
1. `main.py` is under 200 lines (just app factory and mount points)
2. All routes are in `backend/routes/` with domain-based organization
3. Database connection is centralized in `backend/db/connection.py`
4. JWT logic is isolated in `backend/auth/jwt.py`
5. All Pydantic models are in `backend/models/schemas.py`
6. `python backend/main.py` starts the server and all endpoints respond correctly

**UI hint:** no

---

## Phase 3: Frontend Multi-Page Migration

**Goal:** Split the 1600-line `index.html` into role-based pages with modular JavaScript.

**Requirements:** UI-01, UI-02, UI-03, UI-04, UI-05, UI-06, UI-07, UI-08, UI-09

**Success Criteria:**
1. `/login` displays standalone login page (no chart.js loaded)
2. `/dashboard` shows investment data with all existing charts and tables
3. `/admin` is accessible only to admin users, shows user management
4. `/reports` provides export and batch operation UI
5. JavaScript is split into `frontend/static/js/` modules (auth, api, charts, tables, filters)
6. Unauthenticated users are redirected to `/login` on any protected page
7. All existing filter, sort, and chart interactions work identically to before
8. Page refresh preserves login state (via JWT in localStorage)

**UI hint:** yes

---

## Phase 4: Security Hardening

**Goal:** Add defense-in-depth security controls to the API and frontend.

**Requirements:** API-07, API-08, SEC-02, SEC-03, SEC-04, SEC-05

**Success Criteria:**
1. All API responses include security headers (CSP, HSTS, X-Frame-Options)
2. Auth endpoints enforce rate limiting (5 attempts per minute)
3. All user inputs are validated and sanitized before database queries
4. No raw SQL string concatenation with user input (parameterized queries only)
5. HTTPS redirect middleware active in production mode
6. Security scan (grep + manual review) shows no obvious vulnerabilities

**Plans:** 3 plans

Plans:
- [x] 04-01-PLAN.md — Security headers, HTTPS redirect, and rate limiting infrastructure
- [x] 04-02-PLAN.md — Rate limiting on auth endpoints and input validation (backend + frontend)
- [x] 04-03-PLAN.md — SQL injection audit and query construction refactoring

**UI hint:** no

---

## Phase 5: Testing & Documentation

**Goal:** Achieve automated test coverage for critical paths and document the system for future maintainers.

**Requirements:** TEST-02, TEST-03, TEST-04, TEST-05, TEST-06, DOCS-01, DOCS-02, DOCS-03

**Success Criteria:**
1. `pytest` runs successfully with 15+ tests passing
2. Auth tests cover login success, login failure, register, JWT expiry
3. Investment API tests cover query, filter, and stats endpoints
4. Admin tests verify endpoint access control (admin-only routes reject non-admins)
5. Tests run in CI or via pre-commit hook
6. `README.md` enables a new developer to set up and run the project in under 10 minutes
7. `DEPLOYMENT.md` documents all environment variables and deployment steps

**Plans:** 4/4 plans complete

Plans:
- [x] 05-01-PLAN.md — Test infrastructure setup (pytest.ini, conftest.py, fixtures)
- [x] 05-02-PLAN.md — Auth and investment endpoint tests (login, JWT, data query, stats)
- [x] 05-03-PLAN.md — Admin and middleware tests (CRUD, access control, headers, rate limiting, health)
- [x] 05-04-PLAN.md — Documentation (README, DEPLOYMENT.md, API endpoint docs, GitHub Actions CI)

**UI hint:** no

---

## Requirement Traceability

| REQ-ID | Phase | Description |
|--------|-------|-------------|
| INFRA-01 | 1 | requirements.txt with pinned versions |
| INFRA-02 | 1 | .env.example documentation |
| INFRA-03 | 1 | .gitignore for secrets/cache |
| INFRA-04 | 1 | Directory reorganization |
| API-01 | 2 | Split main.py into modules |
| API-02 | 2 | Extract db connection |
| API-03 | 2 | Extract JWT auth |
| API-04 | 2 | Extract Pydantic models |
| API-05 | 2 | Domain-based routes |
| API-06 | 1 | Remove hardcoded JWT secret |
| API-07 | 4 | Security headers middleware |
| API-08 | 4 | Request validation middleware |
| UI-01 | 3 | login.html standalone page |
| UI-02 | 3 | dashboard.html migration |
| UI-03 | 3 | admin.html (admin only) |
| UI-04 | 3 | reports.html |
| UI-05 | 3 | JS modularization |
| UI-06 | 3 | Shared CSS |
| UI-07 | 3 | Auth routing guard |
| UI-08 | 3 | Role-based nav |
| UI-09 | 3 | Preserve existing functionality |
| TEST-01 | 1 | pytest dependency |
| TEST-02 | 5 | Auth endpoint tests |
| TEST-03 | 5 | Investment API tests |
| TEST-04 | 5 | Admin access control tests |
| TEST-05 | 5 | Test database setup |
| TEST-06 | 5 | CI/pre-commit test runner |
| SEC-01 | 1 | Remove hardcoded secrets |
| SEC-02 | 4 | Input sanitization |
| SEC-03 | 4 | Rate limiting |
| SEC-04 | 4 | HTTPS redirect |
| SEC-05 | 4 | SQL injection audit |
| DOCS-01 | 5 | README.md |
| DOCS-02 | 5 | DEPLOYMENT.md |
| DOCS-03 | 5 | API endpoint docs |

---

*Roadmap created: 2026-05-05*
*Next: /gsd-discuss-phase 1*
