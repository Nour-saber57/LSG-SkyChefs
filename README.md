# LSG Sky Chefs — HR Services Platform

Internal portal connecting employees with HR: salary inquiries, HR letters,
holiday and insurance requests with full tracking, courses, activities and
programs, notifications and an HR monitoring workspace.

* Employees sign in with their employee ID or work email; the server decides
  whether they land in the employee portal or the HR workspace.
* Every request gets a reference (e.g. `HOL-2026-000042`), a status, a
  timeline and HR replies; private HR notes are never shown to employees.

Documentation: [inspection report](docs/PHASE1_REPORT.md) ·
[architecture & roadmap](docs/ARCHITECTURE.md) ·
[open questions](docs/QUESTIONS.md) · [progress](docs/PROGRESS.md)

## Requirements

Python 3.12+. Node.js 18+ only for the browser test.

## Run locally

```bash
python -m venv .venv
```

```bash
source .venv/bin/activate        # Windows: .venv\Scripts\activate
```

```bash
pip install -r backend/requirements-dev.txt
```

```bash
cp .env.example .env             # then set SECRET_KEY; COOKIE_SECURE=false for http://localhost
```

```bash
uvicorn backend.login.main:app --reload
```

Open http://localhost:8000. The database schema is created/upgraded
automatically at start-up (`AUTO_MIGRATE=true`); an existing SQLite file is
copied to `skychef.db.backup-<timestamp>` before any migration.
`cd backend && uvicorn login.main:app` still works as before.

### Create accounts

```bash
python -m backend.login.create_account --email hr.person@example.com --name "HR Person" --role admin
```

```bash
python -m backend.login.create_account --identity E1002 --name "Employee Name" --role employee
```

HR administrators can also create employee accounts through
`POST /api/v1/auth/register` (UI planned with Employee Management).

### Database migrations

```bash
python -m backend.migrate --status
```

```bash
python -m backend.migrate
```

To create a new migration after changing models: `cd backend && alembic revision -m "describe change"`.
Migrations never drop existing data; the original per-service request tables
are kept read-only after their rows were copied into `hr_requests`.

## Tests

```bash
python -m pytest backend/tests -q
```

```bash
npm install --no-save playwright && npx playwright install chromium
```

```bash
node e2e/request_flow.e2e.js
```

Tests use temporary databases and synthetic accounts only.

## Production notes

* `ENVIRONMENT=production` refuses to start without `SECRET_KEY` and with `COOKIE_SECURE=false`; API docs are disabled.
* Serve behind HTTPS. Set `FRONTEND_ORIGINS` and `ALLOWED_HOSTS` to the real
  host name. Behind a reverse proxy, run uvicorn with
  `--proxy-headers --forwarded-allow-ips=<proxy-ip>` so login rate limiting sees real client IPs.
* Use PostgreSQL (`DATABASE_URL=postgresql+psycopg://...`), run
  `python -m backend.migrate` during deployment and set `AUTO_MIGRATE=false`.
* Keep `COURSE_IMAGES_DIR` on a persistent, backed-up volume.
* Health checks: `/health` (process) and `/ready` (database).
* Never commit `.env`, databases or uploaded files (see `.gitignore`).
