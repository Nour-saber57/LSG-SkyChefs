# Phase 3 — Gap analysis

Prepared 2026-12-02 from the working tree at commit `0feeddc` (branch `claude/confident-turing-fdeaog`,
clean working tree, no uncommitted user work). Baseline: **102 backend tests passed** on SQLite,
**13/13** browser checks (see `docs/TEST_REPORT.md`).

Note on document names: the brief refers to `docs/ARCHITECTURE.md`, `docs/PROGRESS.md` and
`docs/QUESTIONS.md`. They were renamed in the December audit to `docs/SYSTEM_ARCHITECTURE.md`,
`docs/PRODUCT_ROADMAP.md` and `docs/OPEN_QUESTIONS.md`; those are the files updated in this phase.

## 1. What exists (verified in code)

| Area | Verified implementation |
|---|---|
| Request lifecycle | `hr_requests/`: one `hr_requests` table, typed `details` JSON, `request_events` timeline (internal flag), references `PFX-YYYY-NNNNNN`, two workflows (`inquiry`, `approval`), conditional status updates, audit + notifications in one transaction |
| Services | salary inquiry, HR letter (free text), holiday (start/end/reason, calendar-day count, overlap check), insurance request (identity from session; typed employee code stored as "provided"), insurance change (free text) |
| Deadlines | `due_at` from `request_sla_working_days` (working days, provisional values 2–5); overdue = past `due_at` while `pending`/`under_review`; scan reminds HR daily |
| Documents | type + magic-byte checks, size policy, random names, attachment-only download, employee/HR-internal split, soft delete, download audited |
| Courses | create/edit/archive/restore, image, schedule, location, audience (all / employees / departments), accept / decline with mandatory reason, HR response lists, reminders to accepted and silent employees |
| Activities | create/edit/archive(=cancel)/restore, audience targeting, publish notification, reminders; employee view read-only |
| Automation | persistent `automation_jobs` with idempotency key, claim lock, retries + backoff, `automation_runs` log, periodic scans, email/SMS copies (off / log=simulated / SMTP), protected cron endpoint for serverless |
| Roles | two roles only: `user`, `admin`. Every admin can do everything, including settings |
| Reports | request report by category/status, average time, late counts, decisions per HR user, CSV with formula-injection guard |

## 2. Requirement-by-requirement status before Phase 3

| Requirement | Status | Evidence / gap |
|---|---|---|
| 5.1 Salary certificate (مفردات المرتب) | **Missing** | Only `salary` *inquiry* exists. No ready-for-collection / collected states |
| 5.2 Embassy letter | **Missing** | Generic `hr_letter` has no appointment fields |
| 5.3 Holiday request | **Complete** | Identity, dates, reason, day count, approve/reject with mandatory reason, notifications, history. No bug found; no balances (correctly — not confirmed policy) |
| 5.4 Insurance letter | **Partial** | `insurance` request exists; no collection workflow, no 48 h target |
| 5.5 Job title change letter | **Missing** | `insurance_change` is a different (free-text) request; no duplicate guard |
| 5.6 Recreational events | **Mostly complete** | Targeting, edit, archive, publish notification exist. Gap: employees are not told when an event is cancelled or rescheduled |
| 5.7 Courses | **Complete** for listed items | Survey/evaluation missing (6.3) |
| 6.1 Medical certificate | **Missing** | Also needs restricted access, which the role model cannot express |
| 6.2 Contract renewal | **Missing** | No contract data at all |
| 6.3 Course evaluation | **Missing** | No survey tables |
| 6.4 Disciplinary notices | **Missing** | Needs a permission boundary |
| 6.5 Complaints | **Missing** | Needs a permission boundary and conflict-of-interest exclusion |
| 7 Clarification requests | **Missing** | No "awaiting clarification" state; employees cannot answer HR |
| 7 Hour-based targets (24/48 h) | **Missing** | Only whole working days; no unit choice |
| 7 Configurable message templates | **Missing** | Confirmations are fixed catalog strings |
| 7 Overdue event recorded in history | **Missing** | Scan only notifies HR |
| 11 Granular permissions | **Missing** | Every admin sees every request, document, audit entry and setting |
| 13 Within-target %, clarification count, survey metrics | **Missing** | |

