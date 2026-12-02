# System architecture

Describes the system as built (main at the time of the 2026-12 audit). Findings and planned
changes: docs/AUDIT_2026-12.md and docs/PRODUCT_ROADMAP.md.

Status key: ✅ implemented and tested · 🟡 proposed / awaiting a decision

## 1. System overview

```mermaid
flowchart LR
  B[Browser — Arabic RTL UI] -->|HTTPS · session cookie + CSRF header| R[Reverse proxy / TLS]
  R --> A[FastAPI app<br/>backend.login.main]
  A --> DB[(PostgreSQL in production<br/>SQLite in development)]
  A --> F[(Persistent volume:<br/>documents, course images)]
  W[Automation worker<br/>python -m backend.automation.worker] --> DB
  W -.->|email / SMS adapters| X[SMTP / SMS provider 🟡]
```

Sized for ~1,100 registered users: one application server, one PostgreSQL
database and one worker process. No Redis, broker or separate frontend
server. Everything scales out later (more app instances behind the proxy;
several workers are safe because jobs are claimed atomically).

## 2. Backend layout

```
backend/
  config.py            environment settings (.env)                         ✅
  policies.py          HR-editable business rules (DB) + Settings API      ✅
  business_calendar.py working days, deadlines, Cairo time, test clock     ✅
  i18n.py              Arabic backend messages (English-ready)             ✅
  security.py          hashing, password rules, one-time passwords         ✅
  database.py          User, Department, LoginSession, LoginLimit          ✅
  accounts.py          employee/department management, profile, password   ✅
  documents.py         secure attachments (requests, courses, cases); access follows the owning record ✅
  permissions.py       HR permissions, route rules, CLI (Phase 3)          ✅
  cases.py             shared case timeline, people picker (Phase 3)       ✅
  contracts.py, disciplinary.py, complaints.py   Phase 3 case modules      ✅
  exports.py           CSV with formula-injection protection               ✅
  notifications.py     in-app notifications (+ bulk, dedupe)               ✅
  audit.py             audit log + API                                     ✅
  reports.py           HR/employee dashboards, reports, CSV export         ✅
  hr_requests/         workflow, models, service (rules), router           ✅
  hr_services/, insurance/   submission endpoints per service (letters.py, medical.py in Phase 3) ✅
  courses/             courses (dashboard.py), activities, audience, surveys.py (Phase 3) ✅
  automation/          events, jobs (queue), scans, delivery, worker, API  ✅
  migrations/          Alembic 0001 baseline · 0002 lifecycle · 0003 accounts · 0004 file storage · 0005 Phase 3 ✅
  login/               app factory, auth, pages, CLI                       ✅
  tests/               130 pytest tests (SQLite per test; PostgreSQL via TEST_POSTGRES_URL) ✅
frontend/              Arabic RTL app (ES modules, no build step)          ✅
e2e/                   Playwright browser tests: request_flow, phase3 (shared harness.js) ✅
api/index.py, vercel.json  Vercel entry point and configuration (demo)    ✅
```

## 3. Data model

```mermaid
erDiagram
  departments ||--o{ users : contains
  users ||--o{ hr_requests : submits
  users ||--o{ hr_requests : "assigned / decided"
  hr_requests ||--o{ request_events : timeline
  hr_requests ||--o{ documents : attachments
  courses ||--o{ documents : materials
  courses ||--o{ course_recipients : "selected employees"
  courses ||--o{ course_departments : "selected departments"
  courses ||--o{ course_decisions : responses
  activities ||--o{ activity_recipients : "selected employees"
  activities ||--o{ activity_departments : "selected departments"
  users ||--o{ notifications : receives
  notifications ||--o{ notification_deliveries : "email / SMS copies"
  automation_jobs ||--o{ automation_runs : attempts
  users ||--o{ audit_logs : actor
```

Key choices:

* **One request table + one timeline table** for every HR service; private HR
  notes are timeline entries flagged `internal`. Service-specific fields are
  validated JSON in `details`.
* **Audiences** (`all` / `selected`) with employee and department link tables.
  Department membership is resolved at read time, so moving an employee moves
  their visibility.
* **Soft deletion everywhere** (courses `deleted_at`, documents `deleted_at`,
  activities/courses `archived_at`). Nothing employee-related is purged
  automatically.
* **Policies in `app_settings`** (key → JSON) with code defaults and
  validation; values marked provisional until confirmed.
* **UTC epoch timestamps**; business rules evaluated in Africa/Cairo.
* Migrations add columns in place (no table rebuild on SQLite) and are
  verified to upgrade, downgrade and re-upgrade.

