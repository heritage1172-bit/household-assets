---
phase: 5
slug: testing-documentation
status: ready
nyquist_compliant: true
wave_0_complete: true
created: 2026-05-06
---

# Phase 5 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.3.3 |
| **Config file** | `pytest.ini` (Wave 0 installs) |
| **Quick run command** | `pytest -q` |
| **Full suite command** | `pytest --tb=short` |
| **Estimated runtime** | ~3 seconds (mock-based) |

---

## Sampling Rate

- **After every task commit:** Run `pytest -q`
- **After every plan wave:** Run `pytest --tb=short`
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 5 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 05-01-01 | 01 | 1 | TEST-01 | — | N/A | unit | `pytest tests/test_auth.py -k login` | ❌ W0 | ⬜ pending |
| 05-01-02 | 01 | 1 | TEST-02 | — | N/A | unit | `pytest tests/test_auth.py -k register` | ❌ W0 | ⬜ pending |
| 05-01-03 | 01 | 1 | TEST-03 | — | N/A | unit | `pytest tests/test_auth.py -k jwt` | ❌ W0 | ⬜ pending |
| 05-01-04 | 01 | 1 | TEST-04 | — | Admin endpoints reject non-admins | unit | `pytest tests/test_admin.py -k reject` | ❌ W0 | ⬜ pending |
| 05-02-01 | 02 | 1 | TEST-05 | — | N/A | unit | `pytest tests/test_investments.py -k init` | ❌ W0 | ⬜ pending |
| 05-02-02 | 02 | 1 | TEST-05 | — | Permission filtering works | unit | `pytest tests/test_investments.py -k filter` | ❌ W0 | ⬜ pending |
| 05-02-03 | 02 | 1 | TEST-05 | — | N/A | unit | `pytest tests/test_investments.py -k stats` | ❌ W0 | ⬜ pending |
| 05-03-01 | 03 | 1 | TEST-06 | — | N/A | integration | `pytest tests/test_middleware.py` | ❌ W0 | ⬜ pending |
| 05-03-02 | 03 | 1 | TEST-06 | — | Rate limiting enforces limits | integration | `pytest tests/test_middleware.py -k rate` | ❌ W0 | ⬜ pending |
| 05-04-01 | 04 | 2 | DOCS-01 | — | N/A | manual | `cat README.md` | ❌ W0 | ⬜ pending |
| 05-04-02 | 04 | 2 | DOCS-02 | — | N/A | manual | `cat DEPLOYMENT.md` | ❌ W0 | ⬜ pending |
| 05-04-03 | 04 | 2 | DOCS-03 | — | N/A | manual | `cat API.md` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `pytest.ini` — pytest configuration, PYTHONPATH, env vars
- [ ] `tests/conftest.py` — shared fixtures (client, auth tokens, mock_db)
- [ ] `tests/__init__.py` — already exists

*Wave 0 installs test infrastructure before any test file is created.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| README enables setup in <10 min | DOCS-01 | Human readability | New dev follows README from scratch |
| DEPLOYMENT.md completeness | DOCS-02 | Domain knowledge | Review against actual prod setup |
| API docs accuracy | DOCS-03 | Content review | Compare API.md against /docs endpoint |

*Documentation requires human review for clarity and accuracy.*

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 5s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
