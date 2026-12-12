# Requirements and decisions

Status key: **Confirmed** = stated by the client · **Provisional** = development
assumption, configurable, awaiting official company input · **Open** = not
decided; nothing is built on it.

Last updated: 2026-12-02 (Phase 3 brief added as section I).

## A. Accounts and identity

| # | Requirement | Status | Where it lives |
|---|---|---|---|
| A1 | ~1,000 employees and ~100 HR administrators (registered users, not concurrent) | Confirmed | Sizing: one app server + PostgreSQL + one worker is sufficient |
| A2 | Unique employee ID; official format unknown | Confirmed / format Open | `security.normalize_employee_number` accepts letters, digits, `.`, `_`, `-` (≤50). Synthetic IDs E1001… in development |
| A3 | Employees have email; primary login is the employee ID | Confirmed | Login by employee ID, or by HR-validated email |
| A4 | Company intends the national ID as the initial password | **Not implemented as such** | See *Initial credentials* below |
| A5 | No self-service password recovery; HR-managed recovery | Confirmed | HR "Reset password" issues a one-time password |
| A6 | HR creates accounts; bulk import useful but optional | Confirmed / import not built | Employee Management page |
| A7 | Department list not yet available | Provisional | 8 placeholder departments created by migration 0003; HR can rename/deactivate |
| A8 | Password expiry / MFA not specified | Provisional | Min. length 10 (configurable), letters + digits, not digits-only, not equal to the employee ID/email. No expiry, no MFA yet |

### Initial credentials (recommendation awaiting your decision)

Using the national ID as the initial password is unsafe: it is printed on
identity cards and known to many people, cannot be changed, and turns the
login into a guessable secret. The platform therefore implements:

1. HR creates the account and the system generates a **random one-time
   password** (e.g. `Kp7x-R4mQ-z9aT`) shown once to HR.
2. The employee **must choose a new password at first sign-in**; nothing else
   is reachable until they do.
3. Purely numeric passwords (which includes national IDs) are refused as the
   employee's own password.

HR can still type an initial password manually (for example, to follow the
national-ID policy if the company insists). It is hashed with Argon2, never
stored in plain text, and is single-use because of the forced change. The
national ID itself is **never stored** by the platform.

## B. Roles and approvals

| # | Requirement | Status |
|---|---|---|
| B1 | Two roles: Employee (موظف) and HR Administrator (مسؤول الموارد البشرية) | Confirmed |
| B2 | HR reviews and processes all requests; HR approves/rejects holidays; no line-manager step | Confirmed |
| B3 | Second approvals | Open — not built. The workflow table (`hr_requests/workflow.py`) can gain an extra status per category |
| B4 | Record who decided | Confirmed — `decided_by_id`/`decided_at` on each request, plus timeline and audit log |

## C. Courses and activities

| # | Requirement | Status |
|---|---|---|
| C1 | Create, edit, archive, remove courses; title, description, start (required), end (optional), location, image, documents | Confirmed — implemented |
| C2 | Assign to all / selected employees / selected departments | Confirmed — implemented |
| C3 | Employees accept or decline; reason required to decline | Confirmed — implemented |
| C4 | HR sees assigned / accepted / declined / no response and reasons | Confirmed — implemented |
| C5 | Reminders on publish, before start, to non-responders | Confirmed — on publish immediately; 3 and 1 days before (Provisional, configurable) |
| C6 | Separate enrolment deadline | Optional — an optional "response deadline" field exists; without it responses close when the course ends |
| C7 | Attendance and completion | Open — not built |
| C8 | Removal | Soft delete (hidden from everyone, responses kept). **Permanent deletion: awaiting your decision** |
| C9 | Activities: create, edit, archive, audiences incl. departments, reminders; employees read-only | Confirmed — implemented (reminder 1 day before, Provisional) |

## D. Deadlines and working days

| # | Rule | Status | Default |
|---|---|---|---|
| D1 | Processing targets per service (working days) | Provisional | Salary 3 · HR letter 3 · Holiday 2 · Insurance 5 · Insurance change 5 |
| D2 | Working week Sunday–Thursday | Provisional | Settings → working days |
| D3 | No ordinary HR requests on Friday/Saturday; explain that submissions resume on the next working day; enforced in backend | Confirmed (configurable) | Signing in, tracking requests, notifications, courses and activities remain available |
| D4 | Timezone Africa/Cairo for business rules; UTC storage | Confirmed |  |
| D5 | Past holiday dates, minimum notice, public holidays, emergency exceptions | Open | Not enforced. Public holidays can be entered in Settings (list empty) |

## E. Notifications and automation

| # | Requirement | Status |
|---|---|---|
| E1 | In-app notifications | Confirmed — implemented |
| E2 | Email and SMS later; employees provide email/phone subject to HR validation | Confirmed — adapters exist; employee proposes, HR approves |
| E3 | No provider yet | Email: `off` / `log` (development simulation, recorded as "simulated", never reported as delivered) / `smtp`. SMS: `off` / `log` |
| E4 | Immediate notifications by default | Confirmed |
| E5 | Request workflow steps 1–12 (validation, working-day check, reference, acknowledgment, HR alert, deadline tracking, overdue detection, reminders, employee updates, history, audit) | Implemented |
| E6 | Course/activity workflow (audience, publish, notify, reminders, response tracking, non-responder reminders, statistics) | Implemented |
| E7 | Persistent jobs, retries, duplicate prevention, configurable reminders, execution logs | Implemented (database job queue + worker) |
| E8 | No automated approval/rejection | Enforced — automation only reminds |

