# Project: Household Assets — Multi-Page Optimization

## What This Is

An investment/asset management dashboard for tracking household financial holdings. Existing codebase is a functional single-page application (SPA) with FastAPI backend and vanilla HTML/JS frontend. This project optimizes it into a multi-page structure for better maintainability, performance, and role-based access control.

## Context

### Current State
- **Backend:** FastAPI modularized (`backend/main.py` ~115 lines) — routes/, models/, auth/, db/ modules
- **Frontend:** Multi-page structure — `login.html`, `dashboard.html`, `admin.html`, `reports.html` with modular JS (auth.js, api.js, charts.js, tables.js, filters.js)
- **Database:** MySQL with tables: `investment_summary`, `investment_records`, `net_value`, `trade_date`, `access_users`
- **Batch Processing:** Python script for backfilling derived financial fields (XIRR, returns)
- **Auth:** Role-based (`admin` / `user`) with hardcoded permission logic
- **Tests:** 37 pytest tests covering auth, investments, admin, middleware, health, and schema validation
- **Documentation:** README.md, DEPLOYMENT.md, API.md, and GitHub Actions CI workflow
- **Deployment:** Direct `python main.py` via Uvicorn, no build step

### Pain Points
1. **All users load 1600+ lines of JS** just to see a login form
2. **Admin and user features coexist** in one DOM, conditional rendering is fragile
3. **No meaningful URLs** — everything is `/`, refresh loses state
4. **Single-file maintenance burden** — 1600 lines of mixed HTML/CSS/JS
5. **Tests** — 37 pytest tests covering auth, investments, admin, middleware, health (Phase 5)
6. **Dependency management** — `requirements.txt` with pinned versions (Phase 1)
7. **Secrets** — JWT secret and DB credentials env-only, no hardcoded fallbacks (Phase 1/4)

## Goals

1. **Split frontend into role-based pages** — separate login, dashboard, admin, reports
2. **Improve code organization** — modular JS, reusable components, clear file structure
3. **Add dependency management** — `requirements.txt`, lockfile, reproducible environment
4. **Add automated tests** — API tests, frontend smoke tests
5. **Improve security posture** — remove hardcoded secrets, add input validation, secure headers
6. **Maintain existing functionality** — all current features must continue working

## Constraints

- **No framework migration** — keep vanilla JS/Tailwind, no React/Vue rewrite
- **No database migration** — use existing MySQL schema
- **Keep CDN dependencies** — don't add build tools or bundlers
- **Backward compatible** — existing API endpoints continue working

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Multi-page static site (not SPA framework) | Minimizes rewrite scope, leverages existing vanilla JS skills | ✅ Phase 3 |
| Page-per-role separation | Admin features isolated, reduces accidental privilege escalation | ✅ Phase 3 |
| Keep FastAPI backend | Existing API works, modularized in place | ✅ Phase 2 |
| Add pytest for API tests | Python ecosystem standard, integrates with FastAPI TestClient | ✅ Phase 5 |

## Requirements

### Validated

- ✅ Split `index.html` into dedicated pages: login, dashboard, admin, reports (Phase 3)
- ✅ Modularize JavaScript — separate auth, api, charts, tables, filters into reusable modules (Phase 3 — auth.js and api.js complete; charts/tables/filters extracted as stubs)
- ✅ Create `requirements.txt` with all dependencies and versions (Phase 1)
- ✅ Add pytest-based API tests covering critical endpoints (Phase 5 — 37 tests)
- ✅ Remove hardcoded JWT secret fallback (Phase 1/4)
- ✅ Add security headers middleware (CSP, HSTS, X-Frame-Options, etc.) (Phase 4)
- ✅ Add input validation and sanitization on all endpoints (Phase 4 — Pydantic Field validators)
- ✅ Document deployment steps and environment setup (Phase 5 — README.md, DEPLOYMENT.md, API.md)

### Active

- [ ] Add frontend smoke tests (login flow, page navigation)
- [ ] Address code review warnings (WR-01 through WR-05 in 05-REVIEW.md)

### Out of Scope

- **React/Vue/Angular migration** — out of scope to limit rewrite scope; vanilla JS is sufficient
- **Database schema changes** — existing schema works; no migrations needed
- **Mobile app** — responsive web is sufficient for now
- **Real-time updates (WebSockets/SSE)** — polling is sufficient for investment data
- **OAuth/social login** — existing email/password + JWT is sufficient

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---

*Last updated: 2026-05-10 after Phase 5 completion*
