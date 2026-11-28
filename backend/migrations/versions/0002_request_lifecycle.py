"""Unified HR request lifecycle, in-app notifications and audit log.

Copies every existing salary, HR letter, holiday, insurance and insurance
change record into ``hr_requests`` with status ``pending`` and a
``legacy_source``/``legacy_id`` pointer. The original tables and rows are
left untouched.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-28
"""

from datetime import date, datetime, timezone

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

PREFIX = {
    "salary": ("SAL", "Salary inquiry"),
    "hr_letter": ("LTR", "HR letter"),
    "holiday": ("HOL", "Holiday request"),
    "insurance": ("INS", "Insurance request"),
    "insurance_change": ("INC", "Insurance change"),
}


def upgrade() -> None:
    op.create_table(
        "hr_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reference", sa.String(32), unique=True),
        sa.Column("employee_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("category", sa.String(30), nullable=False, index=True),
        sa.Column("status", sa.String(30), nullable=False, index=True),
        sa.Column("priority", sa.String(10), nullable=False, server_default="normal"),
        sa.Column("assigned_to_id", sa.Integer(), sa.ForeignKey("users.id"), index=True),
        sa.Column("subject", sa.String(200), nullable=False),
        sa.Column("message", sa.Text(), nullable=False, server_default=""),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.Integer(), nullable=False, index=True),
        sa.Column("updated_at", sa.Integer(), nullable=False),
        sa.Column("due_at", sa.Integer(), index=True),
        sa.Column("completed_at", sa.Integer()),
        sa.Column("legacy_source", sa.String(40)),
        sa.Column("legacy_id", sa.Integer()),
        sa.UniqueConstraint("legacy_source", "legacy_id", name="uq_hr_requests_legacy"),
        sa.CheckConstraint(
            "priority IN ('low', 'normal', 'high', 'urgent')", name="ck_hr_requests_priority"
        ),
    )
    op.create_index("ix_hr_requests_status_created", "hr_requests", ["status", "created_at"])

    op.create_table(
        "request_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("request_id", sa.Integer(), sa.ForeignKey("hr_requests.id"), nullable=False, index=True),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("from_status", sa.String(30)),
        sa.Column("to_status", sa.String(30)),
        sa.Column("body", sa.Text()),
        sa.Column("internal", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.Integer(), nullable=False),
    )

    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("kind", sa.String(50), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("link", sa.String(300)),
        sa.Column("dedupe_key", sa.String(160), unique=True),
        sa.Column("created_at", sa.Integer(), nullable=False, index=True),
        sa.Column("read_at", sa.Integer(), index=True),
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id"), index=True),
        sa.Column("action", sa.String(80), nullable=False, index=True),
        sa.Column("entity_type", sa.String(50)),
        sa.Column("entity_id", sa.String(64)),
        sa.Column("ip_address", sa.String(64)),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.Integer(), nullable=False, index=True),
    )

    _copy_legacy_requests()


def _copy_legacy_requests() -> None:
    connection = op.get_bind()
    metadata = sa.MetaData()
    requests = sa.Table(
        "hr_requests",
        metadata,
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("reference", sa.String),
        sa.Column("employee_id", sa.Integer),
        sa.Column("category", sa.String),
        sa.Column("status", sa.String),
        sa.Column("priority", sa.String),
        sa.Column("subject", sa.String),
        sa.Column("message", sa.Text),
        sa.Column("details", sa.JSON),
        sa.Column("created_at", sa.Integer),
        sa.Column("updated_at", sa.Integer),
        sa.Column("legacy_source", sa.String),
        sa.Column("legacy_id", sa.Integer),
    )
    events = sa.table(
        "request_events",
        sa.column("request_id", sa.Integer),
        sa.column("actor_id", sa.Integer),
        sa.column("kind", sa.String),
        sa.column("to_status", sa.String),
        sa.column("body", sa.Text),
        sa.column("internal", sa.Boolean),
        sa.column("created_at", sa.Integer),
    )

    def add(source, legacy_id, employee_id, category, created_at, message, details=None, subject=None):
        prefix, label = PREFIX[category]
        result = connection.execute(
            requests.insert().values(
                employee_id=employee_id,
                category=category,
                status="pending",
                priority="normal",
                subject=(subject or label)[:200],
                message=message or "",
                details=details or {},
                created_at=created_at,
                updated_at=created_at,
                legacy_source=source,
                legacy_id=legacy_id,
            )
        )
        new_id = result.inserted_primary_key[0]
        year = datetime.fromtimestamp(created_at, tz=timezone.utc).year
        connection.execute(
            requests.update()
            .where(requests.c.id == new_id)
            .values(reference=f"{prefix}-{year}-{new_id:06d}")
        )
        connection.execute(
            events.insert().values(
                request_id=new_id,
                actor_id=employee_id,
                kind="created",
                to_status="pending",
                body="Imported from the previous version of the platform.",
                internal=False,
                created_at=created_at,
            )
        )

    rows = []
    for row in connection.execute(
        sa.text("SELECT id, employee_id, service, message, created_at FROM hr_messages")
    ):
        category = row.service if row.service in ("salary", "hr_letter") else "salary"
        rows.append((row.created_at, "hr_messages", row.id, row.employee_id, category, row.message, None, None))

    for row in connection.execute(
        sa.text("SELECT id, employee_id, start_date, end_date, reason, created_at FROM holiday_requests")
    ):
        start, end = str(row.start_date)[:10], str(row.end_date)[:10]
        try:
            days = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
        except ValueError:
            days = None
        details = {"start_date": start, "end_date": end, "calendar_days": days}
        subject = f"Holiday {start} to {end}" + (f" ({days} day{'s' if days != 1 else ''})" if days else "")
        rows.append((row.created_at, "holiday_requests", row.id, row.employee_id, "holiday", row.reason, details, subject))

    for row in connection.execute(
        sa.text("SELECT id, employee_id, employee_code, message, created_at FROM insurance_requests")
    ):
        details = {"employee_code_provided": row.employee_code} if row.employee_code else {}
        rows.append((row.created_at, "insurance_requests", row.id, row.employee_id, "insurance", row.message, details, None))

    for row in connection.execute(
        sa.text("SELECT id, employee_id, created_at FROM insurance_change_requests")
    ):
        rows.append((row.created_at, "insurance_change_requests", row.id, row.employee_id, "insurance_change", "", None, None))

    # Oldest first so the new ids follow the original submission order.
    for created_at, source, legacy_id, employee_id, category, message, details, subject in sorted(
        rows, key=lambda r: (r[0], r[1], r[2])
    ):
        add(source, legacy_id, employee_id, category, created_at, message, details, subject)


def downgrade() -> None:
    # The legacy tables were never modified, so dropping the new tables
    # returns the database to its previous state (new submissions made after
    # the upgrade would be lost).
    op.drop_table("audit_logs")
    op.drop_table("notifications")
    op.drop_table("request_events")
    op.drop_index("ix_hr_requests_status_created", table_name="hr_requests")
    op.drop_table("hr_requests")
