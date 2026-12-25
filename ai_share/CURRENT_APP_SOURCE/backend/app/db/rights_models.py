from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


def _new_id() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class GuidelineSourceRights(Base):
    """Source-specific rights record, separate from clinical source approval.

    Rights approval answers which processing/use activities are permitted.
    GuidelineSource.review_status and excerpt/rule review statuses remain
    independent clinical-governance decisions.
    """

    __tablename__ = "guideline_source_rights"
    __table_args__ = (
        UniqueConstraint("guideline_source_id", name="uq_guideline_source_rights_source"),
        Index("ix_guideline_source_rights_status", "rights_review_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    guideline_source_id: Mapped[str] = mapped_column(
        ForeignKey("guideline_sources.id", ondelete="CASCADE"), nullable=False
    )

    rights_basis: Mapped[str] = mapped_column(String(40), default="unknown", nullable=False)
    license_identifier: Mapped[str | None] = mapped_column(String(100))
    license_url: Mapped[str | None] = mapped_column(String(500))
    rights_holder: Mapped[str | None] = mapped_column(String(200))
    copyright_notice: Mapped[str | None] = mapped_column(Text)
    attribution_text: Mapped[str | None] = mapped_column(Text)

    share_alike_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    non_commercial: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    no_derivatives: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # not_reviewed | reviewed_no_exclusions | reviewed_and_excluded
    third_party_material_status: Mapped[str] = mapped_column(
        String(40), default="not_reviewed", nullable=False
    )
    third_party_exclusions_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    # Per-activity values: allowed | not_allowed | pending_verification |
    # permission_required | not_applicable. An explicit restriction can only
    # narrow the licence profile, never broaden it.
    activity_permissions_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    rights_review_status: Mapped[str] = mapped_column(
        String(30), default="pending_verification", nullable=False
    )
    verified_deployment_context: Mapped[str] = mapped_column(
        String(40), default="unknown", nullable=False
    )
    permission_reference: Mapped[str | None] = mapped_column(String(500))
    review_note: Mapped[str | None] = mapped_column(Text)
    reviewed_by_user_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )
