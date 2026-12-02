# Phase 3 — Implementation report

Branch `claude/confident-turing-fdeaog` · December 2026 · Migration **0005** · Not merged, not deployed.

Scope: the Phase 3 business requirements brief. The existing system was extended, not rebuilt.
Starting point and design decisions: `docs/PHASE3_GAP_ANALYSIS.md`. Test evidence:
`docs/PHASE3_TEST_REPORT.md`. Access rules: `docs/SECURITY_PERMISSIONS.md`.

Status words:
* **Done** — built end to end (database → service → API → screen → tests).
* **Done (provisional)** — built, but a company policy value it uses is not confirmed. That value is
  editable in Settings and listed in `docs/OPEN_QUESTIONS.md`.
* **Partial** — some of the requirement is not built; the gap is stated.
* **Not built** — nothing exists yet.

## 1. Coverage

| Brief | Requirement | Status | Where |
|---|---|---|---|
| 5.1 | Salary certificate (مفردات المرتب): request, immediate acknowledgement with the approved text, 48 h target, HR attaches file, marks ready (never automatic), employee notified with the approved text, collection recorded | Done (provisional: 48 h counted in working hours) | `hr_services/letters.py`, flow `document` |
| 5.2 | Embassy letter: embassy, appointment date (not in the past) and time, attachments, 48 h, clarification, approve/reject, ready, collected | Done (provisional unit) | flow `approval_document` |
| 5.3 | Holiday request: verify only, no invented balances | Done (verified unchanged; no balance logic) | existing |
| 5.4 | Insurance letter: employee number from the account (not typed), 48 h, ready, collected | Done (provisional unit) | `letters.py` |
| 5.5 | Job title letter: one button, no text, duplicate prevention, 48 h. The job title on record is never changed. | Done (provisional unit) | `letters.py` (`single_open`) |
| 5.6 | Activities: notify invited employees on material edits (title, dates, place) and on cancellation | Done | `courses/activities.py` |
| 5.7 | Courses: evaluations | Done | see 6.3 |
| 6.1 | Medical certificate: file required, 24 h target, approved acknowledgement text, restricted, audited, no medical detail in notifications, no automatic approval or payroll effect | Done (provisional: also accepted on non-working days) | `hr_services/medical.py`, flow `review` |
| 6.2 | Contract renewal: select employees, notice, status, notes, documents, CSV, optional expiry reminders. Acknowledgement is not a signature. No automatic renewal or termination. | Done (reminders off until configured) | `contracts.py` |
| 6.3 | Course surveys: HR questions, open/close dates, publish, statistics, CSV export, five-point scale, defaults, one response per employee, acceptance ≠ attendance, honest visibility wording | Done (provisional defaults) | `courses/surveys.py` |
| 6.4 | Disciplinary: fixed private notice, collection recorded, optional acknowledgement, dedicated permission, no automatic penalties | Done | `disciplinary.py` |
| 6.5 | Complaints: lifecycle submitted → under review → awaiting clarification → under investigation → resolved → closed; people concerned excluded; no anonymity promise | Done | `complaints.py` |
| 7 | Clarification requests with employee reply | Done | `/api/v1/requests/{id}/reply` |
| 7 | Deadline units (elapsed hours, working hours, working days), Africa/Cairo calendar | Done (provisional unit per service) | `business_calendar.add_target`, policy `request_targets` |
| 7 | HR-editable message templates | Done | policy `message_templates`, Settings |
| 7 | Overdue: event on the timeline, HR notification, optional employee notice, idempotent | Done | `automation/scans.py` |
| 7 | Email/SMS delivery | **Not claimed.** The existing delivery job sends only when a provider is configured; none is configured (Q-13). Sensitive kinds are masked if one ever is. | `automation/scans.py` |
| 8–9 | Portal structure: employee services, "employee affairs" (notices, complaints, contracts), HR areas grouped by permission | Done | `frontend/js/layout.js` |
| 11 | Granular permissions, sensitive ones by explicit grant only, no self-grant, audited | Done | `permissions.py`, `/admin/permissions` |
| 13 | Within-target % (dashboard, reports per service, CSV column) | Done | `hr_requests/stats.py`, `reports.py` |
| 13 | Survey statistics and export; contract CSV | Done | |
| 13 | CSV formula-injection protection on every export | Done | `exports.csv_safe` |
| 13 | Clarification count | **Partial.** The number currently awaiting clarification is in the statistics API. A historical count is not reported. | `request_stats` |
| 3A–3F | Phases | Done; see §6 | |

