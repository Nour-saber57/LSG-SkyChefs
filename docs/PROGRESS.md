# Progress tracker

Last updated: 2026-11-28

## Phase 2 (this iteration) — implemented and tested

| Item | Tests |
|---|---|
| Configurable policies stored in the database + HR Settings page | `test_policies.py` |
| Working-day calendar, Sunday–Thursday week, weekend submission block with Arabic explanation, public holidays | `test_policies.py`, E2E |
| Deadlines in working days per service (provisional 3/3/2/5/5) | `test_deadline_uses_working_days`, `test_public_holidays_and_deadlines` |
| Arabic backend messages and validation errors | `test_validation_messages_are_arabic` |
| Departments (provisional list) and Employee Management | `test_accounts.py`, E2E |
| One-time passwords, forced change at first sign-in, password rules (no digits-only/national-ID style) | `test_first_sign_in_forces_password_change`, E2E |
| Deactivation, reset, session revocation, contact changes validated by HR | `test_accounts.py` |
| Secure document attachments (requests and courses) | `test_documents.py`, E2E |
| Courses: audiences, edit, optional end date, response deadline, soft remove, statistics, decline reasons, documents | `test_courses.py`, E2E |
| Activities: departments, edit, search, upcoming/past, paging, restore | `test_activities.py` |
| Automation: job queue, worker, retries, duplicate prevention, overdue/course/activity reminders, email/SMS adapters (simulated) | `test_automation.py` |
| HR and employee dashboards, reports, CSV export | `test_reports.py`, E2E |
| Arabic RTL frontend for every page in both navigation lists | E2E (13 checks incl. mobile) |
| Migration 0003 (additive, in place) | upgrade/downgrade verified; legacy upgrade test |

Results at the time of writing: **94 passed** (`python -m pytest backend/tests`),
**13/13 end-to-end checks passed** (`node e2e/request_flow.e2e.js`).

## Phase 1 — done earlier
Request lifecycle, My Requests, Request Management, notifications, audit
log, Alembic, security fixes (see PHASE1_REPORT.md).

## Waiting on company input
See QUESTIONS.md. Nothing in this list is hard-coded.

## Known limitations
* Tested on SQLite; PostgreSQL is supported by the code and migrations but has not been run against a real server.
* Email delivery via SMTP is implemented but untested against a real mail server (no provider yet).
* Bulk employee import (CSV/Excel) not built (optional).
* Course attendance/completion, document templates, investigations: not built (requirements open).
* The development frontend loads the Arabic font from Google Fonts; self-host it if external requests are not allowed.
