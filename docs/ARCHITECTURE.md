# Architecture

Status key: ✅ implemented and tested · 🟡 proposed, awaiting approval or business input

## 1. System overview

```mermaid
flowchart LR
  B[Browser<br/>employee / HR] -->|HTTPS, cookie session + CSRF header| R[Reverse proxy<br/>TLS termination]
  R --> A[FastAPI app<br/>backend.login.main]
  A --> DB[(PostgreSQL in production<br/>SQLite in development)]
  A --> F[(Course images<br/>persistent volume)]
  W[Job runner 🟡<br/>python -m backend.automation.worker] --> DB
```

One FastAPI process serves the API and the static frontend. A separate job
runner process (planned) handles time-based automation. No Redis or message
broker is needed at this scale (see §6).

## 2. Backend layout

```
backend/
  config.py              Settings (env / .env)                          ✅
  database.py            Base, User, LoginSession, LoginLimit           ✅
  models.py              imports every model (Alembic, tests)           ✅
  migrate.py             run migrations, SQLite backup first            ✅
  migrations/            Alembic: 0001 baseline, 0002 lifecycle         ✅
  audit.py               audit_logs + admin API                         ✅
  notifications.py       in-app notifications + API                     ✅
  automation/events.py   in-process domain events                       ✅
  hr_requests/
    workflow.py          categories, statuses, allowed transitions      ✅
    models.py            hr_requests, request_events                    ✅
    service.py           submit / transition / reply / assign + rules   ✅
    router.py            employee + HR endpoints                        ✅
  hr_services/, insurance/   per-service submission endpoints           ✅
  courses/               courses + activities                           ✅
  login/                 app factory, auth, pages, CLI                  ✅
  tests/                 pytest suite (isolated SQLite per test)        ✅
e2e/                     Playwright browser test                        ✅
frontend/                index.html, workspace.*, requests.js           ✅
```

## 3. Data model

```mermaid
erDiagram
  users ||--o{ login_sessions : has
  users ||--o{ hr_requests : submits
  users ||--o{ hr_requests : "assigned to (HR)"
  hr_requests ||--o{ request_events : timeline
  users ||--o{ request_events : actor
  users ||--o{ notifications : receives
  users ||--o{ audit_logs : actor
  users ||--o{ course_decisions : responds
  courses ||--o{ course_decisions : has
  activities ||--o{ activity_recipients : "limited to"
  users ||--o{ activity_recipients : ""

  hr_requests {
    int id PK
    string reference UK "SAL-2026-000123"
    int employee_id FK
    string category "salary|hr_letter|holiday|insurance|insurance_change"
    string status
    string priority "low|normal|high|urgent"
    int assigned_to_id FK
    string subject
    text message
    json details "service-specific fields"
    int created_at "UTC epoch"
    int updated_at
    int due_at "deadline, nullable"
    int completed_at
    string legacy_source "migrated rows only"
    int legacy_id
  }
  request_events {
    int id PK
    int request_id FK
    int actor_id FK
    string kind "created|status_changed|reply|note|assigned|unassigned|tracking_updated"
    string from_status
    string to_status
    text body
    bool internal "true = never shown to employees"
  }
```

Design choices:

* **One request table plus a timeline table** instead of separate
  `request_responses`, `request_status_history`, `request_assignments` and
  notes tables. Every entry is a timeline event; `internal` separates private
  HR notes from employee-visible messages. Simpler queries, one place to
  enforce visibility.
* **Service-specific fields in `details` (JSON)**, validated by each service's
  Pydantic schema before saving. Adding a new HR service needs no migration.
* **Legacy tables kept read-only.** Migration 0002 copies their rows into
  `hr_requests` with `legacy_source/legacy_id` (unique) so nothing is lost
  and the origin of every migrated row is traceable.
* **Timestamps are UTC epoch integers** (the convention already used by the
  existing tables). Day boundaries for filters and "has this course ended"
  are computed in `BUSINESS_TIMEZONE` (Africa/Cairo).

## 4. Request lifecycle

Inquiry workflow (salary):

```mermaid
stateDiagram-v2
  [*] --> pending: employee submits
  pending --> under_review: HR starts review
  pending --> responded: HR answers directly (message required)
  under_review --> responded: HR answers (message required)
  responded --> under_review: HR reopens
  responded --> resolved: HR closes
  pending --> cancelled: employee cancels
  resolved --> [*]
  cancelled --> [*]
```

Approval workflow (HR letter, holiday, insurance, insurance change):

```mermaid
stateDiagram-v2
  [*] --> pending: employee submits
  pending --> under_review: HR starts review
  under_review --> approved: HR approves
  under_review --> rejected: HR rejects (reason required)
  approved --> completed: HR completes (letter issued, change applied)
  pending --> cancelled: employee cancels
  rejected --> [*]
  completed --> [*]
  cancelled --> [*]
```