## 2. What changed

### Database (migration 0005, additive)

* `users.permissions` (JSON, NULL = standard set)
* `documents.owner_type`, `documents.owner_id` (documents of complaints, notices and contracts)
* New tables:
  * `course_surveys`
  * `survey_responses` (unique per survey and employee)
  * `contract_renewals`
  * `disciplinary_notices`
  * `complaints`
  * `case_events` (shared timeline)
* No existing column is changed. The downgrade removes only what 0005 added. Data in these new tables
  is lost on downgrade, so take a backup first. The round trip is tested on SQLite and PostgreSQL.
* Schema reference regenerated: `docs/DATABASE_SCHEMA.md`.

### Request workflow

* **New categories:** `salary_certificate`, `embassy_letter`, `insurance_letter`, `job_title_letter`,
  `medical_certificate`. They use the existing inbox, timeline, documents, reports and automation.
* **New statuses:** `awaiting_clarification`, `ready_for_collection`, `collected`, `accepted`. Existing
  records and flows are unchanged.
* **New flows:** `document`, `approval_document`, `review`.
* **Category flags:**
  * `permission` — the HR permission the category needs;
  * `sensitive` — use generic notification text;
  * `single_open` — refuse a second open request;
  * `always_open` — accepted on non-working days.

### API (all new paths)

**Employee**

* Submissions:
  * `POST /api/v1/hr/services/salary-certificate/requests`
  * `POST /api/v1/hr/services/embassy-letter/requests`
  * `POST /api/v1/hr/services/insurance-letter/requests`
  * `POST /api/v1/hr/services/job-title-letter/requests`
  * `POST /api/v1/hr/services/medical-certificate/requests` (multipart; files saved in the same transaction)
* Clarification reply: `POST /api/v1/requests/{id}/reply`
* Complaints:
  * `GET`/`POST /api/v1/complaints`
  * `GET /api/v1/complaints/{id}`
  * `POST /api/v1/complaints/{id}/reply`
  * `POST /api/v1/complaints/{id}/documents`
  * `GET /api/v1/complaints/handlers`
* Disciplinary notices: `GET /api/v1/notices`, `POST /api/v1/notices/{id}/acknowledge`
* Contracts: `GET /api/v1/contracts`, `GET /api/v1/contracts/{id}`, `POST /api/v1/contracts/{id}/acknowledge`
* Surveys:
  * `GET /api/v1/surveys/pending`
  * `GET /api/v1/courses/{id}/survey`
  * `POST /api/v1/courses/{id}/survey/responses`

**HR**

* Permissions: `GET /api/v1/admin/permissions`, `PUT /api/v1/admin/permissions/{user_id}`
* People picker: `GET /api/v1/admin/people`
* Contracts (`/api/v1/admin/contracts`):
  * the list, `.csv` export and `POST` to create
  * per file `/{id}`: `GET`, `PATCH`, and `POST` to `/notify`, `/status`, `/notes`, `/documents`
* Disciplinary (`/api/v1/admin/disciplinary`):
  * the list and `POST` to create
  * per notice `/{id}`: `GET`, `PATCH`, and `POST` to `/actions`, `/documents`
* Complaints (`/api/v1/admin/complaints`):
  * the list
  * per complaint `/{id}`: `GET`, and `POST` to `/transition`, `/messages`, `/assign`, `/exclusions`, `/documents`
* Surveys:
  * `GET`/`PUT /api/v1/admin/courses/{id}/survey`
  * `POST /api/v1/admin/courses/{id}/survey/publish`
  * `GET /api/v1/admin/reports/surveys`, `/{id}`, `/{id}.csv`
* **Changed (additive):**
  * `GET /api/v1/admin/dashboard` adds `cases` (counts for the modules the account holds).
  * `GET /api/v1/admin/reports/requests` adds `closed_with_target`, `closed_within_target` and
    `within_target_percent` per service.
  * The requests CSV gains two columns at the end: decision time and "within target". Existing column
    positions are unchanged.

### Automation

* `scan.overdue_requests`:
  * notifies only staff who hold the category's permission;
  * records one internal *overdue* event per deadline;
  * optionally tells the employee (off by default);
  * uses private kinds for medical.
* `scan.survey_reminders` (days before closing), deduplicated per survey, closing date and offset.
* `scan.contract_expiry` (days before the contract end). Off while the list is empty, which is the default.

### Screens

