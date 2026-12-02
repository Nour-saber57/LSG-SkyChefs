# Product roadmap

Prioritised by docs/BUSINESS_CONTEXT.md (P0 foundation → P6 advanced) and the findings in
docs/AUDIT_2026-12.md. Status: ✅ done and tested · 🟡 in progress · ⬜ planned · ⛔ waiting for company input.

## Delivered (see CHANGELOG.md)

| Capability | Status |
|---|---|
| Sign-in with automatic role routing, sessions, CSRF, rate limits, security headers | ✅ |
| HR-created accounts, one-time passwords, forced change, deactivation, session revocation | ✅ |
| Departments (provisional), HR-validated contact changes | ✅ |
| Shared HR request lifecycle for 5 services; working-day deadlines; overdue; documents | ✅ |
| My Requests (employee) and Request Management (HR) | ✅ |
| Courses (audiences, accept/decline, statistics) and activities (audiences, archive) | ✅ |
| In-app notifications, automation queue + worker, simulated email/SMS | ✅ |
| Dashboards, reports, CSV export, audit log, settings | ✅ |
| Arabic RTL interface, calm redesign of main screens | ✅ |
| PostgreSQL support verified; Vercel preparation | ✅ (not yet deployed) |
| **Phase 3** (branch, not merged): salary certificate, embassy, insurance and job title letters with ready/collected; medical certificates (restricted); clarification replies; hour-based targets; message templates; course evaluations; contract renewals; disciplinary notices; complaints; granular HR permissions; within-target reporting — see docs/PHASE3_IMPLEMENTATION_REPORT.md | ✅ tested, awaiting approval |

## Next steps (incremental plan)

| Step | Priority | Items | Findings | Status |
|---|---|---|---|---|
| 0. Safety baseline | P0 | No sensitive text in notifications/external copies (🟡 done for medical, complaints, disciplinary via `private.*` kinds; ordinary request replies still copied); remove legacy register endpoint; audit-log identity fix; ignore aborted requests (CI, ✅ done); upload rate limit; `.doc` off by default | F-07, F-08, F-12, F-17, F-16, F-15 | ⬜ ready to start |
| 1. Access control | P0/P1 | ✅ Granular HR permissions (Phase 3, docs/SECURITY_PERMISSIONS.md); ⬜ TOTP MFA for HR; idle timeout; department scoping | F-04, F-03 | 🟡 (scoping ⛔ Q-02, Q-04) |
| 2. Employee master data | P1 | Status, joining date, position, supervisor, leaver handling, completeness report | F-05 | ⬜ (org data ⛔ Q-02) |
| 3. Requests completed | P1 | ✅ Employee replies, awaiting clarification, ready/collected, complaints (Phase 3, provisional procedure P3-08); ⬜ personal-info update; general support; deadline pause during clarification (P3-03); letter generation from templates (Q-14) | F-09, F-10 | 🟡 |
| 4. Training compliance | P2 | Mandatory assignments + due dates; attendance + completion; certificates + expiry reminders; compliance report | F-06 | ⬜ (catalogue ⛔ Q-08) |
| 5. Analytics | P4 | Department/date filters, Excel, KPI measures (SLA, resolution time, adoption, completeness, training compliance) | F-13 | ⬜ |
| 6. Production platform | P0 for go-live | Hosting decision, backups + restore test, monitoring, container image | F-01, F-02, F-19, F-23 | ⛔ Q-10, Q-11 |
| 7. Workforce | P3 | Leave types/balances; attendance/shifts or integration | F-11 | ⛔ Q-05, Q-06 |
| 8. Polish | P5 | English UI, remaining screens, technical debt, self-hosted font, engagement content | F-14, F-18, F-21, F-24–F-27 | ⬜ |
| Later | P6 | Approved integrations, AI assistance, predictive analytics, multi-location | — | ⛔ |

## Production readiness checklist

| Gate | Status |
|---|---|
| Core workflows end to end | ✅ (browser test) |
| Authentication and authorization tested | ✅ (MFA ❌, roles ⚠️) |
| Persistent data, verified migrations (SQLite + PostgreSQL) | ✅ |
| Confidential data access controlled | ⚠️ (permissions ✅ Phase 3; MFA ❌; F-07 for ordinary requests) |
| Backup restoration tested | ❌ (F-01) |
| Mobile usability | ✅ (390 px checks) |
| Critical errors handled | ✅ |
| Production configuration documented | ⚠️ (Vercel documented; production host pending) |
| Reproducible deployment | ⚠️ |
| Monitoring | ❌ |
| Client acceptance testing | ❌ |
| Company IT, legal and stakeholder approval | ❌ (Q-10, Q-11) |
