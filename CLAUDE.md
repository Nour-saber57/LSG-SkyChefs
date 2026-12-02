# CLAUDE.md — LSG Sky Chefs Employee Services Platform

A commercial Employee Services and Workforce Management platform for **LSG Sky Chefs Egypt**
(airline catering: food production, food safety, airport logistics, shift-based frontline staff).
Not a prototype. Read `docs/BUSINESS_CONTEXT.md` before any feature work.

## Documents (keep in sync with the code)

| File | Purpose |
|---|---|
| `docs/BUSINESS_CONTEXT.md` | Company, industry, product vision, priorities, KPIs |
| `docs/REQUIREMENTS.md` | Confirmed client decisions and provisional assumptions |
| `docs/OPEN_QUESTIONS.md` | Unconfirmed requirements — never treat them as fact |
| `docs/SYSTEM_ARCHITECTURE.md` | Actual architecture |
| `docs/DATABASE_SCHEMA.md` | Generated: `python -m backend.schema_report --write` |
| `docs/SECURITY_REQUIREMENTS.md` | Security/privacy controls and gaps |
| `docs/PRODUCT_ROADMAP.md` | Prioritised backlog and readiness checklist |
| `docs/AUDIT_2026-12.md` | Latest audit findings (F-xx IDs) |
| `docs/TEST_REPORT.md` | Actual test results — update after running tests |
| `docs/UX.md` | Interface principles |
| `CHANGELOG.md` | What changed, per release |

## Commands

```bash
python -m venv .venv && . .venv/bin/activate && pip install -r backend/requirements-dev.txt
uvicorn backend.login.main:app --reload          # http://localhost:8000 (migrates on start)
python -m pytest backend/tests -q                # SQLite
TEST_POSTGRES_URL=postgresql://user:pass@127.0.0.1/postgres python -m pytest backend/tests -q
node e2e/request_flow.e2e.js                     # Playwright browser test (needs `playwright`)
python -m backend.migrate [--status]             # apply migrations (SQLite copied to a backup first)
cd backend && alembic revision -m "..."          # new migration
python -m backend.automation.worker [--once]     # reminders / scheduled jobs
python -m backend.schema_report --write          # regenerate docs/DATABASE_SCHEMA.md
```

## Architecture rules

* Modular monolith: FastAPI + SQLAlchemy 2 + Alembic. SQLite for development, PostgreSQL for production.
* Per module: models · Pydantic schemas · business logic (service) · router. All state changes go
  through the service layer (see `backend/hr_requests/`): validation, timeline, audit, events and
  notifications in **one transaction**.
* New HR services = a category in `hr_requests/workflow.py` + a submission endpoint. Do not copy
  request logic per service.
* Business rules HR may change belong in `backend/policies.py` (database-backed, validated, audited),
  never hard-coded. Mark unconfirmed defaults as provisional.
* Dates/deadlines: use `backend/business_calendar.py` (Africa/Cairo, working days, freezable clock).
  Store UTC epoch seconds.
* User-facing text: Arabic catalogs `backend/i18n.py` and `frontend/js/i18n.js` (keys, English-ready).
  Internal code, API fields and docs stay English.
* Frontend: no build step, ES modules, `el()`/`textContent` only (no `innerHTML`), CSP `script-src 'self'`.
  Follow `docs/UX.md` (one primary task per screen, quick views, side panels, colour = meaning).
* Imports use `try: from ..x import y / except ImportError: from x import y` (legacy start mode).

## Database rules

* Every schema change = an Alembic migration that is additive where possible, preserves data, has a
  downgrade, and is tested (SQLite **and** PostgreSQL). Regenerate `docs/DATABASE_SCHEMA.md`.
* Never delete or recreate a database to fix an error. Never hard-delete employee records, requests,
  documents or audit logs: deactivate / archive / soft delete.

## Security rules (mandatory)

* Server-side authorization on every endpoint; object-level checks (others' objects → 404).
  Hiding a button is never security.
* CSRF dependency on every state-changing endpoint; Argon2 passwords; secrets only in environment
  variables; nothing confidential in logs, notification previews or external messages.
* Uploads: verified type + content, size limits, random names, attachment-only downloads.
* Every sensitive action is written to `audit_logs` without secrets or message bodies.

## Working method

1. Understand (read code, docs, tests). 2. Business analysis (problem, users, data owner, approvals,
failure cases, affected modules). 3. Plan (files, migrations, API, UI, security, tests).
4. Implement the whole vertical slice (DB → service → API → UI → tests). 5. Verify: run tests on
SQLite and PostgreSQL, the browser test, and look at screenshots. 6. Report: objective, changes,
files, DB/API changes, employee & HR experience, security, **actual** test results, limitations, next steps.

## Non-negotiables

Never: treat this as a prototype · silently remove features · delete employee data · fabricate data or
dashboard values · expose confidential information · bypass authentication · hard-code credentials ·
add unnecessary dependencies · duplicate business logic · claim a test passed without running it ·
make irreversible data/architecture changes without impact analysis · assume unconfirmed company
policy · let AI make employment decisions · silently expand scope.

Git: work on a feature branch; push there; merge to `main` only when the user asks.
