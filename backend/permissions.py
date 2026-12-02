"""Granular HR permissions.

Roles stay ``user`` (employee) and ``admin`` (HR staff). Inside HR, what an
account may do is a set of *permissions* (capabilities, not job titles):

* ``users.permissions`` is ``NULL`` for every account created before Phase 3
  and for new HR accounts: they get the **standard** set, which is exactly
  what every HR administrator could do before (no behaviour change).
* **Sensitive** permissions (medical certificates, complaints, disciplinary
  records, managing permissions) are never part of the standard set. They
  must be granted explicitly, through the HR interface by someone holding
  ``access_admin`` (never to themselves) or, for the very first grant, from
  the server with ``python -m backend.permissions grant <identity> <permission>``.

Authorization is enforced on the server: admin API paths are mapped to a
permission in ``ADMIN_ROUTE_RULES`` (checked by ``require_admin``), and
request categories carry their own permission (``hr_requests/workflow.py``).
"""

import sys
import time
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

try:
    from . import audit
    from .database import User
    from .i18n import t
except ImportError:  # started from inside backend/ (legacy layout)
    import audit
    from database import User
    from i18n import t

# key -> sensitive?
PERMISSIONS: dict[str, bool] = {
    "requests": False,      # general HR requests: salary, letters, embassy letters, holidays
    "insurance": False,     # social insurance requests and letters
    "medical": True,        # medical certificates (health data)
    "training": False,      # courses and course evaluations
    "activities": False,    # activities and recreational events
    "contracts": False,     # employment contract renewals
    "complaints": True,     # confidential employee complaints
    "disciplinary": True,   # disciplinary notices
    "employees": False,     # employee accounts and departments
    "reports": False,       # reports and exports
    "system": False,        # settings and automation
    "audit": False,         # audit log
    "access_admin": True,   # grant and revoke permissions
}
STANDARD = frozenset(k for k, sensitive in PERMISSIONS.items() if not sensitive)
SENSITIVE = frozenset(k for k, sensitive in PERMISSIONS.items() if sensitive)
REQUEST_PERMISSIONS = frozenset({"requests", "insurance", "medical"})

# (method or None for all, path prefix, permission or None for "any HR account").
# The first matching rule wins; admin paths without a rule are denied, so a
# new admin endpoint cannot be reachable by accident.
ADMIN_ROUTE_RULES: list[tuple[str | None, str, str | frozenset | None]] = [
    (None, "/api/v1/auth/register", "employees"),  # legacy account creation
    (None, "/api/v1/admin/permissions", "access_admin"),
    (None, "/api/v1/admin/dashboard", None),
    (None, "/api/v1/admin/staff", None),
    (None, "/api/v1/admin/people", None),
    (None, "/api/v1/admin/documents", None),          # filtered per document inside
    (None, "/api/v1/admin/requests", REQUEST_PERMISSIONS),  # filtered per category inside
    ("GET", "/api/v1/admin/departments", None),       # names only, needed for targeting
    (None, "/api/v1/admin/departments", "employees"),
    (None, "/api/v1/admin/employees", "employees"),
    (None, "/api/v1/admin/courses", "training"),
    (None, "/api/v1/admin/surveys", "training"),
    (None, "/api/v1/admin/reports/courses", "training"),
    (None, "/api/v1/admin/reports/surveys", "training"),
    (None, "/api/v1/admin/reports", "reports"),
    ("GET", "/api/v1/admin/activities/recipients", None),
    (None, "/api/v1/admin/activities", "activities"),
    (None, "/api/v1/admin/contracts", "contracts"),
    (None, "/api/v1/admin/complaints", "complaints"),
    (None, "/api/v1/admin/disciplinary", "disciplinary"),
    (None, "/api/v1/admin/settings", "system"),
    (None, "/api/v1/admin/automation", "system"),
    (None, "/api/v1/admin/audit-logs", "audit"),
]


def effective_permissions(user: User | None) -> frozenset[str]:
    if user is None or user.role != "admin" or not user.active:
        return frozenset()
    if user.permissions is None:
        return STANDARD
    return frozenset(p for p in user.permissions if p in PERMISSIONS)


def has_permission(user: User, permission: str) -> bool:
    return permission in effective_permissions(user)


def route_permission(method: str, path: str):
    """Permission an admin API path needs; ``False`` when no rule covers it."""
    for rule_method, prefix, permission in ADMIN_ROUTE_RULES:
        if (rule_method is None or rule_method == method) and (path == prefix or path.startswith(prefix + "/")
                                                                or path.startswith(prefix + ".")):
            return permission
    return False


def check_route(user: User, method: str, path: str) -> None:
    needed = route_permission(method, path)
    if needed is False and not path.startswith("/api/v1/admin"):
        return
    granted = effective_permissions(user)
    if needed is False:
        raise HTTPException(status_code=403, detail=t("permission_denied"))
    if needed is None:
        return
    if isinstance(needed, frozenset):
        if not needed & granted:
            raise HTTPException(status_code=403, detail=t("permission_denied"))
    elif needed not in granted:
        raise HTTPException(status_code=403, detail=t("permission_denied"))


