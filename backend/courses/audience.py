"""Who a course or activity is for: everyone, or selected employees and/or departments.

Department membership is evaluated when the content is read, so an
employee who moves department sees the content of their new department.
"""

from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Session

try:
    from ..database import Department, User
    from ..i18n import t
except ImportError:  # started from inside backend/ (legacy layout)
    from database import Department, User
    from i18n import t

Audience = Literal["all", "selected"]


class AudienceIn(BaseModel):
    audience: Audience = "all"
    employee_ids: list[int] = Field(default_factory=list, max_length=5000)
    department_ids: list[int] = Field(default_factory=list, max_length=500)


def validate_audience(db: Session, audience: str, employee_ids: list[int], department_ids: list[int]) -> tuple[list[int], list[int]]:
    if audience == "all":
        return [], []
    employee_ids, department_ids = sorted(set(employee_ids)), sorted(set(department_ids))
    if not employee_ids and not department_ids:
        raise HTTPException(status_code=422, detail=t("audience_required"))
    if employee_ids:
        found = db.scalars(select(User.id).where(User.id.in_(employee_ids), User.role == "user", User.active.is_(True))).all()
        if len(found) != len(employee_ids):
            raise HTTPException(status_code=422, detail=t("audience_invalid"))
    if department_ids:
        found = db.scalars(select(Department.id).where(Department.id.in_(department_ids), Department.active.is_(True))).all()
        if len(found) != len(department_ids):
            raise HTTPException(status_code=422, detail=t("audience_invalid"))
    return employee_ids, department_ids


def visible_condition(content_id_column, audience_column, recipient_table, department_table, link_column_name: str, user: User):
    """SQL condition: the content row is visible to ``user``."""
    recipient_link = getattr(recipient_table.c, link_column_name)
    department_link = getattr(department_table.c, link_column_name)
    conditions = [
        audience_column == "all",
        exists().where(recipient_link == content_id_column, recipient_table.c.employee_id == user.id),
    ]
    if user.department_id:
        conditions.append(exists().where(department_link == content_id_column,
                                         department_table.c.department_id == user.department_id))
    return or_(*conditions)


def eligible_employee_ids(db: Session, audience: str, employee_ids: list[int], department_ids: list[int]) -> list[int]:
    query = select(User.id).where(User.role == "user", User.active.is_(True))
    if audience != "all":
        parts = []
        if employee_ids:
            parts.append(User.id.in_(employee_ids))
        if department_ids:
            parts.append(User.department_id.in_(department_ids))
        if not parts:
            return []
        query = query.where(or_(*parts))
    return list(db.scalars(query.order_by(User.id)))


def audience_summary(db: Session, employee_ids: list[int], department_ids: list[int]) -> dict:
    employees = db.execute(select(User.id, User.name).where(User.id.in_(employee_ids)).order_by(User.name)).all() if employee_ids else []
    departments = db.execute(select(Department.id, Department.name).where(Department.id.in_(department_ids)).order_by(Department.name)).all() if department_ids else []
    return {
        "employees": [{"id": i, "name": n} for i, n in employees],
        "departments": [{"id": i, "name": n} for i, n in departments],
    }
