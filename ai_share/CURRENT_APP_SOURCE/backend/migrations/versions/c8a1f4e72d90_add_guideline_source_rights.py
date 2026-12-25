"""Add source-specific licensing and activity permissions.

Revision ID: c8a1f4e72d90
Revises: f65d9c2a1b70
Create Date: 2026-12-16
"""
from alembic import op
import sqlalchemy as sa

revision = "c8a1f4e72d90"
down_revision = "f65d9c2a1b70"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "guideline_source_rights",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("guideline_source_id", sa.String(length=36), nullable=False),
        sa.Column("rights_basis", sa.String(length=40), nullable=False, server_default="unknown"),
        sa.Column("license_identifier", sa.String(length=100), nullable=True),
        sa.Column("license_url", sa.String(length=500), nullable=True),
        sa.Column("rights_holder", sa.String(length=200), nullable=True),
        sa.Column("copyright_notice", sa.Text(), nullable=True),
        sa.Column("attribution_text", sa.Text(), nullable=True),
        sa.Column("share_alike_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("non_commercial", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("no_derivatives", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("third_party_material_status", sa.String(length=40), nullable=False, server_default="not_reviewed"),
        sa.Column("third_party_exclusions_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("activity_permissions_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("rights_review_status", sa.String(length=30), nullable=False, server_default="pending_verification"),
        sa.Column("verified_deployment_context", sa.String(length=40), nullable=False, server_default="unknown"),
        sa.Column("permission_reference", sa.String(length=500), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("reviewed_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["guideline_source_id"], ["guideline_sources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("guideline_source_id", name="uq_guideline_source_rights_source"),
    )
    op.create_index(
        "ix_guideline_source_rights_status",
        "guideline_source_rights",
        ["rights_review_status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_guideline_source_rights_status", table_name="guideline_source_rights")
    op.drop_table("guideline_source_rights")
