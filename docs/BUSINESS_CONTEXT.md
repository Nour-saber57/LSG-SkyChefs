# Business context and product vision

Source: client brief of 2026-12-02. Figures marked *assumption* are not verified company data.

## Company and industry

LSG Sky Chefs is an international airline catering company within the LSG Group: airline meal
production, industrial food preparation, food quality assurance, airport catering logistics, aircraft
catering services, workforce management, employee safety, food hygiene and regulatory compliance.

The Egyptian operation (Cairo) serves aviation catering, where employee availability, food safety and
on-time delivery are critical. *Assumption:* ~420 employees and ~3.4 million meals a year (historical
public figures); the client also gave ~1,000 employees and ~100 HR administrators as planning figures
(OPEN_QUESTIONS Q-01).

Much of the workforce is frontline and shift-based (kitchens, production, warehouses, transport), with
varied digital experience. The product must work for them on a phone, in Arabic, with minimal steps.

Possible departments (*not confirmed*, configurable): Human Resources, Production, Quality Assurance,
Food Safety, Logistics, Warehouse, Finance, Engineering & Maintenance, Administration, Senior Management.

## Product vision

A secure, scalable **Employee Services and Workforce Management Platform** connecting employees, HR,
supervisors and management. Every major feature must serve at least one objective:

1. Reduce paperwork and repetitive administration.
2. Improve employee access to HR services.
3. Centralise employee records.
4. Automate approval workflows.
5. Improve workforce visibility.
6. Manage training and qualifications.
7. Support food safety and operational compliance.
8. Improve internal communication.
9. Provide actionable management reports.
10. Establish accountability and traceability.

## Strategic priorities (planning guideline, not company statistics)

| Business area | Focus |
|---|---:|
| HR services and workflow automation | 25% |
| Training and compliance | 25% |
| Workforce management and attendance | 20% |
| Employee records and security | 15% |
| Management analytics | 10% |
| Activities and engagement | 5% |

Security, data integrity and privacy are mandatory in every module regardless of weight.

Delivery order: P0 foundation (auth, authorization, integrity, identity, security, repairs) →
P1 core (employee management, HR services, request management, admin workflows, notifications) →
P2 industry value (training, mandatory training, compliance, certification) → P3 workforce (leave,
attendance, supervisors, availability) → P4 intelligence (reports, KPIs, exports) → P5 engagement →
P6 advanced (approved integrations, AI, predictive analytics, multi-location).

## Future roles (authorization must accommodate)

Employee · HR officer · HR manager · Department supervisor · Training officer · Quality Assurance
officer · Senior management · Technical administrator · Read-only auditor.
Today: Employee and HR administrator (see docs/AUDIT_2026-12.md F-04).

## Industry-specific notes

* Training may be a prerequisite for performing duties (food safety, HACCP, hygiene, occupational
  safety, ramp safety, equipment). *Possible* categories, not confirmed requirements. Enrolment ≠
  completion ≠ qualification. Management must eventually answer: "Are employees currently qualified
  and trained for their assigned responsibilities?"
* Leave decisions stay with humans; staffing shortages inform, never auto-reject.
* Prefer integrating existing payroll/attendance systems over replacing them.
* Activities/engagement are optional participation and must not be confused with mandatory training.

## Proposed KPIs (targets, not measured performance)

| KPI | Proposed target | Data the system must collect |
|---|---:|---|
| Employee digital adoption | ≥ 90% | Accounts with a sign-in in period / active employees |
| HR request resolution time | ≤ 48 h | `hr_requests.created_at` → `completed_at` |
| SLA compliance | ≥ 95% | Closed before `due_at` / closed with a deadline |
| Mandatory training compliance | 100% | Valid completion per required course per employee (to build) |
| Employee record completeness | ≥ 98% | Required profile fields filled (to define) |
| Employee satisfaction | ≥ 85% | Survey (not built) |
| System availability | ≥ 99.9% | External uptime monitoring (not built) |
| Administrative time reduction | ≥ 40% | Baseline measurement needed before go-live |

No savings or improvements may be claimed without evidence.

## AI (later, after the core is stable)

Possible: policy assistant grounded in approved policies, request classification, document extraction,
training recommendations, report summaries, survey analysis, forecasting. AI never decides on
termination, discipline, salary, leave rejection, recruitment eligibility or evaluations; human
oversight, privacy controls and company approval are required. No employee data leaves the platform
without explicit approval.