## 4. Request lifecycle ✅

```mermaid
stateDiagram-v2
  direction LR
  state "Inquiry (salary)" as I {
    [*] --> pending
    pending --> under_review
    pending --> responded
    under_review --> responded
    responded --> under_review
    responded --> resolved
    pending --> cancelled
  }
  state "Approval (letters, holidays, insurance)" as P {
    [*] --> p_pending
    p_pending --> p_review: start review
    p_review --> approved
    p_review --> rejected: reason required
    approved --> completed
    p_pending --> p_cancelled: employee
  }
```

Submission: working-day check → validation → save → reference
(`SAL-2026-000123`) → deadline = N working days → acknowledgment to the
employee → alert to every active HR administrator → audit entry. Only HR
moves a request forward; only the owner cancels; conditional updates reject
stale edits; the deciding administrator is recorded.

## 5. API summary (new in this phase)

| Area | Endpoints |
|---|---|
| Employees (HR) | `GET/POST /api/v1/admin/employees`, `GET/PATCH /api/v1/admin/employees/{id}`, `POST …/{id}/deactivate · activate · reset-password · revoke-sessions · contact/{approve,reject}` |
| Departments (HR) | `GET/POST /api/v1/admin/departments`, `PATCH /api/v1/admin/departments/{id}` |
| Profile (any user) | `GET /api/v1/profile`, `PUT /api/v1/profile/contact`, `POST /api/v1/profile/password` |
| Documents | `POST /api/v1/requests/{id}/documents` (owner), `POST /api/v1/admin/requests/{id}/documents`, `POST /api/v1/admin/courses/{id}/documents`, `GET /api/v1/documents/{id}/download`, `GET /api/v1/admin/documents`, `DELETE /api/v1/admin/documents/{id}` |
| Courses | `POST/GET /api/v1/admin/courses`, `GET/PUT /api/v1/admin/courses/{id}` (multipart), `GET …/{id}/responses`, `POST …/{id}/archive · restore`, `DELETE …/{id}` (soft); employee `GET /api/v1/courses?when=`, `PUT /api/v1/courses/{id}/decision` |
| Activities | `POST/GET /api/v1/admin/activities`, `PUT …/{id}`, `DELETE …/{id}` (archive), `POST …/{id}/restore`; employee `GET /api/v1/activities?when=&q=` |
| Dashboards/reports | `GET /api/v1/dashboard`, `GET /api/v1/admin/dashboard`, `GET /api/v1/admin/reports/requests[.csv]`, `GET /api/v1/admin/reports/courses` |
| Settings | `GET/PUT /api/v1/admin/settings`, `GET /api/v1/calendar/today` |
| Automation (HR) | `GET /api/v1/admin/automation/overview · jobs · deliveries`, `POST …/jobs/{id}/retry`, `POST …/run` |

Changed: course and activity lists now return `{items, total, page, page_size}`;
course create/update accept optional `end_date` and audiences; the old
`/api/v1/user/dashboard` placeholder was replaced by `/api/v1/dashboard`.

## 6. Automation ✅

Database-backed job queue (`automation_jobs`, `automation_runs`) and a worker.

| Property | How |
|---|---|
| Persistence | Jobs are rows; restarts lose nothing |
| Multi-worker safety | Claim = conditional `UPDATE … WHERE status='queued'`; lock expiry recovers jobs of a dead worker |
| Duplicate prevention | Unique `idempotency_key` per job; unique `dedupe_key` per notification |
| Retries | Exponential backoff (1, 2, 4… min) up to `max_attempts`, each attempt logged |
| Schedules | Periodic scans queued once per interval: overdue requests (5 min), course reminders (hourly), activity reminders (hourly), email/SMS dispatch (1 min) |
| Configuration | Reminder days, overdue repeat interval and SLA targets in Settings |
| Time zone | Africa/Cairo for "days before start" and working days |
| Human control | Automation never approves/rejects; it only notifies |

Run it with `python -m backend.automation.worker` in production
(`RUN_AUTOMATION_IN_PROCESS=false` on the web server). In development the API
runs the same loop in a background thread.

Channels: in-app always; email (`off`/`log`/`smtp`) and SMS (`off`/`log`)
copies only to HR-validated contacts. `log` records a **simulated** delivery
and is never shown as delivered.

## 7. Frontend

### Built now ✅
Arabic-first, right-to-left, responsive application with no build step:
`app.html` shell, native ES modules (`js/core.js` components, `js/layout.js`
navigation, one module per screen in `js/pages/`), every string in
`js/i18n.js`, CSS logical properties so a left-to-right English version is a
catalog + `dir` switch. Strict CSP (`script-src 'self'`), text inserted only
via `textContent`.

