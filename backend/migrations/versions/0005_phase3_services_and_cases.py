"""Phase 3: HR permissions, course evaluations, contract renewals,
disciplinary notices, complaints and document owners.

Additive only. Existing rows are untouched:
* ``users.permissions`` is NULL for every existing account, which means the
  standard HR permission set (what every HR administrator could do before);
* ``documents.owner_type/owner_id`` are NULL for existing documents, which
  stay attached to their request or course.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-02
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def _fk(name: str, target: str = "users", nullable: bool = True, index: bool = False) -> sa.Column:
    return sa.Column(name, sa.Integer(), sa.ForeignKey(f"{target}.id"), nullable=nullable, index=index)


def upgrade() -> None:
    # Columns added in place (no table rebuild) so legacy views stay intact on SQLite.
    op.add_column("users", sa.Column("permissions", sa.JSON()))
    op.add_column("documents", sa.Column("owner_type", sa.String(30)))
    op.add_column("documents", sa.Column("owner_id", sa.Integer()))
    op.create_index("ix_documents_owner", "documents", ["owner_type", "owner_id"])

    op.create_table(
        "case_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("case_type", sa.String(30), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        _fk("actor_id"),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("from_status", sa.String(30)),
        sa.Column("to_status", sa.String(30)),
        sa.Column("body", sa.Text()),
        sa.Column("internal", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.Integer(), nullable=False),
    )
    op.create_index("ix_case_events_case", "case_events", ["case_type", "case_id"])

    op.create_table(
        "course_surveys",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id"), nullable=False, unique=True),
        sa.Column("questions", sa.JSON(), nullable=False),
        sa.Column("opens_at", sa.Integer(), nullable=False),
        sa.Column("closes_at", sa.Integer(), nullable=False),
        sa.Column("results_visibility", sa.String(20), nullable=False, server_default="identified"),
        sa.Column("published_at", sa.Integer()),
        _fk("created_by"),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.Integer(), nullable=False),
    )
    op.create_table(
        "survey_responses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("survey_id", sa.Integer(), sa.ForeignKey("course_surveys.id"), nullable=False, index=True),
        _fk("employee_id", nullable=False, index=True),
        sa.Column("answers", sa.JSON(), nullable=False),
        sa.Column("submitted_at", sa.Integer(), nullable=False),
        sa.UniqueConstraint("survey_id", "employee_id", name="uq_survey_response_employee"),
    )
    op.create_table(
        "contract_renewals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reference", sa.String(32), unique=True),
        _fk("employee_id", nullable=False, index=True),
        sa.Column("status", sa.String(20), nullable=False, index=True),
        sa.Column("contract_end_date", sa.Date()),
        sa.Column("message", sa.Text(), nullable=False, server_default=""),
        _fk("created_by"),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.Integer(), nullable=False),
        sa.Column("notified_at", sa.Integer()),
        sa.Column("acknowledged_at", sa.Integer()),
        sa.Column("closed_at", sa.Integer()),
    )
    op.create_table(
        "disciplinary_notices",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reference", sa.String(32), unique=True),
        _fk("employee_id", nullable=False, index=True),
        sa.Column("internal_reference", sa.String(100), nullable=False, server_default=""),
        sa.Column("internal_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(20), nullable=False, index=True),
        _fk("created_by"),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.Integer(), nullable=False),
        sa.Column("notified_at", sa.Integer()),
        sa.Column("acknowledged_at", sa.Integer()),
        sa.Column("collected_at", sa.Integer()),
        _fk("collected_recorded_by"),
        sa.Column("cancelled_at", sa.Integer()),
    )
    op.create_table(
        "complaints",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reference", sa.String(32), unique=True),
        _fk("employee_id", nullable=False, index=True),
        sa.Column("subject", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, index=True),
        _fk("assigned_to_id", index=True),
        sa.Column("excluded_user_ids", sa.JSON(), nullable=False),
        sa.Column("resolution", sa.Text()),
        sa.Column("created_at", sa.Integer(), nullable=False, index=True),
        sa.Column("updated_at", sa.Integer(), nullable=False),
        sa.Column("resolved_at", sa.Integer()),
        sa.Column("closed_at", sa.Integer()),
    )


def downgrade() -> None:
    # Only what this revision added. Phase 3 records are lost on downgrade,
    # so take a backup first (python -m backend.migrate copies SQLite files).
    for table in ("complaints", "disciplinary_notices", "contract_renewals", "survey_responses",
                  "course_surveys", "case_events"):
        op.drop_table(table)
    op.drop_index("ix_documents_owner", table_name="documents")
    # Native DROP COLUMN (SQLite 3.35+, PostgreSQL): no table rebuild.
    for table, column in (("documents", "owner_id"), ("documents", "owner_type"), ("users", "permissions")):
        op.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
