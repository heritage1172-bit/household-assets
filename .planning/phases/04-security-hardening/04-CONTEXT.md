# Phase 4: Security Hardening - Context

**Gathered:** 2026-05-05
**Status:** Ready for planning

<domain>
## Phase Boundary

Add defense-in-depth security controls to the API and frontend.

Deliverables per ROADMAP.md:
- Security headers middleware (CSP, HSTS, X-Frame-Options, X-Content-Type-Options, Referrer-Policy, Permissions-Policy)
- Rate limiting on auth endpoints (5 attempts per minute)
- Input validation and sanitization on all user-provided parameters
- HTTPS redirect middleware (when not in dev mode)
- SQL injection audit — ensure no raw SQL string concatenation with user input

Requirements addressed: API-07, API-08, SEC-02, SEC-03, SEC-04, SEC-05

</domain>

<decisions>
## Implementation Decisions

### Rate Limiting (D-01 to D-02)
- **D-01:** Use **slowapi** library for FastAPI-native rate limiting. Integrates with dependency injection. In-memory storage acceptable for v1 (no Redis required yet).
- **D-02:** Rate-limit **auth endpoints only**: `/api/login`, `/api/change-password`. Limit: **5 attempts per minute per IP address**. Investment data and admin endpoints are not rate-limited in this phase.

### Security Headers (D-03 to D-05)
- **D-03:** Use **permissive CSP** that explicitly allows CDN sources needed by the frontend:
  - `script-src 'self' cdn.jsdelivr.net cdnjs.cloudflare.com`
  - `style-src 'self' 'unsafe-inline' cdn.jsdelivr.net`
  - `font-src 'self' cdnjs.cloudflare.com`
  - `img-src 'self' data:`
- **D-04:** Include **standard security header set**: X-Frame-Options (DENY), X-Content-Type-Options (nosniff), Referrer-Policy (strict-origin-when-cross-origin), Permissions-Policy (geolocation=(), microphone=()).
- **D-05:** **HSTS** enabled only in production mode (see D-08). Max-age 31536000 (1 year), includeSubDomains.

### Input Validation (D-06 to D-07)
- **D-06:** **Backend is the source of truth** — all Pydantic models must validate request bodies. Add validation for query parameters and path parameters that currently lack it.
- **D-07:** **Basic frontend validation** for UX only: required fields, password minimum length (8 characters), numeric ranges (coefficient 0-1). Frontend validation does not replace backend validation.

### HTTPS Redirect (D-08)
- **D-08:** Production detection via explicit **ENVIRONMENT env var**. When `ENVIRONMENT=production`, enable HTTPS redirect middleware and HSTS. When `ENVIRONMENT=development` (or unset), skip both. Update `.env.example` to document this variable.

### SQL Injection Audit (D-09)
- **D-09:** Audit all SQL query construction in backend routes. The `backend/routes/investments.py` file contains f-string queries with `{perm_where}` — verify that `build_permission_where()` returns only parameterized/safe clauses. Any unsafe patterns must be refactored to parameterized queries. The database script (`update_investment_summary_value`) has known f-string SQL construction — out of scope for web-layer hardening but document as known risk.

### Claude's Discretion
- Exact CSP directive values and reporting endpoint configuration
- slowapi rate limit key function (IP-based vs user-based)
- Specific Pydantic validators for each endpoint's query/path params
- Frontend validation implementation details (which fields get what rules)
- SQL injection audit remediation approach for any findings

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Requirements and Roadmap
- `.planning/ROADMAP.md` § Phase 4 — Phase goal and success criteria
- `.planning/REQUIREMENTS.md` § API-07, API-08, SEC-02, SEC-03, SEC-04, SEC-05 — Security requirements

### Backend Code
- `backend/main.py` — Existing CORS middleware, app factory pattern
- `backend/routes/investments.py` — SQL query construction (f-strings with perm_where — audit target)
- `backend/routes/auth.py` — Auth endpoints (rate limiting target)
- `backend/auth/jwt.py` — JWT logic, secret key handling
- `backend/models/schemas.py` — Existing Pydantic models (extend for validation)
- `backend/routes/admin.py` — Admin endpoints (may need validation)

### Frontend Code
- `frontend/login.html` — Login form (frontend validation target)
- `frontend/admin.html` — User management form (frontend validation target)
- `frontend/static/js/api.js` — API client (error handling patterns)

### Prior Phase Context
- `.planning/phases/03-frontend-multi-page-migration/03-CONTEXT.md` — Prior decisions (JWT in localStorage, no framework migration)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `backend/main.py` already has CORS middleware pattern — extend for security headers
- Pydantic models exist in `backend/models/schemas.py` — extend for additional validation
- `backend/auth/jwt.py` has `SECRET_KEY = os.environ.get("JWT_SECRET_KEY")` — no hardcoded fallback (good)

### Established Patterns
- FastAPI app factory with middleware stack
- Pydantic `BaseModel` for request body validation
- MySQL parameterized queries (`%s` placeholders) in most endpoints
- f-string SQL construction in `investments.py` for permission WHERE clauses — needs audit

### Integration Points
- Security headers middleware mounts in `backend/main.py` alongside existing CORS middleware
- Rate limiting dependency injects into auth route handlers
- HTTPS redirect middleware conditionally added based on ENVIRONMENT
- Input validation extends existing Pydantic models

</code_context>

<specifics>
## Specific Ideas

- Keep middleware ordering: CORS first, then security headers, then HTTPS redirect (if production)
- Rate limit responses should return 429 with Retry-After header
- Frontend should display rate limit errors gracefully (api.js already has error handling)
- Document all new env vars in `.env.example`

</specifics>

<deferred>
## Deferred Ideas

- Redis-backed rate limiting (for distributed deployments) — Phase 5 or later
- Content Security Policy reporting endpoint — future enhancement
- Strict CSP with nonces — requires server-side HTML generation, out of scope for static files
- Database script SQL injection fixes — the batch script is not web-facing; document as known risk
- OAuth/social login — already out of scope per PROJECT.md

</deferred>

---

*Phase: 04-security-hardening*
*Context gathered: 2026-05-05*
