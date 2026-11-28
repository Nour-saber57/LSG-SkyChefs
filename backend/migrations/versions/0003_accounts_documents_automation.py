"""Departments, employee profiles, documents, course/activity audiences,
configurable policies and the persistent automation queue.

Additive only: new tables and nullable columns. Existing data is kept:
* users whose login identity is an email get it copied into ``email``;
* activities that had selected recipients are marked ``audience='selected'``;
* existing courses stay visible to all employees (``audience='all'``).

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-28
"""

import time

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

# Development placeholders (docs/REQUIREMENTS.md A7). HR renames or
# deactivates them once the official list is available.
PROVISIONAL_DEPARTMENTS = [
    "الموارد البشرية", "العمليات", "التموين", "الخدمات اللوجستية",
    "مراقبة الجودة", "المالية", "تقنية المعلومات", "الشؤون الإدارية",
]


def _add_fk_column(table: str, name: str, target: str, constraint: str) -> None:
    """Add a nullable integer foreign-key column without rebuilding the table."""
    if op.get_bind().dialect.name == "sqlite":
        # SQLite supports REFERENCES in ADD COLUMN; Alembic would insist on a table copy.
        op.execute(f"ALTER TABLE {table} ADD COLUMN {name} INTEGER REFERENCES {target}(id)")
    else:
        op.add_column(table, sa.Column(name, sa.Integer(), sa.ForeignKey(f"{target}.id", name=constraint)))


