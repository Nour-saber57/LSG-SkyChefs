# Phase 1 — Repository inspection report

Inspected on branch `claude/confident-turing-fdeaog` at commit `cb1c7db`. Every
finding below was checked against the code and, where marked **(runtime)**,
reproduced against a running server or a test.

## Completed features (before this work)

| Area | State |
|---|---|
| Shared login (email or employee ID), role detected server-side | Working |
| Argon2 hashing, dummy-hash timing protection, login rate limiting (per IP and per identity) | Working |
| Cookie sessions (HttpOnly, SameSite=Lax, hashed token in DB, expiry) | Working |
| CSRF header check on state-changing requests | Working, but see bug 2 |
| Origin check, TrustedHost, `extra="forbid"` request bodies | Working |
| Salary, HR letter, holiday, insurance, insurance-change submission | Stored; no processing |
| Courses: create (with validated image upload), enroll/excuse, statistics, archive | Working, see bug 5 |
| Activities: create, all/selected recipients with backend filtering, archive | Working |
| CLI account creation; admin-only registration API | Working |
| Tests | 2 activity tests |

## Partially completed

* **HR services** — employees submit, HR can *read* lists, but there is no status,
  reply, assignment, decision, history, or employee-side tracking.
* **Insurance change** — the request stored only a timestamp and employee id;
  HR had nothing to act on.
* **Activities UI** — the employee page loads at most 100 items with no paging.
* **Account management** — API registration only accepts emails; no UI,
  deactivation, editing or password reset.

## Missing

Request lifecycle, My Requests, HR request management, notifications,
automation/reminders, audit log, password reset, employee directory and
profiles, document issuance, investigations, reports, migrations, deployment
configuration, CI, user documentation.

## Confirmed bugs

| # | Bug | Evidence | Status |
|---|---|---|---|
| 1 | `Pillow` imported by `courses/dashboard.py` but missing from `requirements.txt`: a clean install cannot start the app | **(runtime)** `ModuleNotFoundError: No module named 'PIL'` | Fixed |
| 2 | `GET /api/v1/auth/csrf` rotates the token on every call; the frontend calls it before every write, so two tabs or two parallel requests invalidate each other | **(runtime)** an earlier token returned `403 Invalid CSRF token` | Fixed: per-session HMAC token |
| 3 | Insurance `employee_code` is free text and not checked against the account | **(runtime)** any code accepted | Mitigated: request is tied to the signed-in account; the code is stored as "provided by employee" and the field is optional. Final rule needs the company's ID system (Q-A2) |
| 4 | Signed-in users visiting `/` see a "welcome" card instead of being redirected | **(runtime)** `GET /` returned 200 | Fixed: server 303 redirect |
| 5 | Course responses accepted after the course ended | Code: no date check | Fixed: closed after the end date (Cairo time). Separate enrolment deadline awaits Q-C1 |
| 6 | `/health` does not check the database | Code | Fixed: `/ready` runs `SELECT 1` |
| 7 | No CSP, X-Frame-Options, Referrer-Policy, HSTS | **(runtime)** headers absent | Fixed |
| 8 | An uploaded course image was committed to Git although `backend/course_images/` is in `.gitignore` | `git ls-files` | Untracked (still exists in Git history — see note) |
| 9 | Opening a page after the session expired showed raw JSON `{"detail":"Sign in required"}` | Found during E2E testing | Fixed: pages redirect to sign-in / home |
| 10 | 379 KB background image inlined as base64 in `index.html` (no caching; blocks a strict CSP together with the inline script) | File size | Moved to `frontend/login-bg.jpg` and `frontend/login.js` |

Note on bug 8: removing a file from tracking does not remove it from history.
If that image is confidential, the history must be rewritten — that needs
your approval because it changes published commits.

## Items from the previous review that were not (fully) confirmed

* *Uploaded course images on local disk* — true, and acceptable for a single
  server if the directory is on a backed-up persistent volume
  (`COURSE_IMAGES_DIR`). Object storage is only needed for multi-server hosting.
* *File naming inconsistent* — confirmed (`activites.py`, `HrLetter.py`,
  `insuranceRequest.py`, courses and activities under `courses/`). Not renamed
  yet to keep this change reviewable; planned as a separate mechanical commit.

## Security risks still open

* No password reset, no admin deactivation UI, no session revocation on
  deactivation (an inactive user's existing session *is* rejected because
  `active` is checked on every request).
* Rate limiting keys on the client IP; behind a reverse proxy uvicorn must run
  with `--proxy-headers --forwarded-allow-ips=<proxy ip>` or all users share one
  bucket.
* The login page loads Google Fonts (sends visitor IPs to Google). Self-hosting
  the font is recommended if that is a policy concern.
* The login page contains a hand-drawn LSG Sky Chefs logo. It is not verified
  against official brand assets (Q-G3).

## Architectural weaknesses

* Each service had its own table and endpoints → adding processing would have
  meant five copies of the same logic. **Addressed** with one `hr_requests`
  table, a shared workflow and a service layer.
* Schema managed by `create_all` + start-up `ALTER TABLE`. **Addressed** with Alembic.
* Dual import style (`if __package__ == "login"`) to support starting from
  `backend/`. Kept for compatibility; the recommended start command is now
  `uvicorn backend.login.main:app` from the repository root.
* Frontend: one HTML page with all panels and a 1,000-line script. Works, but
  each new module grows it; see the frontend proposal in `SYSTEM_ARCHITECTURE.md`.
