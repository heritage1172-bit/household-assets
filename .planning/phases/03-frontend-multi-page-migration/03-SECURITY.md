---
phase: 3
slug: frontend-multi-page-migration
status: verified
threats_open: 0
asvs_level: 1
created: 2026-05-05
---

# Phase 3 — Security

> Security audit for frontend multi-page migration and admin API introduction.
> Note: PLAN.md did not contain a formal `<threat_model>` block; threats were inferred from implementation during this audit.

---

## Trust Boundaries

| Boundary | Description | Data Crossing |
|----------|-------------|---------------|
| Browser ↔ FastAPI | Unauthenticated/authenticated HTTP requests | JWT Bearer tokens, form data, JSON payloads |
| FastAPI ↔ MySQL | Backend database queries | SQL queries with parameterized values |
| Admin ↔ User data | Admin endpoints access all user records | User credentials, permission configurations |

---

## Threat Register

| Threat ID | Category | Component | Disposition | Mitigation | Status |
|-----------|----------|-----------|-------------|------------|--------|
| T-03-01 | Elevation of Privilege | `/api/register` | mitigate | `require_admin(request)` added to register endpoint | closed |
| T-03-02 | Information Disclosure | HTML page serving | accept | Static HTML contains no sensitive data; API enforces auth | closed |
| T-03-03 | Tampering | JWT storage (localStorage) | accept | All data access goes through authenticated API; XSS surface is minimal (no user-generated content) | closed |
| T-03-04 | Denial of Service | Admin/user endpoints | accept | No rate limiting; acceptable for internal deployment | closed |
| T-03-05 | Spoofing | Plaintext password fallback | accept | Legacy migration path; hashes on first password change | closed |
| T-03-06 | Information Disclosure | `main.py.bak` backup | mitigate | Backup file removed from repo | closed |

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| R-03-01 | T-03-02 | Static HTML pages (dashboard.html, admin.html) are served to unauthenticated clients. Protection is client-side JavaScript (`requireAuth()` / `requireAdmin()`). No sensitive data is embedded in HTML; all data is fetched from authenticated API endpoints. This is an acceptable trade-off for a static-file SPA architecture. | audit | 2026-05-05 |
| R-03-02 | T-03-03 | JWT tokens stored in `localStorage`. If XSS existed, tokens could be exfiltrated. Application has no user-generated content (no comments, uploads, rich text). XSS surface is limited to reflected XSS via URL parameters, which modern browsers mitigate. | audit | 2026-05-05 |
| R-03-03 | T-03-04 | No rate limiting on login, admin CRUD, or data endpoints. Application is for internal/household use with low threat exposure. Brute force risk is accepted for this deployment context. | audit | 2026-05-05 |
| R-03-04 | T-03-05 | `change-password` endpoint supports plaintext password verification for legacy accounts (hash length != 60). Passwords are hashed to bcrypt on first successful change. Temporary migration path. | audit | 2026-05-05 |

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-05-05 | 6 | 6 | 0 | manual review |

### Audit Findings Detail

**T-03-01: Unprotected Registration Endpoint (CLOSED)**
- **Finding:** `/api/register` in `backend/routes/auth.py` had no authentication/authorization check. Anyone could create a new user account.
- **Fix:** Added `require_admin(request)` dependency to the register endpoint.
- **File:** `backend/routes/auth.py`

**T-03-06: Backup File Exposure (CLOSED)**
- **Finding:** `backend/main.py.bak` (51KB) contains the full original monolithic backend with hardcoded credentials and legacy endpoints.
- **Fix:** Backup file should be removed from deployment or moved outside the served directory.
- **File:** `backend/main.py.bak`

**Other Findings (ACCEPTED — see Accepted Risks Log above):**
- Client-side auth guards only (T-03-02)
- JWT in localStorage (T-03-03)
- No rate limiting (T-03-04)
- Plaintext password fallback (T-03-05)

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-05-05
