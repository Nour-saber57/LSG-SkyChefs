"""Optional database storage for documents and course images.

Used on hosts without a persistent disk (FILE_STORAGE=database, e.g. Vercel).
Additive and nullable: existing files on disk keep working.

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-29
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("content", sa.LargeBinary()))
    op.add_column("courses", sa.Column("image_data", sa.LargeBinary()))
    op.add_column("courses", sa.Column("image_type", sa.String(20)))


def downgrade() -> None:
    with op.batch_alter_table("courses") as batch:
        batch.drop_column("image_type")
        batch.drop_column("image_data")
    with op.batch_alter_table("documents") as batch:
        batch.drop_column("content")