## F. Documents

| # | Requirement | Status |
|---|---|---|
| F1 | Attachments on requests by employees and HR | Implemented |
| F2 | PDF, Word, images; configurable types and size; descriptions; history; authorised download; association with requests | Implemented. Only verifiable types can be enabled (no executables) |
| F3 | HR attaches completed documents when responding | Implemented (optionally HR-internal) |
| F4 | Templates, PDF generation, signatures, verification | Open — awaiting official templates; not invented |

## G. Hosting, language, branding, retention

| # | Requirement | Status |
|---|---|---|
| G1 | Cloud hosting, provider not chosen | Confirmed — see deployment notes in README |
| G2 | No payroll, payment or external HR integration | Confirmed — salary service is communication only |
| G3 | Arabic primary language, full RTL; English later | Implemented (Arabic UI and backend messages; translation catalogs `frontend/js/i18n.js`, `backend/i18n.py`) |
| G4 | Provisional branding, not represented as official | The design reuses the project's existing navy/amber; flagged in code comments and here |
| G5 | 30-day active view; older requests in history; nothing auto-deleted | Provisional 30 days, configurable. No automatic deletion anywhere |
| G6 | React/TypeScript migration | Not approved — recommendation in SYSTEM_ARCHITECTURE.md §7 |

## H. Investigations

Open. Nothing is built. No investigation data model, page or API exists, so
nothing can be exposed. A proposed design is in SYSTEM_ARCHITECTURE.md §9 for
discussion once the procedure is known.

## I. Phase 3 business requirements (brief received 2026-12-02)

Confirmed items are what the brief states. Values the brief does not fix are **Provisional** and listed
in docs/OPEN_QUESTIONS.md (P3-xx). Implementation: docs/PHASE3_IMPLEMENTATION_REPORT.md.

| ID | Requirement | Status |
|---|---|---|
| I1 | Salary certificate: 48 h target; acknowledgement «تم استلام طلب مفردات المرتب بنجاح، وسيتم التعامل مع الطلب خلال 48 ساعة وفقًا لسياسة العمل المعتمدة.»; HR attaches, marks ready (never automatic), notifies «تم تجهيز مفردات المرتب الخاصة بك، يرجى التوجه إلى قسم الموارد البشرية للاستلام.», records collection | Confirmed · implemented. Hour unit provisional (P3-01) |
| I2 | Embassy letter: appointment date and time, attachments, 48 h, clarification, approve/reject, ready, collection | Confirmed · implemented |
| I3 | Holiday request: verify only; no balances invented | Confirmed · verified unchanged |
| I4 | Insurance letter: employee number from the account, 48 h, ready, collection | Confirmed · implemented |
| I5 | Job title letter: one button, no text, no duplicates, 48 h; the real job title is never changed | Confirmed · implemented |
| I6 | Activities: notify on edit and cancellation | Confirmed · implemented (material fields: title, dates, place) |
| I7 | Medical certificate: attachment required, 24 h, acknowledgement «تم استلام الشهادة المرضية بنجاح، وسيتم مراجعتها خلال 24 ساعة وفقًا لسياسة العمل المعتمدة.», restricted, audited, no medical details in notifications, no automatic approval or payroll effect | Confirmed · implemented. Weekend submission provisional (P3-02) |
| I8 | Contract renewal: select employees, notice, status; acknowledgement ≠ signature; no automatic renewal or termination | Confirmed · implemented. Outcome visibility provisional (P3-05) |
| I9 | Course evaluations: HR configuration, open/close dates, publish, statistics, export, five-point scale, no duplicates, acceptance ≠ attendance, no false anonymity promise | Confirmed · implemented. Defaults provisional (P3-04) |
| I10 | Disciplinary notice: fixed private text «يرجى التوجه إلى قسم الموارد البشرية لاستلام المستند الخاص بك.», collection recorded, optional acknowledgement, dedicated permission, no automatic penalties | Confirmed · implemented |
| I11 | Complaints: submitted → under review → awaiting clarification → under investigation → resolved → closed; the person concerned cannot handle it; no anonymity promise | Confirmed · implemented. Procedure provisional (P3-08, Q-07) |
| I12 | Overdue handling, configurable deadline units, idempotent automation, Africa/Cairo time; email/SMS not claimed | Confirmed · implemented. Employee overdue notice off (P3-11) |
| I13 | Granular HR permissions; restrictive defaults for sensitive data | Confirmed · implemented (docs/SECURITY_PERMISSIONS.md) |
| I14 | Reports with within-target %; CSV injection protection | Confirmed · implemented. Within-target is measured at HR's decision, not the employee's collection |
| I15 | Synthetic test data only; no real medical, national ID, salary or disciplinary data in fixtures | Confirmed · followed (all fixtures synthetic) |
