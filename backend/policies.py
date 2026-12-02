"""Business policies that HR can change without a code release.

Defaults live here; overrides are stored in the ``app_settings`` table and
edited from the HR Settings page. Values marked *provisional* are
development assumptions, not confirmed LSG Sky Chefs policy
(see docs/REQUIREMENTS.md).
"""

import time
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import JSON, ForeignKey, Integer, String, select
from sqlalchemy.orm import Mapped, Session, mapped_column

try:
    from . import audit
    from .database import Base, User
    from .i18n import t, validation_message
except ImportError:  # started from inside backend/ (legacy layout)
    import audit
    from database import Base, User
    from i18n import t, validation_message

REQUEST_CATEGORIES = ("salary", "hr_letter", "holiday", "insurance", "insurance_change")
# Categories added in Phase 3, whose processing target is set in hours.
TARGET_CATEGORIES = ("salary_certificate", "embassy_letter", "insurance_letter", "job_title_letter",
                     "medical_certificate")
TARGET_UNITS = ("elapsed_hours", "working_hours", "working_days")
# Message templates HR may reword. Allowed placeholder: {reference}.
TEMPLATE_KEYS = (
    "submitted.salary_certificate", "submitted.embassy_letter", "submitted.insurance_letter",
    "submitted.job_title_letter", "submitted.medical_certificate",
    "ready.salary_certificate", "ready.embassy_letter", "ready.insurance_letter", "ready.job_title_letter",
    "disciplinary.notice", "contract.notice",
)
SAFE_DOCUMENT_TYPES = ("pdf", "doc", "docx", "jpg", "jpeg", "png", "webp")


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[int] = mapped_column(Integer)


class Policies(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_default=True)

    # Python weekday numbers (Monday = 0 ... Sunday = 6). Sunday–Thursday.
    working_days: list[int] = Field(default_factory=lambda: [6, 0, 1, 2, 3])
    block_requests_on_non_working_days: bool = True
    public_holidays: list[date] = Field(default_factory=list)
    # Processing targets in working days per request type (provisional).
    request_sla_working_days: dict[str, int] = Field(
        default_factory=lambda: {
            "salary": 3,
            "hr_letter": 3,
            "holiday": 2,
            "insurance": 5,
            "insurance_change": 5,
        }
    )
    # Phase 3 processing targets requested by HR: 48 h for letters and
    # certificates, 24 h for medical certificates. Whether "hours" means
    # elapsed hours or hours on working days is not confirmed (provisional:
    # working_hours = the clock runs only on working days).
    request_targets: dict[str, dict] = Field(
        default_factory=lambda: {
            "salary_certificate": {"amount": 48, "unit": "working_hours"},
            "embassy_letter": {"amount": 48, "unit": "working_hours"},
            "insurance_letter": {"amount": 48, "unit": "working_hours"},
            "job_title_letter": {"amount": 48, "unit": "working_hours"},
            "medical_certificate": {"amount": 24, "unit": "working_hours"},
        }
    )
    # Empty = the built-in Arabic wording (see backend/i18n.py).
    message_templates: dict[str, str] = Field(default_factory=dict)
    notify_employee_when_overdue: bool = False
    overdue_reminder_repeat_hours: int = Field(default=24, ge=1, le=24 * 14)
    course_reminder_days: list[int] = Field(default_factory=lambda: [3, 1])
    activity_reminder_days: list[int] = Field(default_factory=lambda: [1])
    notify_on_publish: bool = True
    document_allowed_types: list[str] = Field(default_factory=lambda: list(SAFE_DOCUMENT_TYPES))
    document_max_mb: int = Field(default=10, ge=1, le=50)
    active_request_days: int = Field(default=30, ge=1, le=3650)
    password_min_length: int = Field(default=10, ge=8, le=128)
    survey_reminder_days_before_close: list[int] = Field(default_factory=lambda: [2])
    # Off until HR confirms the contract procedure (empty list = no reminders).
    contract_expiry_reminder_days: list[int] = Field(default_factory=list)
    disciplinary_acknowledgement_enabled: bool = True

    @field_validator("working_days")
    @classmethod
    def _working_days(cls, value):
        if not value or any(d not in range(7) for d in value):
            raise ValueError(t("v.choice"))
        return sorted(set(value))

    @field_validator("request_sla_working_days")
    @classmethod
    def _sla(cls, value):
        if set(value) - set(REQUEST_CATEGORIES) or any(not 0 <= v <= 60 for v in value.values()):
            raise ValueError(t("v.invalid"))
        return value

    @field_validator("request_targets")
    @classmethod
    def _targets(cls, value):
        cleaned = {}
        for key, target in value.items():
            if key not in TARGET_CATEGORIES or not isinstance(target, dict):
                raise ValueError(t("v.invalid"))
            unit, amount = target.get("unit"), target.get("amount")
            if unit not in TARGET_UNITS or not isinstance(amount, int) or isinstance(amount, bool):
                raise ValueError(t("v.invalid"))
            limit = 60 if unit == "working_days" else 24 * 60
            if not 0 <= amount <= limit:
                raise ValueError(t("v.invalid"))
            cleaned[key] = {"amount": amount, "unit": unit}
        return cleaned

    @field_validator("message_templates")
    @classmethod
    def _templates(cls, value):
        cleaned = {}
        for key, text in value.items():
            if key not in TEMPLATE_KEYS or not isinstance(text, str):
                raise ValueError(t("v.invalid"))
            text = text.strip()
            if len(text) > 500:
                raise ValueError(t("v.too_long", max=500))
            try:
                text.format(reference="X")
            except (KeyError, IndexError, ValueError):
                raise ValueError(t("template_placeholder")) from None
            if text:
                cleaned[key] = text
        return cleaned

    @field_validator("course_reminder_days", "activity_reminder_days", "survey_reminder_days_before_close",
                     "contract_expiry_reminder_days")
    @classmethod
    def _reminders(cls, value):
        if any(not 0 <= v <= 60 for v in value):
            raise ValueError(t("v.invalid"))
        return sorted(set(value), reverse=True)

    @field_validator("document_allowed_types")
    @classmethod
    def _types(cls, value):
        # Only types the server knows how to verify can be enabled; this
        # keeps executables and scripts out regardless of configuration.
        cleaned = sorted({v.lower().lstrip(".") for v in value})
        if not cleaned or set(cleaned) - set(SAFE_DOCUMENT_TYPES):
            raise ValueError(t("doc_type_not_allowed", types=", ".join(SAFE_DOCUMENT_TYPES)))
        return cleaned


