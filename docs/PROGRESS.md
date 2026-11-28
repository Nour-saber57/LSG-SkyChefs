# Progress tracker

Last updated: 2026-11-28

## Done in this iteration (implemented **and** tested)

| Item | Verification |
|---|---|
| Missing `pillow` dependency; `alembic`, `tzdata` added | clean install starts |
| Stable per-session CSRF token (multi-tab safe) | `test_csrf_token_is_stable_across_tabs`, `test_csrf_token_is_bound_to_session` |
| Security headers (CSP, frame, referrer, HSTS when secure) | `test_security_headers`, E2E "no CSP violations" |
| Login page redirects signed-in users; expired sessions on pages redirect to sign-in | `test_login_page_redirects_signed_in_users`, `test_browser_pages_redirect_instead_of_json_errors`, E2E |
| `/ready` database check | `test_health_and_readiness` |
| Course responses closed after the course ends | `test_courses.py` |
| Alembic migrations (idempotent baseline + lifecycle), automatic SQLite backup | `test_migrations.py` (legacy schema upgrade, idempotency, restart persistence) |
| Unified HR request lifecycle for all 5 services, legacy rows migrated | `test_requests.py` |
| Employee My Requests (filters, paging, detail, timeline, cancel) | API tests + E2E |
| HR Request Management (search, filters, paging, assign, priority, deadline, decisions, replies, internal notes, overdue) | API tests + E2E |
| In-app notifications (bell, page, read state, dedupe) | `test_notifications_flow`, `test_notification_dedupe`, E2E |
| Audit log (logins, failures, request actions, account creation) + HR page | `test_actions_are_audited`, `test_invalid_credentials_are_rejected_and_audited` |
| HR overview with real statistics; employee dashboard figures | `test_stats_use_real_data`, E2E |
| CI workflow (pytest + Playwright) | file added; **not yet run on GitHub** |

Test results at the time of writing: **48 passed** (`python -m pytest backend/tests`),
**14/14 end-to-end checks passed** (`node e2e/request_flow.e2e.js`).

## Not yet started / waiting

See the roadmap in `ARCHITECTURE.md` §8 and open questions in `QUESTIONS.md`.

## Known limitations

* Only one HR role exists; every HR admin can act on every request (Q-B1).
* No default processing deadlines until HR confirms them (Q-D1); HR can set a deadline per request.
* Overdue reminders are not sent yet (needs the worker, roadmap item 5).
* Tested on SQLite only; PostgreSQL compatibility is designed for but has not been run.
* Original per-service tables remain in the database (read-only) for traceability.
* The previously committed course image is still in Git history.
