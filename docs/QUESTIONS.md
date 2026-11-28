# Open questions

Answers received on 2026-11-28 are recorded in REQUIREMENTS.md. These remain
open; each lists what depends on it. Nothing below is hard-coded.

## Decisions needed from you

1. **Initial passwords.** The platform issues random one-time passwords and forces a change at first sign-in, and it refuses purely numeric passwords (which includes national IDs). Is this acceptable instead of the national ID as the initial password? *Depends: onboarding instructions for HR; nothing to change in code if yes.*
2. **Permanent deletion of courses.** Removal is currently a soft delete (hidden from everyone, responses kept). Should HR ever be able to permanently delete a course, e.g. only when it has no responses? *Depends: an extra "delete permanently" action.*
3. **Frontend migration.** Approve or decline React + TypeScript (ARCHITECTURE.md §7).

## Company information still needed

| Topic | What we need | Affects |
|---|---|---|
| Employee IDs | Official format | Input validation (currently flexible) |
| Departments | Official list | Replace the 8 placeholders |
| Processing targets | Official working-day targets per service | Settings values (currently provisional) |
| Working week & public holidays | Confirmed week, holiday calendar | Settings |
| Holiday rules | Past dates allowed? Minimum notice? Emergency exceptions? | Holiday validation (currently none) |
| Second approvals | Which decisions, by whom | Workflow statuses and a new role |
| Email / SMS | Provider and credentials | Switch `EMAIL_DELIVERY`/`SMS_DELIVERY` from off |
| HR letters | Letter types, approved templates, signatures, verification | Document generation |
| Courses | Attendance/completion tracking needed? | Course module |
| Retention | Periods for requests, documents, audit logs | Archival jobs (no automatic deletion today) |
| Branding | Official logo, colours, fonts | `frontend/css/app.css` variables |
| Hosting | Cloud provider, managed PostgreSQL, backup policy | Deployment files |
| Investigations | Procedure, roles, access, evidence, retention, legal steps | Entire module (not built) |
