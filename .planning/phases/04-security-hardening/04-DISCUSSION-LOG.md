# Phase 4: Security Hardening - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-05-05
**Phase:** 04-security-hardening
**Areas discussed:** Rate limiting, Security headers, Input validation, HTTPS redirect

---

## Rate Limiting — Approach and Scope

| Option | Description | Selected |
|--------|-------------|----------|
| slowapi | FastAPI-native rate limiting library. Integrates with dependency injection. | ✓ |
| Custom middleware | Write simple in-memory rate limiter as FastAPI middleware. | |
| Nginx-level | Configure at reverse proxy layer. | |

**User's choice:** slowapi (recommended)
**Notes:** In-memory storage acceptable for v1. Auth endpoints only (5/min per IP), not investment data or admin endpoints.

---

## Security Headers — Strictness and CSP

| Option | Description | Selected |
|--------|-------------|----------|
| Permissive CSP | Allow CDN sources explicitly. Keeps existing deps working. | ✓ |
| Strict CSP with nonces | Generate nonces for inline scripts. Harder with static files. | |
| No CSP | Skip CSP, rely on other headers. | |

**Additional headers decision:** Standard set selected (X-Frame-Options, X-Content-Type-Options, Referrer-Policy, Permissions-Policy, HSTS in production)

**User's choice:** Permissive CSP + standard header set
**Notes:** CSP explicitly allows cdn.jsdelivr.net, cdnjs.cloudflare.com. HSTS only in production mode.

---

## Input Validation Scope

| Option | Description | Selected |
|--------|-------------|----------|
| Backend primary + basic frontend | Pydantic is source of truth. Lightweight frontend validation for UX. | ✓ |
| Backend only | All validation server-side. Simpler but worse UX. | |
| Backend + comprehensive frontend | Full validation on both sides. Risks rule drift. | |

**User's choice:** Backend primary + basic frontend (recommended)
**Notes:** Frontend validation covers required fields, password min length (8 chars), numeric ranges (coefficient 0-1).

---

## HTTPS Redirect — Production Detection

| Option | Description | Selected |
|--------|-------------|----------|
| ENV var | Explicit ENVIRONMENT=production. Most predictable. | ✓ |
| Auto-detect from request | Check X-Forwarded-Proto. Can be fooled by proxies. | |
| Both | Require ENV var AND request scheme. Most robust. | |

**User's choice:** ENV var (recommended)
**Notes:** ENVIRONMENT=production enables HTTPS redirect + HSTS. Development mode skips both.

---

## Claude's Discretion

- Exact CSP directive values and reporting endpoint configuration
- slowapi rate limit key function implementation
- Specific Pydantic validators for each endpoint
- Frontend validation implementation details
- SQL injection audit remediation approach

## Deferred Ideas

- Redis-backed rate limiting (distributed deployments)
- CSP reporting endpoint
- Strict CSP with nonces
- Database script SQL injection fixes
