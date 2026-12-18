"""Add source reuse-permission gate and guideline excerpt embeddings.

Revision ID: b517e6a3c90f
Revises: a20e4d114728
Create Date: 2026-12-13
"""
from alembic import op
import sqlalchemy as sa

revision = "b517e6a3c90f"
down_revision = "a20e4d114728"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "guideline_sources",
        sa.Column("reuse_permission_status", sa.String(length=30), nullable=False,
                  server_default="pending_verification"),
    )
    op.add_column(
        "guideline_sources",
        sa.Column("permission_reference", sa.String(length=500), nullable=True),
    )
    op.add_column("guideline_excerpts", sa.Column("embedding_json", sa.JSON(), nullable=True))
    op.add_column("guideline_excerpts", sa.Column("embedding_model", sa.String(length=120), nullable=True))


def downgrade() -> None:
    op.drop_column("guideline_excerpts", "embedding_model")
    op.drop_column("guideline_excerpts", "embedding_json")
    op.drop_column("guideline_sources", "permission_reference")
    op.drop_column("guideline_sources", "reuse_permission_status")
