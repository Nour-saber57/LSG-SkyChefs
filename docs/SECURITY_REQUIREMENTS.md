# Security and privacy requirements

Status: ✅ implemented and tested · ⚠️ partial · ❌ missing (finding IDs from docs/AUDIT_2026-12.md).
Legal statements here are not legal advice: items marked **[Legal/IT]** need company approval.

## 1. Controls

| Requirement | Status | How / evidence |
|---|---|---|
| Password hashing | ✅ | Argon2 (`pwdlib`); dummy hash on unknown accounts against timing attacks |
| Password rules | ✅ | Min length (policy, default 10), letters + digits, not digits-only (blocks national IDs), not equal to ID/email |
| One-time initial passwords, forced change | ✅ | `accounts.py`; `test_first_sign_in_forces_password_change` |
| Session management | ⚠️ | Random token, only SHA-256 stored, HttpOnly + Secure + SameSite=Lax cookie, 8 h absolute expiry, revocation on deactivation/reset/role change/password change. ❌ idle timeout (F-03) |
| Admin MFA | ❌ | F-03 |
| Brute-force protection | ✅ | Per-IP and per-identity sign-in rate limits (`test_login_rate_limit`); ❌ limits on other endpoints (F-16) |
| CSRF | ✅ | Per-session HMAC token on every state-changing endpoint + origin check (endpoint inventory) |
| Role-based access | ⚠️ | Server-side on all 85 endpoints; only two roles; any HR admin can grant admin (F-04) |
| Object-level authorization (IDOR) | ✅ | Requests, documents, notifications, courses return 404 to non-owners (tests) |
| SQL injection | ✅ | SQLAlchemy parameters only; search text escaped (`test_admin_filters_and_search`) |
| XSS | ✅ | Frontend uses `textContent` only; CSP `script-src 'self'`, `object-src 'none'`, `frame-ancestors 'none'` |
| Security headers | ✅ | CSP, HSTS (when secure cookies), X-Frame-Options, nosniff, Referrer-Policy, Permissions-Policy |
| File uploads | ⚠️ | Allow-list of verifiable types, content signature check, macro-free DOCX, size limits, random names, attachment-only download with sandbox CSP. ❌ malware scanning, `.doc` macros, upload rate limit (F-15, F-16) |
| Sensitive data in notifications | ❌ | Reply text appears in previews / external copies (F-07, **P0**) |
| Audit logging | ✅ | Sign-ins (incl. failures), decisions, assignments, account/role/settings changes, document upload/download/removal. ⚠️ may capture a password typed into the username box (F-12) |
| Secrets | ✅ | Environment variables only; production refuses to start without `SECRET_KEY` or with insecure cookies; `.env` ignored by Git |
| Error handling | ✅ | Generic Arabic messages; validation errors never echo submitted values |
| HTTPS | ⚠️ | Enforced by deployment (HSTS when `COOKIE_SECURE=true`); proxy headers documented |
| Account deactivation | ✅ | Revokes sessions immediately; history kept |
| Backups and recovery | ❌ | Not tested (F-01, **P0**) |
| Data retention | ⚠️ | Nothing deleted automatically; retention policy not defined **[Legal/IT]** |
| Monitoring / alerting | ❌ | F-19 |

## 2. Personal data inventory (for the legal/IT review)

| Data | Where | Sensitivity |
|---|---|---|
| Name, employee ID, department, job title, role | `users`, `departments` | Personal |
| Work email, phone (HR-validated) | `users` | Personal contact |
| Salary questions and HR answers | `hr_requests`, `request_events` | Confidential (financial) |
| Holiday dates and reasons | `hr_requests.details`, `message` | Personal; reasons may reveal health or family matters |
| Insurance requests (may mention family members) | `hr_requests` | Confidential; may include third parties |
| Uploaded documents (IDs, certificates, medical notes possible) | `documents` (disk or database) | Potentially special-category |
| Course responses and decline reasons | `course_decisions` | Personal |
| Sign-in history, IP addresses | `audit_logs`, `login_sessions` | Personal / security |
| Notifications (may echo request content until F-07) | `notifications`, `notification_deliveries` | Confidential |

National ID numbers are **not** stored.

## 3. Requiring company decisions [Legal/IT]

1. Applicability of Egypt's Personal Data Protection Law (Law No. 151 of 2020) and its implementing
   rules to this processing; required notices/consents; data-protection responsibilities.
2. Hosting location and cross-border transfer (current demo target: Vercel + Neon, outside Egypt).
3. Retention periods for requests, documents, audit logs, sessions; deletion/anonymisation procedure
   for leavers.
4. Who may see salary, insurance, holiday reasons, complaints (role design, F-04).
5. MFA method acceptable to company IT (authenticator app, SSO).
6. Integration with company identity provider (e.g. Microsoft Entra ID) instead of local passwords.
7. Incident response contact and breach notification procedure.

## 4. Rules for every change

Server-side authorization and object-level checks; CSRF on writes; no secrets or message bodies in
logs, audit details, notification previews or external messages; validate all input; additive
migrations with backups; tests for unauthorised access and IDOR on every new endpoint.
