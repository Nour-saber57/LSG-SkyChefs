# Open questions

Unconfirmed business requirements. Nothing here may be treated as fact or hard-coded; where work
can proceed, a safe and reversible default is noted. Confirmed answers move to docs/REQUIREMENTS.md.
**Blocking** = a feature cannot be finalised without the answer.

## Decisions requested from the product owner

| ID | Question | Default until answered |
|---|---|---|
| D-1 | Accept one-time random passwords + forced change instead of the national ID as the initial password? | Implemented that way |
| D-2 | May HR ever permanently delete a course (e.g. only without responses)? | Soft delete only |
| D-3 | Approve React + TypeScript frontend migration (SYSTEM_ARCHITECTURE §7)? | Current no-build frontend |
| D-4 | Approve the incremental plan in docs/AUDIT_2026-12.md, starting with Step 0 (privacy fixes) and Step 1 (roles + MFA)? | Not started |

## Company information needed

| ID | Topic | Question | Blocking | Affects |
|---|---|---|---|---|
| Q-01 | Sizing | Current headcount and number of HR/supervisor users (brief: ~420; earlier: ~1,000 + 100 HR)? | No | Capacity planning |
| Q-02 | Organisation | Official departments, positions and reporting lines (who supervises whom)? | Yes (supervisor workflows) | F-05 |
| Q-03 | Employee IDs | Official employee ID format; source of truth (HR/payroll system)? | No | Validation, import |
| Q-04 | Roles | Which roles exist (HR officer/manager, supervisor, training officer, QA, management, auditor, technical admin) and what may each see/approve? | Yes (permission model) | F-04 |
| Q-05 | Existing systems | Which payroll, attendance, time-clock or HRIS systems are in use, and can they be integrated? | Yes (leave/attendance) | F-11 |
| Q-06 | Leave | Leave types, balances, accrual, approval chain, past dates, minimum notice, emergency exceptions? | Yes | F-11 |
| Q-07 | Complaints | Complaint procedure, who may read complaints, anonymity, escalation? | Yes | F-10 |
| Q-08 | Training | Mandatory courses per role/department, certificate validity periods, renewal rules, assessment rules, who records attendance? | Yes (compliance rules) | F-06 |
| Q-09 | Deadlines | Official processing targets per request type; working week; public holiday calendar? | No (provisional in Settings) | Settings |
| Q-10 | Hosting | Production hosting (company data centre or cloud), region, backup policy, company IT owner? | Yes (go-live) | F-01 |
| Q-11 | Privacy/legal | Legal review under Egypt's data protection law; retention periods; cross-border hosting approval? | Yes (real data) | F-02 |
| Q-12 | Identity | Use company single sign-on (e.g. Microsoft Entra ID) and MFA policy? | No | F-03 |
| Q-13 | Notifications | Email server / SMS provider and approval to send external notifications? | No | Channels stay off |
| Q-14 | HR letters | Letter types, approved templates, signatures, verification codes? | Yes (document generation) | Templates |
| Q-15 | Branding | Official logo, colours, fonts? | No | CSS variables |
| Q-16 | Language | English required at launch or later? | No | F-14 |
| Q-17 | Investigations | Procedure, investigators, access, evidence, retention, legal steps? | Yes (whole module) | Not built |
| Q-18 | KPIs | Baseline measurements for administrative time and satisfaction before go-live? | No | KPI reporting |

## Phase 3 — provisional choices awaiting confirmation

Built with a safe, reversible default. Each one can be changed in *Settings* or with a small code
change; none of them is company policy until HR confirms it.

| ID | Question | Default until answered | Where to change |
|---|---|---|---|
| P3-01 | Do "48 hours" / "24 hours" mean elapsed hours, or hours on working days? | Working hours: every hour of a working day counts, weekends and public holidays do not (Africa/Cairo). Office hours are not modelled: 48 h from Thursday 10:00 ends Monday 10:00 | Settings → service targets (unit per service) |
| P3-02 | May a medical certificate be submitted on a weekend or public holiday? | Yes (an employee can fall ill any day); its deadline starts on the next working day | `workflow.py` `always_open` |
| P3-03 | Should the deadline pause while HR waits for the employee's clarification? | No pause; HR can move the deadline by hand | Not configurable yet |
| P3-04 | Survey defaults: questions, window, who may answer, whether results show names | Five 1–5 questions + one comment; opens on the course's last day for 7 days; employees who accepted the course (acceptance is not proof of attendance); results identified, with an "aggregate" option that hides names in screens and exports but is not full anonymity | Per survey in *Course evaluations* |
| P3-05 | What does the employee see as the outcome of a contract renewal? | Only "closed"; HR communicates renewed / not renewed in person | `contracts.employee_status` |
| P3-06 | Contract expiry reminders: wanted, and how many days before? | Off | Settings → contract reminders |
| P3-07 | May employees acknowledge disciplinary notices in the portal? | Yes ("I have seen it", not acceptance) | Settings |
| P3-08 | Complaints: who handles them, escalation, anonymity (see Q-07) | Holders of the `complaints` permission, minus the people concerned; not anonymous, stated on the form | Permissions page |
| P3-09 | Is contract renewal data sensitive enough to need an explicit grant? | No: `contracts` is in the standard HR set | `permissions.PERMISSIONS` |
| P3-10 | Wording of acknowledgement and "ready" texts for services other than the salary certificate and medical certificate (drafted by analogy) | Drafted texts in `backend/i18n.py` (`tpl.*`) | Settings → message templates |
| P3-11 | Should employees be told when their request passes its deadline? | No | Settings |
| P3-12 | What happens after a medical certificate is accepted (payroll, attendance)? | Nothing in the portal; HR acts outside it | — |
| P3-13 | Retention periods for medical, complaint and disciplinary records (see Q-11) | Kept indefinitely; never hard-deleted | — |