def upgrade() -> None:
    now = int(time.time())
    op.create_table(
        "departments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(150), nullable=False, unique=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.Integer(), nullable=False),
    )
    departments = sa.table("departments", sa.column("name", sa.String), sa.column("active", sa.Boolean),
                           sa.column("created_at", sa.Integer))
    op.bulk_insert(departments, [{"name": n, "active": True, "created_at": now} for n in PROVISIONAL_DEPARTMENTS])

    # Columns are added in place (no table rebuild), which keeps existing
    # rows and the old helper views untouched on SQLite and PostgreSQL.
    for column in (
        sa.Column("email", sa.String(254)),
        sa.Column("phone", sa.String(30)),
        sa.Column("pending_email", sa.String(254)),
        sa.Column("pending_phone", sa.String(30)),
        sa.Column("job_title", sa.String(150)),
        sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.Integer()),
        sa.Column("updated_at", sa.Integer()),
        sa.Column("last_login_at", sa.Integer()),
        sa.Column("password_changed_at", sa.Integer()),
    ):
        op.add_column("users", column)
    _add_fk_column("users", "department_id", "departments", "fk_users_department")
    op.create_index("uq_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_department_id", "users", ["department_id"])
    op.execute("UPDATE users SET email = identity WHERE identity LIKE '%@%'")

    _add_fk_column("hr_requests", "decided_by_id", "users", "fk_hr_requests_decided_by")
    op.add_column("hr_requests", sa.Column("decided_at", sa.Integer()))

    for column in (
        sa.Column("response_deadline", sa.String(10)),
        sa.Column("deleted_at", sa.Integer()),
        sa.Column("audience", sa.String(10), nullable=False, server_default="all"),
        sa.Column("updated_at", sa.Integer()),
    ):
        op.add_column("courses", column)
    _add_fk_column("courses", "created_by", "users", "fk_courses_created_by")
    op.create_index("ix_courses_deleted_at", "courses", ["deleted_at"])
    op.create_table(
        "course_recipients",
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id"), primary_key=True),
        sa.Column("employee_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True),
    )
    op.create_table(
        "course_departments",
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id"), primary_key=True),
        sa.Column("department_id", sa.Integer(), sa.ForeignKey("departments.id"), primary_key=True),
    )

    op.add_column("activities", sa.Column("audience", sa.String(10), nullable=False, server_default="all"))
    op.add_column("activities", sa.Column("updated_at", sa.Integer()))
    op.execute("UPDATE activities SET audience = 'selected' WHERE id IN (SELECT activity_id FROM activity_recipients)")
    op.create_table(
        "activity_departments",
        sa.Column("activity_id", sa.Integer(), sa.ForeignKey("activities.id"), primary_key=True),
        sa.Column("department_id", sa.Integer(), sa.ForeignKey("departments.id"), primary_key=True),
    )

    op.create_table(
        "documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("request_id", sa.Integer(), sa.ForeignKey("hr_requests.id"), index=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id"), index=True),
        sa.Column("uploaded_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("original_name", sa.String(255), nullable=False),
        sa.Column("stored_name", sa.String(80), nullable=False, unique=True),
        sa.Column("extension", sa.String(10), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("description", sa.String(500), nullable=False, server_default=""),
        sa.Column("internal", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.Integer(), nullable=False, index=True),
        sa.Column("deleted_at", sa.Integer()),
        sa.Column("deleted_by", sa.Integer(), sa.ForeignKey("users.id")),
    )

    op.create_table(
        "app_settings",
        sa.Column("key", sa.String(80), primary_key=True),
        sa.Column("value", sa.JSON()),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("updated_at", sa.Integer(), nullable=False),
    )

    op.create_table(
        "automation_jobs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(80), nullable=False, index=True),
        sa.Column("payload", sa.JSON()),
        sa.Column("idempotency_key", sa.String(160), unique=True),
        sa.Column("status", sa.String(20), nullable=False, index=True),
        sa.Column("run_at", sa.Integer(), nullable=False, index=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("locked_until", sa.Integer()),
        sa.Column("last_error", sa.Text()),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.Column("finished_at", sa.Integer()),
    )
    op.create_table(
        "automation_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("automation_jobs.id"), nullable=False, index=True),
        sa.Column("kind", sa.String(80), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("message", sa.Text(), nullable=False, server_default=""),
        sa.Column("started_at", sa.Integer(), nullable=False, index=True),
        sa.Column("finished_at", sa.Integer(), nullable=False),
    )
    op.create_table(
        "notification_deliveries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("notification_id", sa.Integer(), sa.ForeignKey("notifications.id"), nullable=False, index=True),
        sa.Column("channel", sa.String(10), nullable=False),
        sa.Column("destination", sa.String(254), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, index=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text()),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.Column("sent_at", sa.Integer()),
        sa.UniqueConstraint("notification_id", "channel", name="uq_delivery_channel"),
    )


def downgrade() -> None:
    for table in ("notification_deliveries", "automation_runs", "automation_jobs", "app_settings", "documents",
                  "activity_departments", "course_departments", "course_recipients"):
        op.drop_table(table)
    with op.batch_alter_table("activities") as batch:
        batch.drop_column("updated_at")
        batch.drop_column("audience")
    op.drop_index("ix_courses_deleted_at", table_name="courses")
    with op.batch_alter_table("courses") as batch:
        for column in ("updated_at", "created_by", "audience", "deleted_at", "response_deadline"):
            batch.drop_column(column)
    with op.batch_alter_table("hr_requests") as batch:
        batch.drop_column("decided_at")
        batch.drop_column("decided_by_id")
    op.drop_index("ix_users_department_id", table_name="users")
    op.drop_index("uq_users_email", table_name="users")
    op.execute("DROP VIEW IF EXISTS admin_emails")
    op.execute("DROP VIEW IF EXISTS employee_emails")
    with op.batch_alter_table("users") as batch:
        for column in ("password_changed_at", "last_login_at", "updated_at", "created_at", "must_change_password",
                       "job_title", "department_id", "pending_phone", "pending_email", "phone", "email"):
            batch.drop_column(column)
    op.drop_table("departments")
    for view, role in (("admin_emails", "admin"), ("employee_emails", "user")):
        op.execute(f"CREATE VIEW {view} AS SELECT identity AS email, name, active FROM users "
                   f"WHERE role = '{role}' AND identity LIKE '%@%'")
