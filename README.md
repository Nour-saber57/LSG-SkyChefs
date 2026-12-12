# LSG Sky Chefs — HR Services Platform

Internal Arabic (right-to-left) portal connecting employees with HR: salary
inquiries, HR letters, holiday and insurance requests with full tracking and
document attachments, courses and activities for selected employees or
departments, automated reminders, and an HR monitoring workspace with employee
management, reports and an audit log.

* Employees sign in with their employee ID or work email; the server decides
  whether they land in the employee portal or the HR workspace.
* Every request gets a reference (e.g. `HOL-2026-000042`), a status, a
  timeline and HR replies; private HR notes are never shown to employees.

Documentation: [business context](docs/BUSINESS_CONTEXT.md) ·
[requirements & decisions](docs/REQUIREMENTS.md) · [open questions](docs/OPEN_QUESTIONS.md) ·
[architecture](docs/SYSTEM_ARCHITECTURE.md) · [database schema](docs/DATABASE_SCHEMA.md) ·
[security](docs/SECURITY_REQUIREMENTS.md) · [roadmap](docs/PRODUCT_ROADMAP.md) ·
[latest audit](docs/AUDIT_2026-12.md) · [test report](docs/TEST_REPORT.md) · [UX](docs/UX.md) ·
[changelog](CHANGELOG.md). Engineering rules for contributors and AI assistants: [CLAUDE.md](CLAUDE.md).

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

After the first HR account exists, HR creates employee accounts on the
**إدارة الموظفين** (Employee Management) page. Each new account gets a one-time
password and must choose its own password at first sign-in.

### Automation worker

In development the API runs reminders and scheduled jobs itself. In
production run a separate process and set `RUN_AUTOMATION_IN_PROCESS=false`:

```bash
python -m backend.automation.worker
```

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

The same suite runs against PostgreSQL when `TEST_POSTGRES_URL` points to a
server where the user may create databases (each test gets its own database).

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
* Keep `COURSE_IMAGES_DIR` and `DOCUMENTS_DIR` on a persistent, backed-up volume.
* Run one automation worker (`python -m backend.automation.worker`); more are safe.
* Email/SMS stay off until a provider is configured (`EMAIL_DELIVERY=smtp` + `SMTP_*`).
* Health checks: `/health` (process) and `/ready` (database).
* Vercel (demo/staging): see [docs/DEPLOYMENT_VERCEL.md](docs/DEPLOYMENT_VERCEL.md).
* Never commit `.env`, databases or uploaded files (see `.gitignore`).