## 3. Security implications found

1. **No permission boundary inside HR.** `require_admin` grants everything. Medical certificates,
   complaints and disciplinary records cannot be added safely until this exists.
2. **Document download:** any admin may download any document (`documents.can_download`). Must follow
   the permission of the record the document belongs to.
3. **Notification bodies** carry HR message text and are copied to email/SMS by the delivery job
   (audit F-07). Sensitive modules must use generic text everywhere outside the portal.
4. **Audit log** lists every action to every admin; entries of confidential modules must be hidden
   from admins without the matching permission, and must never contain content.
5. **Reports and dashboard counts** span all categories; they must be limited to what the viewer may see.

## 4. Design decisions (chosen to reuse what exists)

| Topic | Decision | Why |
|---|---|---|
| New letter / certificate services | New **categories** in `hr_requests/workflow.py` (`salary_certificate`, `embassy_letter`, `insurance_letter`, `job_title_letter`, `medical_certificate`) with two new flows | Follows the CLAUDE.md rule "new HR service = a category + a submission endpoint"; inbox, timeline, documents, reports and automation work unchanged |
| Collection | New statuses `ready_for_collection`, `collected`; `awaiting_clarification`; `accepted` (medical review outcome) | Existing records keep their statuses; old flows unchanged |
| Deadlines | New policy `request_targets` per category: amount + unit (`elapsed_hours`, `working_hours`, `working_days`); old categories keep `request_sla_working_days` | Unit not confirmed by HR → configurable; stored `due_at` of historical requests untouched |
| Templates | New policy `message_templates` (confirmation and ready texts), validated placeholders | HR can change wording without a release |
| Permissions | Nullable JSON column `users.permissions`: `NULL` = the standard set (today's behaviour for every existing admin); sensitive permissions (`medical`, `complaints`, `disciplinary`, `access_admin`) only by explicit grant. Grants through the UI need `access_admin` and never to oneself; the first grant uses a server-side CLI | Backward compatible, no data rewrite, restrictive default for sensitive data |
| Contracts, disciplinary, complaints | Own tables + one shared `case_events` timeline table | They are not employee-initiated HR requests (contracts, disciplinary) or need stricter rules than the shared inbox (complaints) |
| Documents for new modules | Additive `documents.owner_type` / `owner_id` | Reuses validation, storage and download path |
| Surveys | `course_surveys` (questions JSON, open/close, results visibility) + `survey_responses` (unique per employee) | Eligibility = accepted the course and the course has started. Not anonymous (stated to the employee) |
| Automation | New scans registered in the existing job runner: survey reminders, contract expiry reminders (off by default), overdue events | One automation engine |

## 5. Database changes required

Migration `0005_phase3` (additive only): `users.permissions`; `documents.owner_type`, `documents.owner_id`;
tables `course_surveys`, `survey_responses`, `contract_renewals`, `disciplinary_notices`, `complaints`,
`case_events`. No existing column changes; downgrade drops only what it added.

## 6. API, frontend and regression risks

* API: 5 new submission endpoints, employee clarification reply, permissions endpoints, surveys,
  contracts, notices and complaints endpoints (listed in `docs/PHASE3_IMPLEMENTATION_REPORT.md`).
* Frontend: new service forms, employee pages for contracts / complaints / notices, survey form in
  Courses, HR pages for contracts / complaints / notices, permissions in the employee panel,
  permission-aware navigation.
* Regression risks: admin request list/detail filtering by permission (existing admins must still see
  everything they see today); status sets used by the overdue scan and statistics; navigation tests in
  the browser test. Mitigation: `NULL` permissions = today's access; all existing tests must keep passing.