# Audit entity types of confidential records -> permission needed to see them.
CONFIDENTIAL_ENTITIES = {
    "medical_certificate": "medical",
    "medical_document": "medical",
    "complaint": "complaints",
    "complaint_document": "complaints",
    "disciplinary_notice": "disciplinary",
    "disciplinary_document": "disciplinary",
}


def audit_visibility(user: User):
    """SQL condition hiding audit entries the user may not see."""
    from sqlalchemy import or_

    try:
        from .audit import AuditLog
    except ImportError:  # legacy layout
        from audit import AuditLog
    granted = effective_permissions(user)
    hidden = [entity for entity, permission in CONFIDENTIAL_ENTITIES.items() if permission not in granted]
    if not hidden:
        return AuditLog.id.is_not(None)
    return or_(AuditLog.entity_type.is_(None), AuditLog.entity_type.not_in(hidden))


def holders(db: Session, permission: str) -> list[int]:
    """Active HR accounts holding ``permission`` (e.g. who to notify)."""
    admins = db.scalars(select(User).where(User.role == "admin", User.active.is_(True)))
    return [u.id for u in admins if permission in effective_permissions(u)]


# ----------------------------------------------------------------------
# API
# ----------------------------------------------------------------------


class PermissionsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # None = back to the standard set.
    permissions: list[Annotated[str, Field(max_length=40)]] | None


def describe(user: User) -> dict:
    return {
        "user_id": user.id,
        "standard": user.permissions is None,
        "permissions": sorted(effective_permissions(user)),
    }


def catalog() -> list[dict]:
    return [{"key": k, "sensitive": s, "standard": k in STANDARD} for k, s in PERMISSIONS.items()]


def create_permissions_router(get_db, require_admin, require_csrf) -> APIRouter:
    router = APIRouter(tags=["Permissions"])

    def staff_member(db: Session, user_id: int) -> User:
        user = db.get(User, user_id)
        if user is None or user.role != "admin":
            raise HTTPException(status_code=404, detail=t("not_found"))
        return user

    @router.get("/api/v1/admin/permissions")
    def list_permissions(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        staff = db.scalars(select(User).where(User.role == "admin").order_by(User.name)).all()
        return {
            "catalog": catalog(),
            "staff": [{"id": u.id, "name": u.name, "identity": u.identity, "active": u.active, **describe(u)}
                      for u in staff],
        }

    @router.put("/api/v1/admin/permissions/{user_id}", dependencies=[Depends(require_csrf)])
    def set_permissions(user_id: int, payload: PermissionsIn, request: Request,
                        admin: User = Depends(require_admin), db: Session = Depends(get_db)):
        target = staff_member(db, user_id)
        if target.id == admin.id:
            # Nobody widens (or narrows) their own access.
            raise HTTPException(status_code=403, detail=t("permission_self"))
        if payload.permissions is not None:
            unknown = set(payload.permissions) - set(PERMISSIONS)
            if unknown:
                raise HTTPException(status_code=422, detail=t("permission_unknown"))
        before = sorted(effective_permissions(target))
        target.permissions = sorted(set(payload.permissions)) if payload.permissions is not None else None
        target.updated_at = int(time.time())
        after = sorted(effective_permissions(target))
        audit.record(db, "permissions.updated", actor=admin, entity_type="user", entity_id=target.id,
                     request=request, details={"before": before, "after": after})
        db.commit()
        return describe(target)

    return router


# ----------------------------------------------------------------------
# Command line (server operators): first grant of sensitive permissions
# ----------------------------------------------------------------------


def _cli(argv: list[str]) -> int:
    usage = "usage: python -m backend.permissions (show|grant|revoke) <identity> [permission]"
    if len(argv) < 2 or argv[0] not in ("show", "grant", "revoke") or (argv[0] != "show" and len(argv) < 3):
        print(usage)
        return 2
    try:
        from .config import Settings, make_engine
    except ImportError:  # legacy layout
        from config import Settings, make_engine
    from sqlalchemy.orm import sessionmaker

    engine = make_engine(Settings().database_url)
    with sessionmaker(engine)() as db:
        user = db.scalar(select(User).where(User.identity == argv[1].strip().casefold()))
        if user is None or user.role != "admin":
            print("No HR account with that identity.")
            return 1
        if argv[0] != "show":
            permission = argv[2]
            if permission not in PERMISSIONS:
                print("Unknown permission. Known: " + ", ".join(PERMISSIONS))
                return 2
            current = set(effective_permissions(user))
            current = current | {permission} if argv[0] == "grant" else current - {permission}
            before = sorted(effective_permissions(user))
            user.permissions = sorted(current)
            audit.record(db, "permissions.updated", actor=None, entity_type="user", entity_id=user.id,
                         details={"before": before, "after": sorted(current), "via": "command line"})
            db.commit()
        print(f"{user.identity}: {', '.join(sorted(effective_permissions(user))) or '(none)'}")
    engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
