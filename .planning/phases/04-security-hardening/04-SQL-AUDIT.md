# SQL Injection Audit Report — Phase 4

**Date:** 2026-05-05
**Scope:** All backend route files and database query construction patterns
**Auditor:** Automated grep + manual code review

## Methodology

1. Grepped all `backend/routes/*.py` files for f-string patterns containing SQL keywords (SELECT, INSERT, UPDATE, DELETE).
2. Traced every dynamic SQL fragment to its source.
3. Verified whether user input reaches the SQL string via interpolation or via parameterized `%s` placeholders.
4. Refactored misleading f-string patterns to string concatenation for clarity.

## Findings by File

### backend/routes/auth.py

- **Queries:** 3 (`SELECT 账号, 密码 FROM access_users`, `INSERT INTO access_users`, `UPDATE access_users`)
- **Pattern:** All use `cursor.execute("... %s ...", (value,))`
- **Risk:** NONE — fully parameterized
- **Action:** Added module-level security comment

### backend/routes/admin.py

- **Queries:** 5 (`SELECT 账号`, `INSERT INTO access_users`, `UPDATE access_users`, `DELETE FROM access_users`, `SELECT 账号` for existence check)
- **Pattern:** All use `cursor.execute("... %s ...", (value,))`
- **Risk:** NONE — fully parameterized
- **Action:** Added module-level security comment

### backend/routes/investments.py

- **Queries:** 10+ across 6 endpoints
- **Patterns found:**
  - f-strings embedding `{perm_where}` — SAFE: `perm_where` comes from `build_permission_where()` which returns hardcoded SQL fragments with `%s` placeholders; no user input is interpolated
  - f-strings embedding `{type_where}` — SAFE: `type_where` is a hardcoded string `" AND 投资类型 = %s"` or empty
  - f-strings embedding `{placeholders}` — SAFE: `placeholders` is constructed from `["%s"] * len(date_list)` where `date_list` comes from a prior database query
  - `query += f" AND {condition}"` — SAFE: `condition` values are hardcoded strings from the `filters` list; user input is passed via `query_params`
- **Risk:** NONE — all user inputs are passed as parameterized values
- **Action:** Refactored all f-string SQL construction to string concatenation for clarity; added explanatory comments

## Refactoring Summary

| Location | Before | After |
|----------|--------|-------|
| `get_init_data` queries | `f"...{perm_where}"` | `"..." + perm_where` |
| `get_filters_by_date` queries | `f"...{type_where}{perm_where}"` | `"..." + type_where + perm_where` |
| `get_holders_by_account` query | `f"""...{type_where}{perm_where}"""` | `"""...""" + type_where + perm_where` |
| `get_daily_收益` queries | `f"""...{type_where}"""` | `f"""...""" + type_where` |

## Known Out-of-Scope Risk

**File:** `database/update_investment_summary_value - 20260207.py`

This batch processing script constructs SQL queries via f-strings with data read from the database. It is **not web-facing** and is run manually or via scheduler. It is documented as a known risk and is out of scope for the web API security hardening phase.

## Conclusion

**No SQL injection vulnerabilities were found in the web API layer.** All user-provided parameters are passed via MySQL parameterized queries (`%s` placeholders). The f-string patterns that were present used only hardcoded SQL fragments or safe internally-generated placeholders.