### React + TypeScript migration (recommendation, not approved)

| | Current (vanilla modules) | React + TypeScript + Vite |
|---|---|---|
| Today | Works, tested, no tooling | 2–3 weeks to port ~20 screens, retest |
| Type safety vs API | None (runtime errors) | Types generated from OpenAPI catch contract breaks at build time |
| Reuse (tables, forms, dialogs) | Helper functions | Components with state, easier to keep consistent |
| Testing | Playwright only | Component tests + Playwright |
| Operations | Static files | Static files (Node needed only at build time) |
| Hiring/handover | Any web developer | Very common skill set |

Recommendation: migrate once the open business modules (documents
templates, investigations) are specified, screen by screen behind the same
URLs and the same backend API, so nothing changes for users or the backend.
Until then the current frontend is maintainable for this scope.

## 8. Security summary ✅
Argon2 hashing · one-time passwords + forced change · password rules ·
session revocation on deactivation, role change, reset and password change ·
per-session CSRF token · origin check · strict CSP and security headers ·
object-level authorization on requests, documents and courses (404 for
others' items) · rate-limited login · upload type/content verification,
random storage names, attachment-only downloads with sandbox CSP · CSV
formula-injection protection · audit log for sign-ins, decisions, account,
document, course, activity and settings changes · no secrets or personal data
in logs (delivery log masks destinations and omits message bodies).

## 9. Investigations (proposal only 🟡)
A separate module with its own permission (`investigations.view/manage`)
granted to named investigators only — not to the general HR role — separate
tables (`investigation_cases`, `case_parties`, `case_evidence`,
`case_events`), evidence stored in a separate restricted directory, every
read audited, and no employee visibility unless the procedure says so.
Nothing is built until the procedure and access rules are confirmed.

## 10. Deployment

* Development: SQLite file, in-process automation thread.
* Vercel (demo/staging): serverless function, Neon PostgreSQL, files in the database, daily Vercel Cron — docs/DEPLOYMENT_VERCEL.md.
* Production: not decided (OPEN_QUESTIONS Q-10); recommended an always-on app server + worker + managed PostgreSQL + object storage with tested backups (audit F-01).

Roadmap: docs/PRODUCT_ROADMAP.md.

## 11. Phase 3 additions (December 2026)

Details: docs/PHASE3_IMPLEMENTATION_REPORT.md. Permissions: docs/SECURITY_PERMISSIONS.md.

* **Request services stay one engine.**
  * The five new services are categories in `hr_requests/workflow.py`, with three new flows:
    * `document`: review → ready for collection → collected;
    * `approval_document`: approve before ready;
    * `review`: medical, accepted or rejected.
  * Category flags `permission`, `sensitive`, `single_open` and `always_open` carry the
    service-specific rules, so the shared service and router hold no per-service logic.
  * Submission endpoints (`hr_services/letters.py`, `medical.py`) only validate input and call
    `service.submit`. `on_created` saves medical files in the same transaction.
* **Deadlines.** `policies.request_targets` gives each new service an amount and a unit (elapsed
  hours, working hours or working days). `business_calendar.add_target` computes the deadline. Older
  services keep `request_sla_working_days`.
* **Templates.** `policies.template(db, key, reference=)` returns HR's wording, or the catalog text `tpl.*`.
* **Cases.** Contracts, disciplinary notices and complaints:
  * have their own tables, plus one shared `case_events` timeline (`cases.py`: `add_event`, `timeline`);
  * attach documents through `documents.owner_type/owner_id`;
  * check employee ownership through the `EMPLOYEE_ACCESS` registry.
* **Permissions.** `users.permissions` (NULL = standard set) is enforced in three places:
  * `ADMIN_ROUTE_RULES`, in `require_admin` (deny by default);
  * per request category;
  * per document owner, and per audit entity type (`CONFIDENTIAL_ENTITIES`).
* **Private notifications.** Kinds starting with `private.` carry generic text. The delivery job
  replaces their email/SMS copy with fixed text.
* **Automation.** New scans run on the existing job runner: `scan.survey_reminders` and
  `scan.contract_expiry`. `scan.overdue_requests` now writes one internal *overdue* event per
  deadline and notifies only staff with the category's permission.
* **Statistics.** Within-target is measured at `coalesce(decided_at, completed_at)`: HR's part ends
  at its decision, so for documents the time waiting for collection is not counted.