Rules enforced in `service.py` (and covered by tests):

* Only transitions listed in `workflow.FLOWS` are accepted (409 otherwise).
* Only the owning employee may cancel, and only while `pending`.
* `responded` and `rejected` require a message to the employee.
* Concurrent edits: the status update is conditional on the status that was
  read; a stale update returns 409 "updated by someone else".
* Every change writes a timeline event and an audit entry and raises a domain
  event in the same transaction.
* Overdue = has `due_at`, still `pending`/`under_review`, and `due_at` passed.
* Holidays may not overlap the same employee's pending/approved holidays.
* **No automatic approvals.** Every decision is made by an authenticated HR user.

🟡 Manager approval (two-step holiday approval) is not modelled until Q-B2 is
answered; it would add an `awaiting_manager` status to the approval flow.

## 5. API contract (new and changed endpoints)

All JSON. Writes require the session cookie **and** `X-CSRF-Token`.

| Method | Path | Who | Purpose |
|---|---|---|---|
| POST | `/api/v1/hr/services/salary/messages` | employee | submit (unchanged URL); now returns `reference`, `status`, `track_url` |
| POST | `/api/v1/hr/services/hr-letter/requests` | employee | 〃 |
| POST | `/api/v1/hr/services/holidays/requests` | employee | 〃; 409 on overlapping dates |
| POST | `/api/v1/hr/services/insurance/requests` | employee | 〃; `employee_code` now optional |
| POST | `/api/v1/hr/services/insurance/changes` | employee | 〃; **now requires** `{"message": "..."}` |
| GET | `/api/v1/requests` | employee | own requests; `category,status(open),submitted_from,submitted_to,page,page_size` |
| GET | `/api/v1/requests/summary` | employee | totals for the dashboard |
| GET | `/api/v1/requests/{id}` | employee | detail + employee-visible timeline (404 if not owner) |
| POST | `/api/v1/requests/{id}/cancel` | employee | cancel a pending request |
| GET | `/api/v1/admin/requests` | HR | inbox; `q,category,status,priority,assigned(me/unassigned/id),overdue,submitted_from/to,sort,page` |
| GET | `/api/v1/admin/requests/{id}` | HR | detail incl. internal notes and `allowed_transitions` |
| POST | `/api/v1/admin/requests/{id}/transition` | HR | `{to_status, message?}` |
| POST | `/api/v1/admin/requests/{id}/messages` | HR | `{body, internal}` reply or private note |
| POST | `/api/v1/admin/requests/{id}/assign` | HR | `{assignee_id or null}` (active HR staff only) |
| PATCH | `/api/v1/admin/requests/{id}` | HR | `{priority?, due_at?, clear_due?}` |
| GET | `/api/v1/admin/requests/stats` | HR | real counts, overdue, average processing time, workload, 30-day trend |
| GET | `/api/v1/admin/requests/meta`, `/api/v1/admin/staff` | HR | lookup data |
| GET | `/api/v1/notifications`, `/unread-count` | any | own notifications |
| POST | `/api/v1/notifications/{id}/read`, `/read-all` | any | mark read |
| GET | `/api/v1/admin/audit-logs` | HR | paginated audit log |
| GET | `/api/v1/auth/csrf` | any | **no longer rotates**; returns the session's token |
| GET | `/ready` | public | database readiness |

Removed (superseded by `/api/v1/admin/requests`): `GET /api/v1/admin/hr/messages`,
`/holiday-requests`, `/insurance-requests`, `/insurance-changes`. The old HR
pages `/admin/hr-inbox`, `/admin/holiday-requests`, `/admin/insurance-requests`
redirect to the filtered inbox.

## 6. Automation architecture

### Decision: database-backed job queue + one worker process (🟡 next step)

| Option | Verdict |
|---|---|
| APScheduler in the web process | ✗ Jobs run once *per worker process* (duplicates with `--workers 4`), are lost on restart unless a job store is added, and die with web deploys. |
| Celery + Redis | ✗ for now. Reliable but adds two services to operate (Redis, Celery beat) for an internal tool of this size. Worth revisiting above ~10k employees or if heavy jobs (bulk PDF) appear. |
| **Jobs table in the existing database + a small worker** | ✓ Persistent, survives restarts, transactional with the data it acts on, no new infrastructure, works on SQLite (dev) and PostgreSQL (prod). |

Already in place (✅):

* `automation/events.py` — `emit(db, "request.created", ...)` inside the same
  transaction as the change. Current events: `request.created`,
  `request.status_changed`, `request.replied`, `request.assigned`.
* Notification rules in `hr_requests/service.py` (acknowledgment to the
  employee, alert to HR staff, assignment alert, decision/reply alert).
* `notifications.dedupe_key` (unique) — the same reminder can never be
  delivered twice, which makes job retries safe (idempotency).
