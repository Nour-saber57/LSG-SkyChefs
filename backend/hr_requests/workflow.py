"""Request categories and their allowed status transitions.

Workflows:

* ``inquiry`` (salary questions): HR answers, nothing is approved.
      pending -> under_review -> responded -> resolved
* ``approval`` (letters, holidays, insurance): HR decides.
      pending -> under_review -> approved | rejected ; approved -> completed
* ``document`` (salary certificate, insurance letter, job title letter):
  HR prepares a paper the employee collects at the HR office.
      pending -> under_review -> ready_for_collection -> collected
      under_review -> rejected | awaiting_clarification
* ``approval_document`` (embassy letter): HR decides, then prepares it.
      pending -> under_review -> approved -> ready_for_collection -> collected
      under_review -> rejected | awaiting_clarification
* ``review`` (medical certificate): HR reviews a submitted document.
      pending -> under_review -> accepted | rejected | awaiting_clarification

``awaiting_clarification`` returns to ``under_review`` when the employee
answers (or HR resumes). Nothing moves on its own when a deadline passes.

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
AWAITING_CLARIFICATION = "awaiting_clarification"
READY_FOR_COLLECTION = "ready_for_collection"
COLLECTED = "collected"
ACCEPTED = "accepted"

STATUS_LABELS = {
    PENDING: "Pending",
    UNDER_REVIEW: "Under review",
    RESPONDED: "Responded",
    RESOLVED: "Resolved",
    APPROVED: "Approved",
    REJECTED: "Rejected",
    COMPLETED: "Completed",
    CANCELLED: "Cancelled",
    AWAITING_CLARIFICATION: "Awaiting clarification",
    READY_FOR_COLLECTION: "Ready for collection",
    COLLECTED: "Collected",
    ACCEPTED: "Accepted",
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
    "document": {
        PENDING: frozenset({UNDER_REVIEW, CANCELLED}),
        UNDER_REVIEW: frozenset({READY_FOR_COLLECTION, REJECTED, AWAITING_CLARIFICATION}),
        AWAITING_CLARIFICATION: frozenset({UNDER_REVIEW}),
        READY_FOR_COLLECTION: frozenset({COLLECTED}),
        COLLECTED: frozenset(),
        REJECTED: frozenset(),
        CANCELLED: frozenset(),
    },
    "approval_document": {
        PENDING: frozenset({UNDER_REVIEW, CANCELLED}),
        UNDER_REVIEW: frozenset({APPROVED, REJECTED, AWAITING_CLARIFICATION}),
        AWAITING_CLARIFICATION: frozenset({UNDER_REVIEW}),
        APPROVED: frozenset({READY_FOR_COLLECTION}),
        READY_FOR_COLLECTION: frozenset({COLLECTED}),
        COLLECTED: frozenset(),
        REJECTED: frozenset(),
        CANCELLED: frozenset(),
    },
    "review": {
        PENDING: frozenset({UNDER_REVIEW, CANCELLED}),
        UNDER_REVIEW: frozenset({ACCEPTED, REJECTED, AWAITING_CLARIFICATION}),
        AWAITING_CLARIFICATION: frozenset({UNDER_REVIEW}),
        ACCEPTED: frozenset(),
        REJECTED: frozenset(),
        CANCELLED: frozenset(),
    },
}

# Statuses that end a request and set completed_at.
FINAL_STATUSES = frozenset({RESOLVED, REJECTED, COMPLETED, CANCELLED, COLLECTED, ACCEPTED})
# Statuses in which HR still owes a decision or answer (used for deadlines).
AWAITING_HR = frozenset({PENDING, UNDER_REVIEW})
# Transitions that must carry an explanation for the employee.
MESSAGE_REQUIRED = frozenset({RESPONDED, REJECTED, AWAITING_CLARIFICATION})
# Statuses that record the deciding HR administrator.
DECISION_STATUSES = frozenset({RESPONDED, APPROVED, REJECTED, ACCEPTED, READY_FOR_COLLECTION})
# The employee is expected to act (answer HR or collect a document).
AWAITING_EMPLOYEE = frozenset({AWAITING_CLARIFICATION, READY_FOR_COLLECTION})
# Transitions only the employee who owns the request may perform.
EMPLOYEE_TRANSITIONS = frozenset({CANCELLED})

PRIORITIES = ("low", "normal", "high", "urgent")


@dataclass(frozen=True)
class Category:
    key: str
    label: str
    prefix: str
    flow: str
    # HR permission needed to see and process it (see permissions.py).
    permission: str = "requests"
    # Health or similarly private data: generic notification texts only.
    sensitive: bool = False
    # Refuse a new request while one of the same kind is still open.
    single_open: bool = False
    # Accepted on non-working days too (an employee can fall ill any day).
    always_open: bool = False


CATEGORIES: dict[str, Category] = {
    c.key: c
    for c in (
        Category("salary", "Salary inquiry", "SAL", "inquiry"),
        Category("hr_letter", "HR letter", "LTR", "approval"),
        Category("holiday", "Holiday request", "HOL", "approval"),
        Category("insurance", "Insurance request", "INS", "approval", permission="insurance"),
        Category("insurance_change", "Insurance change", "INC", "approval", permission="insurance"),
        Category("salary_certificate", "Salary certificate", "SCT", "document", single_open=True),
        Category("embassy_letter", "Embassy letter", "EMB", "approval_document"),
        Category("insurance_letter", "Insurance letter", "INL", "document", permission="insurance"),
        Category("job_title_letter", "Job title change letter", "JTL", "document", permission="insurance",
                 single_open=True),
        Category("medical_certificate", "Medical certificate", "MED", "review", permission="medical",
                 sensitive=True, always_open=True),
    )
}


def allowed_transitions(category: str, status: str, *, by_employee: bool) -> list[str]:
    targets = FLOWS[CATEGORIES[category].flow].get(status, frozenset())
    if by_employee:
        return sorted(targets & EMPLOYEE_TRANSITIONS)
    return sorted(targets - EMPLOYEE_TRANSITIONS)


def make_reference(category: str, request_id: int, created_year: int) -> str:
    return f"{CATEGORIES[category].prefix}-{created_year}-{request_id:06d}"


def categories_for(permissions) -> list[str]:
    """Request categories an HR account with ``permissions`` may see."""
    return [c.key for c in CATEGORIES.values() if c.permission in permissions]
