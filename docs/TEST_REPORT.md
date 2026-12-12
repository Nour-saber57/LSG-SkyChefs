# Test report

Only results that were actually executed are listed. Update this file after each test run that
accompanies a change.

## 2026-12-02 — Phase 3 business requirements (branch `claude/confident-turing-fdeaog`)

Details: docs/PHASE3_TEST_REPORT.md.

| Suite | Command | Result |
|---|---|---|
| Backend, SQLite | `python -m pytest backend/tests -q` | **130 passed** (92.6 s) |
| Backend, PostgreSQL 16 | `TEST_POSTGRES_URL=… python -m pytest backend/tests -q` | **128 passed, 2 skipped** (SQLite-only migration tests) (136.4 s) |
| Migration 0005 round trip | `test_phase3_migration_downgrades_and_upgrades_again` | passed on SQLite and PostgreSQL |
| Browser, Phase 3 | `node e2e/phase3.e2e.js` | **18/18 checks passed** |
| Browser, existing flow | `node e2e/request_flow.e2e.js` | **13/13 checks passed** |
| Visual review | screenshots of all new screens, desktop and 390 px | Checked by eye; defects found and fixed are listed in docs/PHASE3_TEST_REPORT.md |

Not run: axe-core scan, email/SMS delivery (no provider), load test, browsers other than Chromium.

## 2026-12-02 — brand redesign of dashboards (branch `claude/confident-turing-fdeaog`)

| Suite | Command | Result |
|---|---|---|
| Backend, SQLite | `python -m pytest backend/tests -q` | **102 passed** (56.7 s) |
| Backend, PostgreSQL 16 | `TEST_POSTGRES_URL=… python -m pytest backend/tests -q` | **100 passed, 2 skipped** (SQLite-only migration tests) (94.7 s) |
| Browser end-to-end | `node e2e/request_flow.e2e.js` | **13/13 checks passed**, including "no browser errors or blocked scripts" |
| Visual review | screenshots of both dashboards with 22 synthetic requests: desktop 1366 px, phone 390 px, dark mode; HR request inbox and My Requests | Checked by eye. Found and fixed: gold stripes covering hero numbers, duplicated axis ticks on an empty chart, overlapping last date label, tracker connector leaving the card in RTL, label style shrinking animated numbers, queue avatars invisible in dark mode, answered requests shown as "due today" |

Not run for this change: axe-core accessibility scan (last run on the previous layout, 0 violations).

## 2026-12-02 — baseline for the audit (commit `1deaaec`, `main`)

Environment: Python 3.13.18, PostgreSQL 16.15, Node 22.23.5, Chromium (Playwright), Linux container.

| Suite | Command | Result |
|---|---|---|
| Backend, SQLite | `python -m pytest backend/tests -q` | **101 passed** (67.9 s) |
| Backend, PostgreSQL 16 | `TEST_POSTGRES_URL=… python -m pytest backend/tests -q` | **99 passed, 2 skipped** (SQLite-only migration tests) (107.6 s) |
| Browser end-to-end | `node e2e/request_flow.e2e.js` | **13/13 checks passed** |
| Accessibility (axe-core 4.10, WCAG 2 A/AA, automated) | ad-hoc Playwright script on 12 screens | **0 violations detected** (sign-in; employee home, holiday form, My Requests, courses, profile; HR dashboard, requests, employees, courses, settings, reports). Automated checks cover only part of WCAG; manual screen-reader testing not done |
| Endpoint authorization inventory | generated from the app's routes | 85 endpoints; public: sign-in ×3, `/health`, `/ready`, cron (own secret); every write except sign-in requires CSRF |
| GitHub Actions CI | history via GitHub API | 10 runs: 8 success; 2 failures in the browser test (runs 46193399602, 46194229459) caused by an aborted request logged during navigation — audit F-17. Latest run on `main` succeeded (backend + e2e) |

Backend test distribution: auth 21 · requests 19 · accounts 12 · automation 10 · courses 7 ·
deployment 7 · documents 7 · policies 7 · activities 5 · migrations 3 · reports 3.

### What the browser test covers
Sign-in by employee ID with role routing; Arabic RTL; HR creates an employee and gets a one-time
password; forced password change rejecting a national-ID-style password; salary inquiry with a PDF;
tracking in a side panel; HR assigns, reviews, adds a private note and responds; employee sees the
answer but not the note or staff names; department-targeted course with decline reason; requests
closed on non-working days; HR dashboard, reports, automation, audit, settings, departments,
documents, activities render; employees redirected away from HR pages; no horizontal scroll and
working menu on a 390 px phone; no browser errors.

### Security probes (live requests, 2026-12-02)
Confirmed weaknesses: HR admin can grant HR-admin rights (F-04); `/api/v1/auth/register` skips the
forced password change (F-08); notification body contains the HR reply text (F-07); employees cannot
reply in a request (F-09); a password typed as identity is stored in the audit log (F-12); sessions
have no idle timeout (F-03).

### After the audit documentation (same day)
Added `test_schema_document_is_current` (fails if docs/DATABASE_SCHEMA.md drifts from the
migrations). `python -m pytest backend/tests -q` → **102 passed** on SQLite.

### Not tested
Real Vercel deployment; real SMTP server; backup restore; load/performance; manual accessibility
with a screen reader; Safari/iOS and Android browsers on real devices.
