# Phase 3 — Test report

Results of runs actually executed on 2026-12-02, branch `claude/confident-turing-fdeaog`, in the
development container (Python 3.13.18, Node 22.23.5, PostgreSQL 16.15, Chromium via Playwright).
All test data is synthetic. No real employee, medical, national ID, salary or disciplinary data is
used anywhere.

## 1. Summary

| Suite | Command | Result |
|---|---|---|
| Backend, SQLite | `python -m pytest backend/tests -q` | **130 passed** |
| Backend, PostgreSQL 16 | `TEST_POSTGRES_URL=postgresql://…/postgres python -m pytest backend/tests -q` | **128 passed, 2 skipped** (the 2 skipped tests build a legacy SQLite file and run on SQLite only) |
| Migration 0005 round trip (upgrade → downgrade to 0004 → upgrade, data kept) | part of both runs above | passed on SQLite and PostgreSQL |
| Schema document is current | `test_schema_document_is_current` | passed |
| Browser test, Phase 3 | `node e2e/phase3.e2e.js` | **18 checks passed** |
| Browser test, existing flow (regression) | `node e2e/request_flow.e2e.js` | **13 checks passed** |

Baseline before Phase 3 (from `docs/TEST_REPORT.md`): 101 backend tests and 13 browser checks.
All of them still pass.

## 2. Backend tests added (28)

**`test_phase3_requests.py` (14)**

* salary certificate full cycle with the approved acknowledgement and "ready" texts;
* the "ready" template is configurable;
* embassy letter validation (past appointment refused) and clarification round trip;
* the insurance letter takes the employee number from the account;
* the job title letter is one click, refuses duplicates and never changes the job title;
* medical certificate:
  * file required and validated;
  * restricted to the `medical` permission;
  * accepted on a non-working day;
* private notifications are generic in email/SMS copies;
* the overdue scan records one event and respects permissions;
* permission management rules (no self-grant, sensitive permissions explicit, audit);
* an employee cannot reach admin endpoints or other employees' requests;
* within-target is counted at HR's decision, not at collection (dashboard, report, CSV);
* dashboard case counts follow permissions.

**`test_phase3_surveys.py` (5)**

* identified survey lifecycle: draft → publish → answer once → results → CSV with formula injection
  neutralised;
* aggregate results hide names;
* a survey is not open before the course starts, and needs the training permission;
* the reminder scan is idempotent;
* activity edits and cancellations notify invited employees.

**`test_phase3_cases.py` (8)**

* contract renewal cycle;
* contract expiry reminders are off by default;
* contracts require the permission;
* disciplinary notice flow and privacy (internal fields never reach the employee);
* the disciplinary acknowledgement can be switched off;
* complaint lifecycle;
* HR staff named in a complaint are excluded from it (404, no notification, not assignable);
* complaint validation.

**`test_migrations.py` (1 added)**

* 0005 downgrades to 0004 and upgrades again; an existing user row survives; Phase 3 tables and
  columns are removed and restored.

## 3. Browser checks (`e2e/phase3.e2e.js`)

Five HR accounts with different permission sets and one employee, all synthetic (`e2e/seed.py`):

1. **Navigation.** It shows only permitted sections, and the server refuses hidden ones (403).
2. **Dashboard.** Every HR account gets a working dashboard. Complaint-only and permission-only
   staff get a short page.
3. **Salary certificate.** The approved acknowledgement text appears immediately, and a duplicate
   is refused.
4. **Salary certificate, HR side.**
   * "Ready" is a manual step, offered only after review.
   * The employee gets the approved "ready" text.
   * HR records collection.
5. **Embassy letter.** A past appointment is refused; a valid one is accepted with an `EMB-`
   reference.
6. **Insurance and job title letters.**
   * The insurance letter shows the account's employee number.
   * The job title letter has no input fields, submits with one button and refuses a duplicate.
7. **Medical certificate.**
   * A file is required and the private acknowledgement is shown.
   * Standard HR gets 404; medical HR can open it.
   * HR notifications do not contain the employee's notes.
8. **Complaint confidentiality.** The form says it is not anonymous. The HR person it concerns gets
   404 and does not see it in the list.
9. **Complaint flow.** HR asks for clarification, the employee answers, HR records the outcome, and
   the employee sees it.
10. **Disciplinary notice.** The employee sees only the fixed private text, never the internal
    reference. The employee acknowledges; HR records collection.
11. **Contract renewal.** HR notifies through the people picker; the employee acknowledges.
12. **Course evaluation.**
    * HR saves and publishes.
    * The employee answers from the "pending evaluations" card on a 1–5 scale.
    * A second answer is refused (409).
    * HR sees the distribution and comments.
13. **Reports.** They show the within-target % per service.
14. **Settings.**
    * The text boxes show the approved message texts.
    * Saved holidays are displayed and survive a save.
    * No template override is stored when the text is unchanged.
15. **Permissions page.**
    * The access administrator grants `medical`, and the grant takes effect at once.
    * The access administrator's own checkboxes are disabled, and the server refuses a self-change.
16. **Employee isolation.** Every Phase 3 admin endpoint answers 401, 403 or 404.
17. **Mobile, 390 px.** No horizontal scrolling on 10 new or changed screens.
18. **No errors.** No browser errors or blocked scripts.

Screenshots were reviewed after each run. Problems found that way and fixed:
* message templates and saved holidays were shown empty;
* the Settings page overflowed on phones;
* the salary purpose was shown twice;
* the complaint reopen button was mislabelled;
* the evaluation drawer header ran two values together.

## 4. Defects found by the tests and fixed

See `docs/PHASE3_IMPLEMENTATION_REPORT.md` §4. One was pre-existing: the `el()` textarea value bug,
which made saving Settings erase public holidays.

## 5. Not tested

* Real email/SMS delivery: no provider is configured, and none is claimed to work.
* Load and performance with production volumes.
* Screen-reader walkthrough with assistive technology. Semantics were checked in code: labels,
  fieldsets, `aria-live` and radio groups.
* Browsers other than Chromium.
* Restoring a production backup.
