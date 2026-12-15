"""Expand legacy excerpt citation URL storage to match provenance references.

Revision ID: f65d9c2a1b70
Revises: c1638d9e2a10
Create Date: 2026-12-15
"""
from alembic import op
import sqlalchemy as sa

revision = "f65d9c2a1b70"
down_revision = "c1638d9e2a10"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # SQLite requires a batch table recreation; PostgreSQL performs ALTER COLUMN.
    with op.batch_alter_table("guideline_excerpts") as batch_op:
        batch_op.alter_column(
            "page_reference",
            existing_type=sa.String(length=80),
            type_=sa.String(length=1000),
            existing_nullable=True,
        )


def downgrade() -> None:
    bind = op.get_bind()
    too_long = bind.execute(sa.text(
        "SELECT COUNT(*) FROM guideline_excerpts "
        "WHERE page_reference IS NOT NULL AND LENGTH(page_reference) > 80"
    )).scalar_one()
    if too_long:
        raise RuntimeError(
            "Cannot downgrade: guideline_excerpts contains page_reference values "
            "longer than 80 characters. Preserve the data or migrate it first."
        )
    with op.batch_alter_table("guideline_excerpts") as batch_op:
        batch_op.alter_column(
            "page_reference",
            existing_type=sa.String(length=1000),
            type_=sa.String(length=80),
            existing_nullable=True,
        )
