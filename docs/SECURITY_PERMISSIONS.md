# HR permissions and confidential records

How access inside HR is controlled since Phase 3. Source of truth: `backend/permissions.py`.
Every rule below is enforced on the server; the menu only mirrors it.

## 1. Model

* Roles stay `user` (employee) and `admin` (HR staff).
* What an HR account may do is a set of **permissions** in `users.permissions` (JSON list).
* `NULL` means the **standard set**. This is every HR account that existed before Phase 3 and every new
  HR account, so nobody lost or gained access when the migration ran.
* **Sensitive permissions are never part of the standard set.** They must be granted explicitly.

| Permission | Sensitive | Gives access to |
|---|---|---|
| `requests` | no | General requests: salary inquiries, HR letters, salary certificates, embassy letters, holidays |
| `insurance` | no | Insurance requests, insurance changes, insurance letters, job title letters |
| `medical` | **yes** | Medical certificates and their files (health data) |
| `training` | no | Courses, course evaluations, evaluation results and exports |
| `activities` | no | Activities and recreational events |
| `contracts` | no | Contract renewal files |
| `complaints` | **yes** | Employee complaints |
| `disciplinary` | **yes** | Disciplinary notices |
| `employees` | no | Employee accounts and departments |
| `reports` | no | Request reports and exports |
| `system` | no | Settings and automation |
| `audit` | no | Audit log |
| `access_admin` | **yes** | Grant and revoke HR permissions |

`contracts` is in the standard set because contract renewal files carry no health or disciplinary
content. This is a provisional choice; see `docs/OPEN_QUESTIONS.md` P3-09.

## 2. Where it is enforced

| Layer | Mechanism |
|---|---|
| Admin API paths | `ADMIN_ROUTE_RULES`, checked in `require_admin`. The first matching rule wins. **An admin path without a rule is denied**, so a new endpoint cannot become reachable by accident. |
| Requests | Each category in `hr_requests/workflow.py` names its permission. The inbox, detail view, statistics, reports and CSV show only the categories the account holds. A request outside them answers **404**, not 403, so its existence is not revealed. |
| Documents | A document follows the permission of the record it belongs to (`documents.hr_can_access`): its request category or its owner type (`OWNER_PERMISSIONS`). This covers list, download and delete. |
| Audit log | Rows of confidential records (`CONFIDENTIAL_ENTITIES`: medical, complaint, disciplinary and their documents) are hidden from accounts without the matching permission. |
| Notifications | Sensitive kinds are named `private.*`. Their in-portal text is generic and their email/SMS copy is replaced by a fixed generic text (`n.private.*`). No medical detail, complaint text or disciplinary content leaves the portal. |
| Dashboard | Counts include only the categories and modules the account holds. |
| People picker | `GET /api/v1/admin/people` returns name, employee number and department only. |

## 3. Granting access

* **In the portal:** *Permissions* page (`/admin/permissions`), which needs `access_admin`.
  * Nobody can change their own permissions; the server refuses.
  * Inactive accounts have no access whatever their permission list says (`effective_permissions`).
    The page does not offer to edit them.
  * *Reset* returns an account to the standard set.
* **First grant (no account holds `access_admin` yet):** run on the server:
  ```bash
  python -m backend.permissions grant <identity> access_admin
  python -m backend.permissions show <identity>
  python -m backend.permissions revoke <identity> <permission>
  ```
* Every change is written to `audit_logs` (`permissions.updated`) with the before and after lists.

## 4. Confidential modules

### Medical certificates (`medical`)

* Visible only to holders of `medical`. Standard HR accounts get 404 for the request and its files.
* Notifications to HR and to the employee use generic text. The employee's notes and dates are never
  copied into a notification, email or SMS.
* No automatic approval, and no payroll or attendance effect. HR records *accepted* or *rejected*.
  Any payroll consequence is handled outside the portal.

### Complaints (`complaints`)

* **Not anonymous.** The form says so; HR sees who submitted the complaint.
* The complainant can name HR staff the complaint concerns. Those staff, and anyone HR later excludes:
  * cannot see the complaint: list, detail and documents answer 404;
  * receive no notification about it;
  * cannot be assigned to it.
* Exclusions can be added and never removed. Nobody can exclude themselves.
* Every view of a complaint is audited (`complaint.viewed`). The audit entry holds no text.

### Disciplinary notices (`disciplinary`)

* The employee receives only the fixed private text *«يرجى التوجه إلى قسم الموارد البشرية لاستلام
  المستند الخاص بك.»* The internal reference, notes and documents are never shown to the employee.
* The portal decides nothing and applies no penalty. It records:
  * that the notice was sent;
  * the optional "I have seen it" acknowledgement;
  * the collection of the document, with the HR person who recorded it.
* Every view is audited (`disciplinary.viewed`).

### Contract renewals (`contracts`)

* The employee sees a notice and a status. All final outcomes (renewed, not renewed, cancelled) show
  to the employee only as *closed*; HR communicates the outcome in person.
* "I have seen it" is an acknowledgement, not a signature or an acceptance of terms.
* The portal never renews or ends a contract automatically.

## 5. Employee side

* Employees can open only their own requests, complaints, notices and contract files. Others' records
  answer 404.
* No admin endpoint is reachable with an employee session. The browser test checks this for every
  Phase 3 admin endpoint.

## 6. Known gaps (not solved by Phase 3)

* No MFA and no single sign-on yet (`docs/AUDIT_2026-12.md` F-03).
* A holder of `medical`, `complaints` or `disciplinary` can read every record of that type except
  those they are excluded from. There is no per-department scoping, because the organisation chart is
  not confirmed (Q-02, Q-04).
* Retention periods for medical, complaint and disciplinary records are not defined (Q-11). Records
  are kept; nothing is hard-deleted.
