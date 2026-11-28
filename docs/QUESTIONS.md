# Questions for LSG Sky Chefs

Grouped so they can be answered in one pass. Items marked **blocking** stop a
module from being finalised; everything else has a safe default noted.

## A. Accounts and identity (blocking for Employee Management)
1. How many employees and HR staff will use the platform? (sizing, hosting)
2. What is the employee ID format (e.g. `E1002`, numeric, from payroll)? Is it unique and permanent?
3. Does every employee have a corporate email? If not, how should password reset work for those without one (HR-issued one-time code? manager?).
4. Who creates accounts — HR manually, bulk import from a spreadsheet, or sync from an HR/payroll system?
5. List of departments (and do they have managers recorded somewhere)?
6. Password policy requirements, if any (length, expiry, MFA)?

## B. Roles and approvals (blocking for permissions)
1. One HR role, or several (e.g. HR officer, HR manager, payroll, investigator, read-only auditor)? What may each do?
2. Who approves holidays: HR only, the line manager, or manager then HR?
3. Which decisions require a second approver (e.g. HR letters signed by an HR manager)?

## C. Courses and activities
1. Should courses have an enrolment deadline separate from the start date? Currently responses close when a course ends.
2. Should courses be assignable to selected employees/departments (like activities), and is attendance/completion tracking required?
3. Are reminders wanted before courses/activities start? How many days before?

## D. Processing deadlines
1. Target processing time per request type (salary inquiry, HR letter, holiday, insurance, insurance change)? In working days or calendar hours?
2. Working week and public holidays to exclude (Sun–Thu? Egyptian public holidays?).
3. Should holiday requests be refused for past dates, or allowed (e.g. sick leave registered afterwards)? Minimum notice?

## E. Notifications (blocking for external channels)
1. Besides in-app notifications: email (which server — Microsoft 365?), Microsoft Teams, SMS?
2. Should employees get a daily digest or immediate notifications?

## F. HR documents (blocking for document issuance)
1. Which HR letter types are needed (salary certificate, employment certificate, embassy letter, …)?
2. Please supply approved templates (Arabic and/or English). We will not invent official wording.
3. Signatures and stamps: scanned image, typed name of signatory, or physically signed after printing? Who may sign?
4. Should issued documents carry a verification code/QR so third parties can check authenticity?

## G. Hosting, branding and language
1. Internal company server or cloud? Windows or Linux? Is PostgreSQL available?
2. Integration with an existing HR or payroll system (which one)?
3. Official brand guidelines and logo files we may use? (The current login logo was drawn in code and is unverified.)
4. Arabic and English with right-to-left layout, or English only?
5. Data retention: how long to keep requests, notifications, audit logs and sessions?
6. Approval to frontend migration to React + TypeScript (see ARCHITECTURE.md §7)?

## H. Investigations (blocking for the whole module)
1. Describe the investigation procedure: who opens a case, who investigates, who decides, can the employee see or respond?
2. Who may see investigation data? Should even HR administrators be excluded by default?
3. Evidence types and size limits; retention period; legal requirements (e.g. Egyptian Labour Law notification steps)?
