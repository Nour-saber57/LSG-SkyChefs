"""Baseline: the schema that existed before Alembic was introduced.

This migration is idempotent so it can be applied to:
* an empty database (creates everything), and
* an existing database created by the old ``create_all`` start-up code,
  including the old start-up ``ALTER TABLE`` fixes. Existing tables and rows
  are never dropped or rewritten.

Revision ID: 0001
Revises:
Create Date: 2026-11-28
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _id():
    return sa.Column("id", sa.Integer(), primary_key=True)


def _user_fk(name="employee_id", index=True):
    return sa.Column(name, sa.Integer(), sa.ForeignKey("users.id"), nullable=False, index=index)


TABLES = {
    "users": lambda: (
        _id(),
        sa.Column("identity", sa.String(254), nullable=False, unique=True, index=True),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("password_hash", sa.String(512), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
    ),
    "login_sessions": lambda: (
        sa.Column("token_hash", sa.String(64), primary_key=True),
        _user_fk("user_id"),
        sa.Column("csrf_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.Integer(), nullable=False, index=True),
    ),
    "login_limits": lambda: (
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("hits", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.Integer(), nullable=False, index=True),
    ),
    "hr_messages": lambda: (
        _id(),
        _user_fk(),
        sa.Column("service", sa.String(40), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Integer(), nullable=False),
    ),
    "holiday_requests": lambda: (
        _id(),
        _user_fk(),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Integer(), nullable=False),
    ),
    "insurance_requests": lambda: (
        _id(),
        _user_fk(),
        sa.Column("employee_code", sa.String(50), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Integer(), nullable=False),
    ),
    "insurance_change_requests": lambda: (
        _id(),
        _user_fk(),
        sa.Column("created_at", sa.Integer(), nullable=False),
    ),
    "courses": lambda: (
        _id(),
        sa.Column("title", sa.String(150), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("start_date", sa.String(10), nullable=False),
        sa.Column("end_date", sa.String(10)),
        sa.Column("archived_at", sa.Integer(), index=True),
        sa.Column("duration", sa.String(100), nullable=False),
        sa.Column("location", sa.String(150), nullable=False),
        sa.Column("image_path", sa.String(100)),
        sa.Column("created_at", sa.Integer(), nullable=False),
    ),
    "course_decisions": lambda: (
        _id(),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id"), nullable=False, index=True),
        _user_fk(),
        sa.Column("decision", sa.String(20), nullable=False),
        sa.Column("reason", sa.Text()),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.UniqueConstraint("course_id", "employee_id", name="uq_course_employee"),
        sa.CheckConstraint("decision IN ('enrolled', 'excused')", name="ck_course_decision"),
        sa.CheckConstraint(
            "decision <> 'excused' OR (reason IS NOT NULL AND length(trim(reason)) > 0)",
            name="ck_course_excuse_reason",
        ),
    ),
    "activities": lambda: (
        _id(),
        sa.Column("title", sa.String(150), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("location", sa.String(150), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.Column("archived_at", sa.Integer(), index=True),
        sa.CheckConstraint("kind IN ('activity', 'program')", name="ck_activity_kind"),
        sa.CheckConstraint("end_date >= start_date", name="ck_activity_dates"),
    ),
    "activity_recipients": lambda: (
        sa.Column("activity_id", sa.Integer(), sa.ForeignKey("activities.id"), primary_key=True),
        sa.Column("employee_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True),
    ),
}


def upgrade() -> None:
    connection = op.get_bind()
    existing = set(sa.inspect(connection).get_table_names())
    # Dictionary order respects foreign-key dependencies.
    for name, columns in TABLES.items():
        if name not in existing:
            op.create_table(name, *columns())

    # Column fixes previously applied at start-up by initialize_database().
    inspector = sa.inspect(connection)
    course_columns = {c["name"] for c in inspector.get_columns("courses")}
    if "end_date" not in course_columns:
        op.add_column("courses", sa.Column("end_date", sa.String(10)))
    if "archived_at" not in course_columns:
        op.add_column("courses", sa.Column("archived_at", sa.Integer()))
    course_indexes = {i["name"] for i in sa.inspect(connection).get_indexes("courses")}
    if "ix_courses_archived_at" not in course_indexes:
        op.create_index("ix_courses_archived_at", "courses", ["archived_at"])

    insurance_columns = {c["name"] for c in inspector.get_columns("insurance_requests")}
    if "employee_code" not in insurance_columns:
        op.add_column(
            "insurance_requests",
            sa.Column("employee_code", sa.String(50), nullable=False, server_default=""),
        )
    if "message" not in insurance_columns:
        op.add_column(
            "insurance_requests",
            sa.Column("message", sa.Text(), nullable=False, server_default=""),
        )

    # Read-only helper views that existed before; kept for compatibility.
    views = set(sa.inspect(connection).get_view_names())
    for view, role in (("admin_emails", "admin"), ("employee_emails", "user")):
        if view not in views:
            op.execute(
                f"CREATE VIEW {view} AS "
                "SELECT identity AS email, name, active FROM users "
                f"WHERE role = '{role}' AND identity LIKE '%@%'"
            )


def downgrade() -> None:
    # Dropping the baseline would delete all data; intentionally unsupported.
    raise RuntimeError("The baseline migration cannot be downgraded.")