# Keys whose defaults are development assumptions awaiting company confirmation.
PROVISIONAL = {
    "working_days",
    "block_requests_on_non_working_days",
    "public_holidays",
    "request_sla_working_days",
    "overdue_reminder_repeat_hours",
    "course_reminder_days",
    "activity_reminder_days",
    "active_request_days",
    "password_min_length",
    "request_targets",
    "message_templates",
    "notify_employee_when_overdue",
    "survey_reminder_days_before_close",
    "contract_expiry_reminder_days",
    "disciplinary_acknowledgement_enabled",
}


def template(db: Session, key: str, **values) -> str:
    """HR-configured wording for ``key``, or the built-in Arabic default."""
    custom = get_policies(db).message_templates.get(key)
    if custom:
        try:
            return custom.format(**values)
        except (KeyError, IndexError, ValueError):
            pass
    return t(f"tpl.{key}", **values)


def get_policies(db: Session) -> Policies:
    stored = {row.key: row.value for row in db.scalars(select(AppSetting))}
    values = {k: v for k, v in stored.items() if k in Policies.model_fields}
    try:
        return Policies(**values)
    except ValidationError:
        # A bad stored value must never take the platform down.
        return Policies()


def create_settings_router(get_db, require_admin, require_csrf) -> APIRouter:
    router = APIRouter(tags=["Settings"])

    def describe(db: Session) -> dict:
        current = get_policies(db).model_dump(mode="json")
        defaults = Policies().model_dump(mode="json")
        # Message templates fall back to the catalog texts: show those as defaults.
        defaults["message_templates"] = {key: t(f"tpl.{key}") for key in TEMPLATE_KEYS}
        return {
            key: {
                "value": current[key],
                "default": defaults[key],
                "provisional": key in PROVISIONAL,
            }
            for key in Policies.model_fields
        }

    @router.get("/api/v1/admin/settings", dependencies=[Depends(require_admin)])
    def read_settings(db: Session = Depends(get_db)):
        return describe(db)

    @router.put("/api/v1/admin/settings", dependencies=[Depends(require_csrf)])
    def update_settings(
        payload: dict[str, Any],
        request: Request,
        admin: User = Depends(require_admin),
        db: Session = Depends(get_db),
    ):
        for key in payload:
            if key not in Policies.model_fields:
                raise HTTPException(status_code=422, detail=t("setting_unknown", key=key))
        current = get_policies(db).model_dump(mode="json")
        try:
            merged = Policies(**{**current, **payload}).model_dump(mode="json")
        except ValidationError as error:
            raise HTTPException(
                status_code=422, detail=" ".join(validation_message(e) for e in error.errors())
            ) from error
        changed = {k: merged[k] for k in payload if merged[k] != current[k]}
        now = int(time.time())
        for key, value in changed.items():
            row = db.get(AppSetting, key)
            if row is None:
                db.add(AppSetting(key=key, value=value, updated_by=admin.id, updated_at=now))
            else:
                row.value, row.updated_by, row.updated_at = value, admin.id, now
        if changed:
            audit.record(
                db, "settings.updated", actor=admin, request=request,
                details={"changed": {k: [current[k], v] for k, v in changed.items()}},
            )
        db.commit()
        return describe(db)

    return router