* `due_at` per request, configurable default deadlines per category via
  `REQUEST_SLA_HOURS` (empty until the policy is confirmed).

Planned (🟡):

```mermaid
sequenceDiagram
  participant API as Web app
  participant DB as Database
  participant W as Worker (1 process)
  API->>DB: change + domain event + notifications (one transaction)
  loop every 60 s
    W->>DB: schedule due jobs (overdue scan, course reminders)
    W->>DB: claim job (UPDATE ... WHERE status='queued' / SKIP LOCKED on PostgreSQL)
    W->>DB: run handler, write notifications with dedupe_key
    alt success
      W->>DB: status=done, log execution
    else failure
      W->>DB: attempts+1, next_run_at = now + backoff, log error
    end
  end
```

Tables: `automation_rules` (event/schedule, conditions, template, enabled —
editable by HR), `automation_jobs` (kind, payload, run_at, status, attempts,
last_error, locked_until, idempotency_key unique), `automation_runs`
(history). Scheduling is evaluated in Africa/Cairo; stored times are UTC.
Restart behaviour: jobs are rows, so nothing is lost; a job whose worker died
is retried after `locked_until`. Multi-instance: claims use row locking, so
running two workers is safe.

First jobs: `request.overdue` reminder to the assignee (or all HR if
unassigned), daily HR digest, `course.deadline_approaching` reminder to
non-responders, activity start reminder. Channels: in-app now; email /
Teams / SMS as pluggable senders once Q-E1 is answered.

## 7. Frontend proposal

### Current state (✅ this change)

Kept vanilla HTML/CSS/JS (no build step) and added: role-based top
navigation, notification bell with unread badge, employee dashboard figures,
My Requests (filters, paging, detail, timeline, cancel), HR Request
Management (search, filters, paging, assignment, priority, deadline,
decisions, replies, internal notes, timeline), HR overview with live
statistics, notifications page and audit log page. All text is inserted with
`textContent` (XSS-safe) and the CSP forbids inline scripts.

### Recommendation for the full redesign (🟡 needs your approval)

**Migrate to React + TypeScript + Vite + Tailwind**, served as static files by
the same FastAPI app (no separate server; same cookie + CSRF model).

| | Stay vanilla | React + TS + Vite |
|---|---|---|
| Effort now | none | ~1–2 weeks to port existing screens |
| Reusable components (tables, dialogs, forms) | hand-rolled, copy-paste | natural |
| Type safety against the API | none | generated types from OpenAPI |
| Hiring / handover | any web dev | very common skill set |
| Build tooling | none | Node needed at build time only |

The platform is heading to ~20 screens with shared tables, filters, dialogs
and forms; at that size the vanilla approach becomes the main source of bugs.
I recommend migrating **after** the remaining backend modules' APIs settle
(account management, documents), screen by screen, keeping URLs unchanged.

Design direction: white/neutral surfaces, the existing navy `#0a2559` as
primary and amber `#f5a623` only as an accent (both already used in the
project — to be replaced by official brand values if provided), Inter or a
self-hosted system font, 8-px spacing scale, status colours paired with text
labels (never colour alone), WCAG AA contrast, a left sidebar on desktop
collapsing to a menu on mobile.

### Sitemaps

Employee: Dashboard · HR Services (Salary, HR Letters, Holidays, Insurance) ·
My Requests ✅ · Courses · Activities & Programs · Notifications ✅ ·
My Profile 🟡 · Settings/Password 🟡 · Logout

HR administrator: Overview ✅ · Request Management ✅ (filter by service) ·
Employee Management 🟡 · Courses · Activities & Programs · Investigations 🟡 ·
Documents 🟡 · Notifications ✅ · Workflow Automation 🟡 · Reports &
Analytics 🟡 · Audit Log ✅ · Settings 🟡 · Logout

## 8. Roadmap

| # | Item | Status | Blocked by |
|---|---|---|---|
| 1 | Fix confirmed bugs | ✅ | — |
| 2 | Request lifecycle | ✅ | Q-B (approvers), Q-D (deadlines) refine it |
| 3 | Employee request tracking | ✅ | — |
| 4 | HR request management | ✅ | Q-B1 (HR roles) for per-role permissions |
| 5 | Automation worker, reminders, overdue alerts | 🟡 next | Q-D deadlines, Q-E channels |
| 6 | Frontend redesign | 🟡 | your approval of §7 |
| 7 | Account management, password reset, profiles | 🟡 | Q-A |
| 8 | Courses (edit, deadlines, assignment, attendance) & activities (edit, search, paging) | 🟡 | Q-C |
| 9 | Document issuance (PDF) | 🟡 | Q-F (templates, signatures) |
| 10 | Investigations | 🟡 | Q-H (procedure, permissions) |
| 11 | Reports & analytics | 🟡 | — |
| 12 | Production hardening (Docker, Postgres, backups, logging) | 🟡 | Q-G (hosting) |