* **Employee:**
  * forms for the five new services (insurance letter and job title letter sit on the insurance page);
  * clarification reply in *My requests*;
  * *Complaints*;
  * *HR notices* (disciplinary notices and contract renewals);
  * pending evaluations on *Courses*, and the evaluation form.
* **HR:**
  * *Contract renewals*, *Disciplinary notices*, *Complaints*, *Course evaluations* (questions, dates,
    visibility, publish, results with distribution bars, CSV) and *Permissions*;
  * service targets, reminders and message templates in *Settings*;
  * dashboard and reports adapt to the account's permissions.
* The navigation shows only what the account may open. The server enforces the same rules.

## 3. Employee and HR experience

* **Employee:**
  * every new request gets an immediate reference and the approved acknowledgement text;
  * when HR needs information, the request shows a warning and a reply box;
  * when a document is ready, the employee gets the approved "please collect" text;
  * notices and contract renewals have their own page with a plain explanation that confirming means
    "I have seen it", not consent.
* **HR:**
  * each service follows a fixed sequence of buttons: start review → ready → record collection;
  * deciding and collection steps ask for confirmation;
  * an account with only complaint or permission duties sees a short home page with just its areas,
    not empty request charts;
  * within-target % is measured at HR's decision (for documents: "ready for collection"), so the time
    an employee takes to collect is not counted against HR.

## 4. Defects found and fixed during Phase 3 verification

| Defect | Effect | Fix |
|---|---|---|
| `el()` set a textarea's text as an attribute (pre-existing, since `b64e599`) | Saved public holidays showed as empty in Settings, and saving the form erased them. The same would have blanked message templates and disciplinary notes. | `frontend/js/core.js`; browser regression check |
| Settings form wider than a phone screen | Horizontal scrolling at 390 px | `.form` grid column limited to the screen width; provisional badge wraps |
| HR dashboard for accounts without the request inbox | Errors and an empty page for complaint-only or permission-only staff | Permission-aware dashboard |
| Within-target measured at final close | Documents counted late when the employee collected late | Measured at HR's decision |
| Salary certificate purpose stored twice | Shown twice to HR | Stored as a labelled detail only |
| Complaint "reopen" labelled "start review" | Misleading button | Labelled "reopen" or "resume" |

## 5. Limitations and decisions still needed

* All provisional values are listed in `docs/OPEN_QUESTIONS.md`, section *Phase 3*.
* The deadline clock does not pause while a request awaits the employee's clarification. HR can move
  the deadline by hand (P3-03).
* No document generation (letters are prepared outside the portal and attached). This awaits approved
  templates (Q-14).
* No email/SMS provider is configured (Q-13); notifications are in the portal only.
* Medical certificates have no payroll or attendance integration, on purpose (Q-05).
* Organisation-scoped access (for example a supervisor seeing only their department) is not built (Q-02, Q-04).

## 6. Phases

| Phase | Content | Commit(s) |
|---|---|---|
| 3A | Repository inspection, baseline tests, gap analysis | `docs/PHASE3_GAP_ANALYSIS.md` |
| 3B | Permissions, new request services, clarification, deadline units, templates | `3f1f0b1` |
| 3C–3E | Surveys, activity notices, contracts, disciplinary, complaints (backend) | `455101a` |
| 3F | Screens, navigation, settings | `0630396` |
| 3F | Dashboard and reports, browser test, defect fixes | `338ad81` |
| 3F | Migration round-trip test, documentation | this commit |

## 7. Deployment

Nothing has been pushed or deployed. Once approved:

1. Back up the database. The migration runner copies SQLite files automatically; PostgreSQL needs `pg_dump`.
2. Deploy the code and run `python -m backend.migrate`. The application also migrates on start, and
   PostgreSQL uses an advisory lock.
3. Grant the first sensitive permission on the server:
   `python -m backend.permissions grant <identity> access_admin`. That person then grants `medical`,
   `complaints` and `disciplinary` from the *Permissions* page. Until then nobody can see medical
   certificates, complaints or disciplinary notices.
4. Review *Settings*. Confirm or change:
   * service targets and their unit;
   * message templates;
   * survey and contract reminder days;
   * the employee overdue notice;
   * the disciplinary acknowledgement.
5. Smoke test with a test account: submit and process a salary certificate, then check the dashboard
   and reports.
6. Rollback, if needed: `cd backend && alembic downgrade 0004`. This removes Phase 3 tables and their
   data, so restore from the backup instead if Phase 3 data must be kept.
