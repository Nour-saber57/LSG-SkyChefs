# Changelog

All notable changes. Dates are merge dates to `main`. Database migrations are listed explicitly.

## Unreleased
* **Phase 3 — business requirements** (docs/PHASE3_IMPLEMENTATION_REPORT.md).
  * New services: salary certificate, embassy letter, insurance letter, job title letter and medical
    certificate.
  * Statuses awaiting clarification, ready for collection and collected; employees can reply to HR's
    questions.
  * Hour-based processing targets (unit per service); HR-editable message templates with the
    approved Arabic texts.
  * Course evaluations, contract renewals, disciplinary notices and complaints.
  * Notices to employees when an activity is changed or cancelled.
  * Granular HR permissions: sensitive ones by explicit grant only (docs/SECURITY_PERMISSIONS.md).
  * Private notifications for confidential records.
  * Permission-aware dashboard; within-target % on the dashboard, in reports and in the CSV (columns
    appended at the end).
  * **Migration 0005** (additive): `users.permissions`; `documents.owner_type` and
    `documents.owner_id`; tables `course_surveys`, `survey_responses`, `contract_renewals`,
    `disciplinary_notices`, `complaints` and `case_events`.
* Fixed:
  * saved public holidays and other pre-filled text boxes showed as empty, and saving Settings erased
    the holidays (pre-existing);
  * the Settings page scrolled sideways on phones.
* New browser test `e2e/phase3.e2e.js` with shared `e2e/harness.js`; screenshots now wait for
  animations to finish.
* Brand redesign of the signed-in interface in the logo colours (navy and gold); sign-in page unchanged.
  New HR dashboard that reads top to bottom (hero summary, attention tiles, request journey, deadline
  queue with late/due chips, open work per service, 30-day trend chart, course participation, workload)
  and a new employee home (hero with today's status, service tiles, step-by-step request tracker).
  Accessible SVG charts (`frontend/js/charts.js`) with tooltips and screen-reader tables; page, number,
  bar, panel and dialog transitions that respect reduced-motion; skeleton loading. No API or database
  change.
* Fixed F-17: requests aborted because the user left the page are no longer shown or logged as errors.
* Repository audit (`docs/AUDIT_2026-12.md`) and persistent project documentation: `CLAUDE.md`,
  `docs/BUSINESS_CONTEXT.md`, `docs/SECURITY_REQUIREMENTS.md`, `docs/TEST_REPORT.md`,
  generated `docs/DATABASE_SCHEMA.md` (`python -m backend.schema_report`). `ARCHITECTURE.md`,
  `QUESTIONS.md` and `PROGRESS.md` renamed to `SYSTEM_ARCHITECTURE.md`, `OPEN_QUESTIONS.md` and
  `PRODUCT_ROADMAP.md`. No behaviour change.

## 2026-11-29 — Vercel preparation (PR #3)
* PostgreSQL support (`postgres://` URLs, pooler-safe connections, migration lock); verified with the
  full test suite on PostgreSQL 16.
* Optional database storage for documents and course images; upload size cap.
* Protected cron endpoint for automation; first-HR-account bootstrap; same-origin check for preview URLs.
* Migration **0004**: `documents.content`, `courses.image_data`, `courses.image_type` (additive).

## 2026-11-28 — Interface simplification (PR #2)
* Grouped light sidebar, account menu, calm employee home and HR dashboard, quick views with counts,
  side panels for requests, employees and courses; `docs/UX.md`.

## 2026-11-28 — Phases 1–2 (PR #1)
* Phase 1: unified HR request lifecycle, My Requests, Request Management, in-app notifications, audit
  log, Alembic. Security fixes: missing Pillow dependency, CSRF token rotation, security headers,
  readiness check, signed-in redirect, course responses after end.
* Phase 2: configurable policies, working-day calendar and weekend rule, Arabic backend messages,
  employee and department management with one-time passwords, secure documents, course/activity
  audiences, automation queue and worker, dashboards and reports, Arabic RTL frontend.
* Migrations **0001** (idempotent baseline of the original schema), **0002** (request lifecycle,
  notifications, audit; legacy rows copied, originals kept), **0003** (departments, profiles,
  documents, audiences, settings, automation).

## Before 2026-11-28
* Original project: sign-in, salary/HR-letter/holiday/insurance forms, courses, activities
  (see `docs/PHASE1_REPORT.md`).
