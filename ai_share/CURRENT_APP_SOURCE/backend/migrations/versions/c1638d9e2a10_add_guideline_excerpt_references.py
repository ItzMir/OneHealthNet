"""Preserve all article and section references for deduplicated excerpts.

Revision ID: c1638d9e2a10
Revises: b517e6a3c90f
Create Date: 2026-12-14
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

revision = "c1638d9e2a10"
down_revision = "b517e6a3c90f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "guideline_excerpt_references",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "excerpt_id",
            sa.String(length=36),
            sa.ForeignKey("guideline_excerpts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("page_reference", sa.String(length=1000), nullable=False),
        sa.Column("section_title", sa.String(length=300), nullable=False, server_default=""),
        sa.Column("language", sa.String(length=8), nullable=False, server_default="en"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "excerpt_id", "page_reference", "section_title", "language",
            name="uq_guideline_excerpt_reference",
        ),
    )
    op.create_index(
        "ix_guideline_excerpt_references_excerpt",
        "guideline_excerpt_references",
        ["excerpt_id"],
    )
    op.create_index(
        "ix_guideline_excerpt_references_page",
        "guideline_excerpt_references",
        ["page_reference"],
    )

    # Backfill the one legacy citation stored on each existing excerpt row.
    # The v6.3 importer will add any other article/section references when
    # the existing manifest is re-run.
    bind = op.get_bind()
    rows = bind.execute(sa.text(
        "SELECT id, page_reference, section_title, language, created_at "
        "FROM guideline_excerpts "
        "WHERE page_reference IS NOT NULL AND TRIM(page_reference) <> ''"
    )).mappings().all()
    now = datetime.now(timezone.utc)
    for row in rows:
        bind.execute(
            sa.text(
                "INSERT INTO guideline_excerpt_references "
                "(id, excerpt_id, page_reference, section_title, language, created_at) "
                "VALUES (:id, :excerpt_id, :page_reference, :section_title, :language, :created_at)"
            ),
            {
                "id": str(uuid.uuid4()),
                "excerpt_id": row["id"],
                "page_reference": row["page_reference"],
                "section_title": row["section_title"] or "",
                "language": row["language"] or "en",
                "created_at": row["created_at"] or now,
            },
        )


def downgrade() -> None:
    op.drop_index("ix_guideline_excerpt_references_page", table_name="guideline_excerpt_references")
    op.drop_index("ix_guideline_excerpt_references_excerpt", table_name="guideline_excerpt_references")
    op.drop_table("guideline_excerpt_references")
