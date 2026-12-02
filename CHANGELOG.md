# Changelog

All notable changes. Dates are merge dates to `main`. Database migrations are listed explicitly.

## Unreleased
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
