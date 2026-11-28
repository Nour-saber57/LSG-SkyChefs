"""Request categories and their allowed status transitions.

Two workflows exist today:

* ``inquiry`` (salary questions): HR answers, nothing is approved.
      pending -> under_review -> responded -> resolved
* ``approval`` (letters, holidays, insurance): HR decides.
      pending -> under_review -> approved | rejected ; approved -> completed

Every workflow lets the employee cancel a request that HR has not started.
Adding a new HR service means adding one entry to ``CATEGORIES``.
"""

from dataclasses import dataclass

PENDING = "pending"
UNDER_REVIEW = "under_review"
RESPONDED = "responded"
RESOLVED = "resolved"
APPROVED = "approved"
REJECTED = "rejected"
COMPLETED = "completed"
CANCELLED = "cancelled"

STATUS_LABELS = {
    PENDING: "Pending",
    UNDER_REVIEW: "Under review",
    RESPONDED: "Responded",
    RESOLVED: "Resolved",
    APPROVED: "Approved",
    REJECTED: "Rejected",
    COMPLETED: "Completed",
    CANCELLED: "Cancelled",
}

FLOWS: dict[str, dict[str, frozenset[str]]] = {
    "inquiry": {
        PENDING: frozenset({UNDER_REVIEW, RESPONDED, CANCELLED}),
        UNDER_REVIEW: frozenset({RESPONDED}),
        RESPONDED: frozenset({RESOLVED, UNDER_REVIEW}),
        RESOLVED: frozenset(),
        CANCELLED: frozenset(),
    },
    "approval": {
        PENDING: frozenset({UNDER_REVIEW, CANCELLED}),
        UNDER_REVIEW: frozenset({APPROVED, REJECTED}),
        APPROVED: frozenset({COMPLETED}),
        REJECTED: frozenset(),
        COMPLETED: frozenset(),
        CANCELLED: frozenset(),
    },
}

# Statuses that end a request and set completed_at.
FINAL_STATUSES = frozenset({RESOLVED, REJECTED, COMPLETED, CANCELLED})
# Statuses in which HR still owes a decision or answer (used for deadlines).
AWAITING_HR = frozenset({PENDING, UNDER_REVIEW})
# Transitions that must carry an explanation for the employee.
MESSAGE_REQUIRED = frozenset({RESPONDED, REJECTED})
# Statuses that record the deciding HR administrator.
DECISION_STATUSES = frozenset({RESPONDED, APPROVED, REJECTED})
# Transitions only the employee who owns the request may perform.
EMPLOYEE_TRANSITIONS = frozenset({CANCELLED})

PRIORITIES = ("low", "normal", "high", "urgent")


@dataclass(frozen=True)
class Category:
    key: str
    label: str
    prefix: str
    flow: str


CATEGORIES: dict[str, Category] = {
    c.key: c
    for c in (
        Category("salary", "Salary inquiry", "SAL", "inquiry"),
        Category("hr_letter", "HR letter", "LTR", "approval"),
        Category("holiday", "Holiday request", "HOL", "approval"),
        Category("insurance", "Insurance request", "INS", "approval"),
        Category("insurance_change", "Insurance change", "INC", "approval"),
    )
}


def allowed_transitions(category: str, status: str, *, by_employee: bool) -> list[str]:
    targets = FLOWS[CATEGORIES[category].flow].get(status, frozenset())
    if by_employee:
        return sorted(targets & EMPLOYEE_TRANSITIONS)
    return sorted(targets - EMPLOYEE_TRANSITIONS)


def make_reference(category: str, request_id: int, created_year: int) -> str:
    return f"{CATEGORIES[category].prefix}-{created_year}-{request_id:06d}"
