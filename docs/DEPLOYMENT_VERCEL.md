# Deploying to Vercel (demo / staging)

Vercel runs the app as serverless functions: there is no persistent disk and
no always-running worker. The repository is prepared for that:

| Concern | How it is handled on Vercel |
|---|---|
| Database | PostgreSQL (Neon, from the Vercel Marketplace). SQLite is refused on Vercel. |
| Uploaded documents and course images | Stored in the database (`FILE_STORAGE=database`); uploads capped at 4 MB (`UPLOAD_CAP_MB=4`, Vercel's request limit is ~4.5 MB). |
| Reminders and overdue checks | Vercel Cron calls `/api/v1/internal/automation/tick` (see `vercel.json`). The free Hobby plan allows **one run per day** (07:00 Cairo); HR can also press "تشغيل الآن" on the Workflow Automation page. On the Pro plan change the schedule to e.g. `*/10 * * * *`. |
| Migrations | Applied automatically when an instance starts (a PostgreSQL lock prevents two instances migrating at once). |
| First HR account | Created on an empty database from `BOOTSTRAP_ADMIN_*`; it must change its password at first sign-in. |

Use synthetic data only on this deployment until production hosting, backups
and access policy are approved.

## Steps (about 10 minutes, all in the browser)

1. **Import the repository.** https://vercel.com/new → *Import Git Repository* →
   `Nour-saber57/LSG-SkyChefs` → Framework preset **Other** → leave build
   settings empty → **do not deploy yet**: open *Environment Variables* first
   (step 3), or deploy and redeploy after step 3.
2. **Add the database.** Project → *Storage* → *Create Database* → **Neon**
   (free plan) → connect it to this project for all environments. This adds
   `DATABASE_URL` automatically.
3. **Environment variables.** Project → *Settings* → *Environment Variables*,
   add for *Production* (and *Preview* if you use previews):

   | Name | Value |
   |---|---|
   | `ENVIRONMENT` | `production` |
   | `SECRET_KEY` | a long random value (e.g. from `openssl rand -base64 48`) |
   | `CRON_SECRET` | another long random value |
   | `ALLOWED_HOSTS` | `["*.vercel.app"]` (add your own domain if you attach one) |
   | `FILE_STORAGE` | `database` |
   | `UPLOAD_CAP_MB` | `4` |
   | `RUN_AUTOMATION_IN_PROCESS` | `false` |
   | `BOOTSTRAP_ADMIN_IDENTITY` | the first HR login, e.g. `hr.admin` |
   | `BOOTSTRAP_ADMIN_PASSWORD` | a temporary password (at least 8 characters) |

   Mark `SECRET_KEY`, `CRON_SECRET` and `BOOTSTRAP_ADMIN_PASSWORD` as
   *Sensitive*. Never put them in the repository.
4. **Deploy.** *Deployments* → *Redeploy* (or push to `main`). Open the URL,
   sign in with the bootstrap account, choose a new password, then create
   employees from **إدارة الموظفين**.
5. **Check.** `https://<your-app>.vercel.app/ready` should return
   `{"status":"ok","database":"ok"}`.

After the first sign-in you can delete `BOOTSTRAP_ADMIN_PASSWORD`; it is only
used while no HR account exists.

## Limits to keep in mind

* Reminders run once a day on Hobby (more often on Pro).
* Files up to 4 MB; they live in the database, so database size grows with uploads.
* Email/SMS stay off until a provider is configured (`EMAIL_DELIVERY=smtp`, `SMTP_*`).
* For the production system, a host with an always-on server, a worker and a
  persistent disk (or object storage) remains the recommended setup.
