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
