"""OneHealthNet Stage 4: granular, authenticated clinical evidence review.

This is a local CLI reviewer, not a patient-facing endpoint. Every approval is
per source, per excerpt, or per recommendation rule. Decisions are audited in
existing audit_logs; no migration or embedding operation is performed.
"""
from __future__ import annotations

import argparse
import getpass
import html
import json
import re
import sys
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .core.dependencies import get_user_roles
from .core.security import verify_password
from .db.models import (
    AuditLog,
    GuidelineExcerpt,
    GuidelineExcerptReference,
    GuidelineSource,
    RecommendationDefinition,
    User,
)
from .db.session import SessionLocal
from .db.rights_models import GuidelineSourceRights
from .services.source_rights import can_source_activity, current_deployment_context
from .services.recommendation_engine import _ALLOWED_CATEGORIES, validate_recommendation_rule

STAGING_BASE = (
    "https://raw.githubusercontent.com/ItzMir/OneHealthNet/main/"
    "OHN_Stage3_Input_20261215_215047/"
)

# These are the exact selected page-image files present in the Stage 3 GitHub
# staging directory. Other pages fall back to the source PDF at its page anchor.
_VISUAL_PAGES: dict[str, tuple[str, set[int]]] = {
    "PDF-A9A229035FC2": ("0298ae1f-74b4-4d1e-af83-860bd08ce0fd", {1}),
    "PDF-5140968000DD": ("343ee5ba-1c44-428f-bcf2-78a672d69fa1", {1}),
    "PDF-51B4F1E11211": ("3b573af1983144b4adbeda11611d750f", {4, 5, 6, 8, 12, 14, 16, 18, 20, 22, 24, 28, 62, 115, 116}),
    "PDF-1F836448BC5F": ("3bc668c4-6277-49db-9471-ba99f33bc586", {2, 80}),
    "PDF-71B216B19A22": ("87476b46-56c9-47f0-8cbb-ba221818083e", {1, 2, 3}),
    "PDF-4AD1E429AF05": ("e44a9bbf32bc4a7a8b5e48f8f668fd87", {5, 6, 7, 9, 13, 15, 17, 19, 21, 23, 27, 28, 32, 35, 38, 53, 66, 124, 131, 137, 138}),
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _fail(message: str) -> None:
    raise SystemExit(message)


def _validate_note(note: str | None) -> str:
    value = (note or "").strip()
    if len(value) < 10:
        _fail("A review note of at least 10 characters is required for the audit trail.")
    return value[:4000]


def _is_placeholder_permission_reference(value: str | None) -> bool:
    text = (value or "").strip().lower()
    if len(text) < 6:
        return True
    blocked = (
        "owner attestation",
        "exact source-specific",
        "exact document reference",
        "reference not supplied",
        "not included in this package",
        "not provided",
        "pending",
        "tbd",
        "todo",
        "permission obtained",
        "permission was obtained",
    )
    return any(item in text for item in blocked)


def _page_number(*values: str | None) -> int | None:
    for value in values:
        if not value:
            continue
        match = re.search(r"(?:#|\?|&)page=(\d+)", value, flags=re.IGNORECASE)
        if match:
            return int(match.group(1))
        match = re.search(r"PDF\s*page\s*(\d+)", value, flags=re.IGNORECASE)
        if match:
            return int(match.group(1))
    return None


def _pdf_page_url(source: GuidelineSource, refs: list[GuidelineExcerptReference], excerpt: GuidelineExcerpt) -> str | None:
    for ref in refs:
        url = (ref.page_reference or "").strip()
        if url.startswith("https://") or url.startswith("http://"):
            return url
    page = _page_number(excerpt.page_reference, excerpt.section_title)
    if source.source_url:
        base = source.source_url.split("#", 1)[0]
        return f"{base}#page={page}" if page else base
    return None


def _visual_image_url(source: GuidelineSource, refs: list[GuidelineExcerptReference], excerpt: GuidelineExcerpt) -> str | None:
    configured = _VISUAL_PAGES.get(source.source_code)
    if not configured:
        return None
    stem, pages = configured
    candidates = [
        _page_number(ref.page_reference) for ref in refs
    ]
    candidates.extend([_page_number(excerpt.page_reference, excerpt.section_title)])
    page = next((p for p in candidates if p in pages), None)
    if page is None:
        return None
    filename = f"{stem}_page_{page:03d}.png"
    return STAGING_BASE + quote(filename)


def _audit(
    db: Session,
    *,
    actor: User,
    action: str,
    resource_type: str,
    resource_id: str,
    details: dict[str, Any],
) -> None:
    db.add(AuditLog(
        actor_user_id=actor.id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        metadata_json=details,
    ))


def _authenticate(db: Session, email: str, allowed_roles: set[str]) -> tuple[User, set[str]]:
    normalized = email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized, User.deleted_at.is_(None)))
    if not user or not user.is_active:
        _fail("Active reviewer account was not found.")
    password = getpass.getpass(f"Password for {normalized}: ")
    if not verify_password(password, user.password_hash):
        _fail("Reviewer authentication failed.")
    roles = get_user_roles(db, user.id)
    if not roles.intersection(allowed_roles):
        _fail(f"Insufficient role. Required one of: {', '.join(sorted(allowed_roles))}.")
    return user, roles


def _source_by_code(db: Session, source_code: str) -> GuidelineSource:
    source = db.scalar(select(GuidelineSource).where(GuidelineSource.source_code == source_code))
    if not source:
        _fail(f"Source code not found: {source_code}")
    return source


def _excerpt_refs(db: Session, excerpt_id: str) -> list[GuidelineExcerptReference]:
    return db.scalars(
        select(GuidelineExcerptReference)
        .where(GuidelineExcerptReference.excerpt_id == excerpt_id)
        .order_by(GuidelineExcerptReference.page_reference.asc())
    ).all()


def _excerpt_bundle(db: Session, excerpt: GuidelineExcerpt):
    source = db.get(GuidelineSource, excerpt.guideline_source_id)
    if not source:
        _fail(f"Excerpt {excerpt.id} has no resolvable source.")
    refs = _excerpt_refs(db, excerpt.id)
    return source, refs


def _source_counts(db: Session, source: GuidelineSource) -> dict[str, int]:
    rows = db.execute(
        select(GuidelineExcerpt.review_status, func.count(GuidelineExcerpt.id))
        .where(GuidelineExcerpt.guideline_source_id == source.id)
        .group_by(GuidelineExcerpt.review_status)
    ).all()
    counts = {str(status): int(count) for status, count in rows}
    counts["total"] = sum(counts.values())
    return counts


def _source_verification_flags(db: Session, source: GuidelineSource):
    rights = db.scalar(select(GuidelineSourceRights).where(
        GuidelineSourceRights.guideline_source_id == source.id
    ))
    context = current_deployment_context()
    activities = (
        "text_extraction", "full_text_storage", "embedding",
        "internal_retrieval", "excerpt_display",
    )
    activity_clearance = {
        activity: can_source_activity(source, rights, activity, context)
        for activity in activities
    }
    events = db.scalars(select(AuditLog).where(
        AuditLog.resource_type == "guideline_source",
        AuditLog.resource_id == source.id,
        AuditLog.action.in_(["clinical.source_rights_verified", "clinical.source_url_verified"]),
    ).order_by(AuditLog.created_at.desc())).all()
    rights_verified = bool(
        rights
        and rights.rights_review_status in {"verified_limited", "verified_full"}
        and rights.verified_deployment_context == context
        and any(
            row.action == "clinical.source_rights_verified"
            and (row.metadata_json or {}).get("license_identifier") == rights.license_identifier
            and (row.metadata_json or {}).get("rights_review_status") == rights.rights_review_status
            and (row.metadata_json or {}).get("deployment_context") == rights.verified_deployment_context
            for row in events
        )
    )
    url_ok = any(
        row.action == "clinical.source_url_verified"
        and (row.metadata_json or {}).get("source_url") == source.source_url
        for row in events
    )
    return rights_verified, url_ok, rights, activity_clearance, context


def cmd_sources(args) -> None:
    with SessionLocal() as db:
        sources = db.scalars(select(GuidelineSource).order_by(GuidelineSource.source_code)).all()
        print("SOURCE REVIEW STATUS")
        for source in sources:
            counts = _source_counts(db, source)
            rights_ok, url_ok, rights, activity_clearance, context = _source_verification_flags(db, source)
            rights_status = getattr(rights, "rights_review_status", "no_rights_record")
            verified_context = getattr(rights, "verified_deployment_context", "unknown")
            print(
                f"\n{source.source_code} | clinical_review={source.review_status} "
                f"| rights_review={rights_status} | rights_verified={'yes' if rights_ok else 'no'}"
            )
            print(
                f"  deployment_context={context}; verified_context={verified_context}; "
                f"legacy_reuse_status={source.reuse_permission_status}"
            )
            print(
                "  activity_clearance: "
                + ", ".join(f"{key}={'yes' if value else 'no'}" for key, value in activity_clearance.items())
            )
            print(f"  source_url_verified={'yes' if url_ok else 'no'}")
            print(
                f"  excerpts={counts.get('total', 0)} (pending={counts.get('pending_review', 0)},"
                f" approved={counts.get('approved', 0)}, rejected={counts.get('rejected', 0)})"
            )
            print(f"  Title: {source.title}")
            print(f"  Version: {source.version} | Jurisdiction: {source.jurisdiction}")
            print(f"  URL: {source.source_url or '[missing]'}")
            permission_reference = getattr(rights, "permission_reference", None) or source.permission_reference
            print(f"  Permission reference: {permission_reference or '[missing]'}")


def _query_excerpts(db: Session, args) -> list[GuidelineExcerpt]:
    stmt = select(GuidelineExcerpt).join(
        GuidelineSource, GuidelineSource.id == GuidelineExcerpt.guideline_source_id
    )
    if args.source_code:
        stmt = stmt.where(GuidelineSource.source_code == args.source_code)
    if args.status != "all":
        stmt = stmt.where(GuidelineExcerpt.review_status == args.status)
    if args.language:
        stmt = stmt.where(GuidelineExcerpt.language == args.language)
    if args.query:
        like = f"%{args.query.strip()}%"
        stmt = stmt.where(
            GuidelineExcerpt.excerpt_text.ilike(like)
            | GuidelineExcerpt.section_title.ilike(like)
        )
    stmt = stmt.order_by(GuidelineSource.source_code, GuidelineExcerpt.section_title, GuidelineExcerpt.id)
    rows = db.scalars(stmt).all()
    if args.page is not None:
        rows = [r for r in rows if _page_number(r.page_reference, r.section_title) == args.page]
    return rows[args.offset: args.offset + args.limit]


def cmd_queue(args) -> None:
    with SessionLocal() as db:
        rows = _query_excerpts(db, args)
        print(f"Found {len(rows)} excerpt(s) in the requested window.")
        for row in rows:
            source, refs = _excerpt_bundle(db, row)
            page = _page_number(row.page_reference, row.section_title)
            print("\n" + "=" * 88)
            print(f"ID: {row.id}")
            print(f"Source: {source.source_code} | {source.title}")
            print(f"Status: {row.review_status} | Language: {row.language} | Page: {page or 'unknown'}")
            print(f"Section: {row.section_title or '[untitled]'}")
            print(f"Excerpt: {row.excerpt_text[:1100]}{'…' if len(row.excerpt_text) > 1100 else ''}")
            image_url = _visual_image_url(source, refs, row)
            pdf_url = _pdf_page_url(source, refs, row)
            if image_url:
                print(f"Page image: {image_url}")
            if pdf_url:
                print(f"Source PDF: {pdf_url}")


def _preview_html(excerpt: GuidelineExcerpt, source: GuidelineSource,
                  refs: list[GuidelineExcerptReference]) -> str:
    page = _page_number(excerpt.page_reference, excerpt.section_title)
    pdf_url = _pdf_page_url(source, refs, excerpt)
    image_url = _visual_image_url(source, refs, excerpt)
    citations = "".join(
        f'<li><a href="{html.escape(ref.page_reference, quote=True)}" target="_blank" rel="noopener">'
        f'{html.escape(ref.page_reference)}</a> — {html.escape(ref.section_title or "")}</li>'
        for ref in refs
    ) or "<li>No separate provenance reference row was found.</li>"
    if image_url:
        visual = (
            f'<a href="{html.escape(image_url, quote=True)}" target="_blank" rel="noopener">'
            f'<img src="{html.escape(image_url, quote=True)}" alt="PDF page {page or ""}" /></a>'
        )
    elif pdf_url:
        visual = (
            f'<iframe title="Source PDF page" src="{html.escape(pdf_url, quote=True)}" '
            'loading="lazy"></iframe>'
        )
    else:
        visual = '<p class="missing">No page image or PDF URL is available for this excerpt.</p>'
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>OneHealthNet evidence review — {html.escape(excerpt.id)}</title>
<style>
body{{font:15px/1.55 Segoe UI,Arial,sans-serif;margin:24px;color:#17212b;background:#f5f7fa}}
header,section{{background:white;border:1px solid #d9e0e7;border-radius:10px;padding:18px;margin-bottom:16px}}
.grid{{display:grid;grid-template-columns:minmax(320px,1fr) minmax(360px,1fr);gap:18px}}
img,iframe{{width:100%;height:70vh;object-fit:contain;border:1px solid #cbd5df;background:#eef2f5}}
pre{{white-space:pre-wrap;overflow-wrap:anywhere;font:15px/1.6 Segoe UI,Arial,sans-serif}}
.meta{{color:#526170;font-size:13px}}a{{color:#075ea8;overflow-wrap:anywhere}}.missing{{color:#8a2d2d}}
@media(max-width:850px){{.grid{{grid-template-columns:1fr}}img,iframe{{height:55vh}}}}
</style></head><body>
<header><h1>OneHealthNet — Clinical evidence review</h1>
<p><strong>{html.escape(source.source_code)}</strong> · {html.escape(source.title)}</p>
<p class="meta">Excerpt ID: {html.escape(excerpt.id)} · Status: {html.escape(excerpt.review_status)} · Language: {html.escape(excerpt.language)} · PDF page: {page or 'unknown'}</p>
<p>Version: {html.escape(source.version)} · Issuer: {html.escape(source.issuing_organization)} · Jurisdiction: {html.escape(source.jurisdiction)}</p>
<p>Source URL: <a href="{html.escape(source.source_url or '#', quote=True)}" target="_blank" rel="noopener">{html.escape(source.source_url or '[missing]')}</a></p>
<p>Reuse permission: {html.escape(source.reuse_permission_status)} · Permission reference: {html.escape(source.permission_reference or '[missing]')}</p></header>
<div class="grid"><section><h2>Extracted excerpt</h2><p>{html.escape(excerpt.section_title or '[untitled section]')}</p><pre>{html.escape(excerpt.excerpt_text)}</pre>
<h3>Provenance references</h3><ul>{citations}</ul></section>
<section><h2>Source page evidence</h2>{visual}
<p class="meta">Check wording, tables, units, footnotes, qualifiers, population, and page alignment against the original source. A selected PNG exists only for some flagged pages; otherwise the original PDF is shown.</p>
{f'<p><a href="{html.escape(pdf_url, quote=True)}" target="_blank" rel="noopener">Open original PDF at cited page</a></p>' if pdf_url else ''}</section></div>
</body></html>"""


def _write_preview(excerpt: GuidelineExcerpt, source: GuidelineSource,
                   refs: list[GuidelineExcerptReference], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(_preview_html(excerpt, source, refs), encoding="utf-8")


def cmd_preview(args) -> None:
    with SessionLocal() as db:
        excerpt = db.get(GuidelineExcerpt, args.excerpt_id)
        if not excerpt:
            _fail("Excerpt ID not found.")
        source, refs = _excerpt_bundle(db, excerpt)
        output = Path(args.output).expanduser().resolve()
        _write_preview(excerpt, source, refs, output)
        print(f"Preview written: {output}")
        if args.open:
            webbrowser.open(output.as_uri())


def cmd_export_html(args) -> None:
    with SessionLocal() as db:
        rows = _query_excerpts(db, args)
        cards = []
        for excerpt in rows:
            source, refs = _excerpt_bundle(db, excerpt)
            page = _page_number(excerpt.page_reference, excerpt.section_title)
            pdf_url = _pdf_page_url(source, refs, excerpt)
            image_url = _visual_image_url(source, refs, excerpt)
            visual = (
                f'<a href="{html.escape(image_url, quote=True)}" target="_blank" rel="noopener">'
                f'<img src="{html.escape(image_url, quote=True)}" alt="Page {page or ""}"></a>'
                if image_url else
                (f'<p><a href="{html.escape(pdf_url, quote=True)}" target="_blank" rel="noopener">Open original PDF, page {page or "?"}</a></p>' if pdf_url else '<p>No page URL available.</p>')
            )
            cards.append(f"""<article><h2>{html.escape(source.source_code)} — {html.escape(source.title)}</h2>
<p class="meta">ID: {html.escape(excerpt.id)} · {html.escape(excerpt.review_status)} · Page {page or 'unknown'} · {html.escape(excerpt.language)}</p>
<div class="grid"><section><h3>{html.escape(excerpt.section_title or '[untitled]')}</h3><pre>{html.escape(excerpt.excerpt_text)}</pre>
<p>Permission: {html.escape(source.reuse_permission_status)} / {html.escape(source.permission_reference or '[missing]')}</p>
<p><a href="{html.escape(source.source_url or '#', quote=True)}" target="_blank" rel="noopener">Source URL</a></p></section><section><h3>Visual page check</h3>{visual}</section></div></article>""")
        output = Path(args.output).expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        page_html = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>OneHealthNet review queue</title><style>body{font:15px/1.5 Segoe UI,Arial;margin:24px;background:#f5f7fa;color:#17212b}article{background:white;border:1px solid #d9e0e7;border-radius:10px;padding:18px;margin:0 0 18px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:18px}section{min-width:0}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.5 Segoe UI,Arial}img{max-width:100%;max-height:70vh;object-fit:contain}.meta{color:#526170;font-size:13px}a{color:#075ea8;overflow-wrap:anywhere}@media(max-width:800px){.grid{grid-template-columns:1fr}}</style></head><body><h1>OneHealthNet — read-only review queue</h1><p>Inspect every excerpt against its original source page. This file does not approve content.</p>""" + "\n".join(cards) + "</body></html>"
        output.write_text(page_html, encoding="utf-8")
        print(f"Exported {len(rows)} excerpt(s) to: {output}")
        print("This HTML is read-only. Decisions must be recorded through the authenticated review CLI.")
        if args.open:
            webbrowser.open(output.as_uri())


def _review_source_gate(db: Session, source: GuidelineSource) -> tuple[bool, str]:
    if not source.source_url or not source.source_url.startswith("https://"):
        return False, "A verified HTTPS publisher/source URL is required."

    rights = db.scalar(select(GuidelineSourceRights).where(
        GuidelineSourceRights.guideline_source_id == source.id
    ))
    if rights is None:
        return False, (
            "A modern source-rights record is required. Legacy authorization flags do not record "
            "deployment context or activity-specific permissions."
        )

    context = current_deployment_context()
    if context != rights.verified_deployment_context:
        return False, "The configured deployment context differs from the context recorded in the source-rights review."
    for activity in ("text_extraction", "full_text_storage", "embedding", "internal_retrieval", "excerpt_display"):
        if not can_source_activity(source, rights, activity, context):
            return False, f"Source rights do not clear {activity} for the verified deployment context."

    events = db.scalars(select(AuditLog).where(
        AuditLog.resource_type == "guideline_source",
        AuditLog.resource_id == source.id,
        AuditLog.action.in_(["clinical.source_rights_verified", "clinical.source_url_verified"]),
    ).order_by(AuditLog.created_at.desc())).all()
    permission_ok = (
        rights.rights_review_status in {"verified_limited", "verified_full"}
        and any(
            row.action == "clinical.source_rights_verified"
            and (row.metadata_json or {}).get("license_identifier") == rights.license_identifier
            and (row.metadata_json or {}).get("rights_review_status") == rights.rights_review_status
            and (row.metadata_json or {}).get("deployment_context") == rights.verified_deployment_context
            for row in events
        )
    )
    url_ok = any(
        row.action == "clinical.source_url_verified"
        and (row.metadata_json or {}).get("source_url") == source.source_url
        for row in events
    )
    if not permission_ok:
        return False, "The current source-rights scope has not been recorded through the rights-review workflow."
    if not url_ok:
        return False, "The current source URL has not been verified through Stage 4."
    return True, "Source rights and provenance verification prerequisites passed."


def cmd_set_permission(args) -> None:
    note = _validate_note(args.note)
    with SessionLocal() as db:
        reviewer, _ = _authenticate(db, args.reviewer_email, {"platform_admin", "clinician"})
        source = _source_by_code(db, args.source_code)
        if source.review_status == "approved":
            _fail("Approved source metadata is immutable. Create a new source version to change it.")
        reference = args.permission_reference.strip()
        if _is_placeholder_permission_reference(reference):
            _fail("Provide the real written permission document/reference identifier, not a generic statement.")
        print(f"Source: {source.source_code} — {source.title}")
        print(f"Permission reference to record: {reference}")
        if input("Have you personally checked the written permission and confirmed it covers OneHealthNet's intended commercial/electronic use? Type YES: ") != "YES":
            _fail("Cancelled; no database changes made.")
        old = {"reuse_permission_status": source.reuse_permission_status, "permission_reference": source.permission_reference}
        source.reuse_permission_status = "authorized"
        source.permission_reference = reference[:500]
        _audit(db, actor=reviewer, action="clinical.source_permission_verified", resource_type="guideline_source",
               resource_id=source.id, details={"previous": old, "permission_reference": source.permission_reference, "review_note": note})
        db.commit()
        print(
            f"Recorded the legacy permission reference for {source.source_code}. "
            "This field is retained for audit/history only and does not authorize clinical content processing. "
            "Use app.source_rights_admin to record verified deployment context and activity-specific rights."
        )


def cmd_set_source_url(args) -> None:
    note = _validate_note(args.note)
    url = args.url.strip()
    if not url.startswith("https://") or len(url) > 1000:
        _fail("Source URL must be an HTTPS URL no longer than 1000 characters.")
    with SessionLocal() as db:
        reviewer, _ = _authenticate(db, args.reviewer_email, {"platform_admin", "clinician"})
        source = _source_by_code(db, args.source_code)
        if source.review_status == "approved":
            _fail("Approved source metadata is immutable. Create a new source version to change it.")
        print(f"Source: {source.source_code} — {source.title}")
        print(f"New URL: {url}")
        if input("Have you verified this exact URL is the publisher/official source for the correct edition? Type YES: ") != "YES":
            _fail("Cancelled; no database changes made.")
        previous = source.source_url
        source.source_url = url
        _audit(db, actor=reviewer, action="clinical.source_url_verified", resource_type="guideline_source",
               resource_id=source.id, details={"previous_url": previous, "source_url": url, "review_note": note})
        db.commit()
        print(f"Recorded URL verification for {source.source_code}. This alone does not approve the source.")


def cmd_review_source(args) -> None:
    note = _validate_note(args.note)
    with SessionLocal() as db:
        reviewer, _ = _authenticate(db, args.reviewer_email, {"platform_admin", "clinician"})
        source = _source_by_code(db, args.source_code)
        if args.decision == "approve":
            if source.review_status == "approved":
                _fail("Source is already approved; no change was made.")
            ok, reason = _review_source_gate(db, source)
            if not ok:
                _fail("Source approval blocked: " + reason)
            if not source.title or not source.issuing_organization or not source.version:
                _fail("Source metadata is incomplete; do not approve.")
            phrase = f"APPROVE {source.source_code}"
            if input(f"Confirm source metadata, provenance, edition, official URL and the recorded licence/activity scope. Type '{phrase}': ") != phrase:
                _fail("Cancelled; no database changes made.")
            source.review_status = "approved"
            action = "clinical.source_approved"
        else:
            source.review_status = "rejected"
            action = "clinical.source_rejected"
        source.reviewed_by_user_id = reviewer.id
        _audit(db, actor=reviewer, action=action, resource_type="guideline_source", resource_id=source.id,
               details={"source_code": source.source_code, "decision": args.decision, "review_note": note,
                        "reuse_permission_status": source.reuse_permission_status,
                        "permission_reference": source.permission_reference, "source_url": source.source_url})
        db.commit()
        print(f"Source {source.source_code}: {source.review_status}")


def _record_excerpt_decision(db: Session, reviewer: User, excerpt: GuidelineExcerpt,
                             decision: str, note: str) -> None:
    source = db.get(GuidelineSource, excerpt.guideline_source_id)
    if not source:
        _fail("Excerpt source is missing.")
    if decision == "approve" and source.review_status != "approved":
        _fail("Excerpt approval blocked: source must be approved first.")
    previous = excerpt.review_status
    excerpt.review_status = "approved" if decision == "approve" else "rejected"
    excerpt.reviewed_by_user_id = reviewer.id
    refs = _excerpt_refs(db, excerpt.id)
    _audit(db, actor=reviewer, action=f"clinical.excerpt_{excerpt.review_status}", resource_type="guideline_excerpt",
           resource_id=excerpt.id, details={"source_code": source.source_code, "previous_status": previous,
                                           "decision": decision, "review_note": note,
                                           "references": [r.page_reference for r in refs]})
    db.commit()


def cmd_decide_excerpt(args) -> None:
    note = _validate_note(args.note)
    with SessionLocal() as db:
        reviewer, _ = _authenticate(db, args.reviewer_email, {"clinician"})
        excerpt = db.get(GuidelineExcerpt, args.excerpt_id)
        if not excerpt:
            _fail("Excerpt ID not found.")
        _record_excerpt_decision(db, reviewer, excerpt, args.decision, note)
        print(f"Excerpt {excerpt.id}: {excerpt.review_status}")


def cmd_review_excerpts(args) -> None:
    with SessionLocal() as db:
        reviewer, _ = _authenticate(db, args.reviewer_email, {"clinician"})
        rows = _query_excerpts(db, args)
        if not rows:
            print("No excerpts matched this review queue.")
            return
        print(f"Starting interactive review of {len(rows)} excerpt(s). Each decision is saved individually.")
        preview_dir = Path(args.preview_dir).expanduser().resolve()
        for index, excerpt in enumerate(rows, start=1):
            # Refresh row/source state before each decision in case another reviewer changed it.
            db.refresh(excerpt)
            source, refs = _excerpt_bundle(db, excerpt)
            preview = preview_dir / "current_clinical_excerpt_review.html"
            _write_preview(excerpt, source, refs, preview)
            page = _page_number(excerpt.page_reference, excerpt.section_title)
            print("\n" + "#" * 90)
            print(f"[{index}/{len(rows)}] {source.source_code} | {source.title}")
            print(f"Excerpt: {excerpt.id} | Status: {excerpt.review_status} | Page: {page or 'unknown'}")
            print(excerpt.section_title or "[untitled section]")
            print(excerpt.excerpt_text)
            print(f"Review preview: {preview}")
            if args.open_preview:
                webbrowser.open(preview.as_uri())
            image_url = _visual_image_url(source, refs, excerpt)
            pdf_url = _pdf_page_url(source, refs, excerpt)
            if image_url:
                print(f"Selected page image: {image_url}")
            if pdf_url:
                print(f"Original PDF page: {pdf_url}")
            if excerpt.review_status in {"approved", "rejected"}:
                print("Already decided; leaving unchanged.")
                continue
            if source.review_status != "approved":
                print("NOTE: source is not approved. You may reject this excerpt, but approval is blocked until source rights/metadata are approved.")
            while True:
                decision = input("Decision [a=approve, r=reject, s=skip, q=quit]: ").strip().lower()
                if decision in {"a", "r", "s", "q"}:
                    break
                print("Enter a, r, s, or q.")
            if decision == "q":
                print("Review stopped by reviewer.")
                break
            if decision == "s":
                continue
            if decision == "a" and source.review_status != "approved":
                print("Approval not saved because the source is not approved.")
                continue
            note = _validate_note(input("Review note (minimum 10 characters): "))
            _record_excerpt_decision(db, reviewer, excerpt, "approve" if decision == "a" else "reject", note)
            print(f"Saved: {excerpt.id} -> {excerpt.review_status}")
        print("Interactive excerpt review complete. No bulk approval was performed.")


def _validate_rule_for_approval(db: Session, definition: RecommendationDefinition) -> None:
    if definition.category not in _ALLOWED_CATEGORIES:
        _fail(f"Rule {definition.code} has an unsupported category {definition.category!r}.")
    conditions = definition.rule_conditions or {}
    if not validate_recommendation_rule(conditions):
        _fail(f"Rule {definition.code} has an invalid/empty condition schema according to the active RAG validator.")
    source = db.get(GuidelineSource, definition.guideline_source_id) if definition.guideline_source_id else None
    if not source or source.review_status != "approved":
        _fail(f"Rule {definition.code} requires an approved source.")
    rights = db.scalar(select(GuidelineSourceRights).where(
        GuidelineSourceRights.guideline_source_id == source.id
    ))
    if rights is not None:
        context = current_deployment_context()
        if context != rights.verified_deployment_context:
            _fail(f"Rule {definition.code} source-rights review was verified for a different deployment context.")
        if not can_source_activity(source, rights, "internal_retrieval", context):
            _fail(f"Rule {definition.code} source is not rights-cleared for retrieval.")
        if not can_source_activity(source, rights, "excerpt_display", context):
            _fail(f"Rule {definition.code} source is not rights-cleared for excerpt display.")
    elif source.reuse_permission_status != "authorized" or _is_placeholder_permission_reference(source.permission_reference):
        _fail(f"Rule {definition.code} source has not passed the legacy Stage 4 reuse-permission gate.")
    now = _now()
    effective_from = source.effective_from
    effective_to = source.effective_to
    if effective_from and effective_from.tzinfo is None:
        effective_from = effective_from.replace(tzinfo=timezone.utc)
    if effective_to and effective_to.tzinfo is None:
        effective_to = effective_to.replace(tzinfo=timezone.utc)
    if effective_from and effective_from > now:
        _fail(f"Rule {definition.code} source is not yet effective.")
    if effective_to and effective_to <= now:
        _fail(f"Rule {definition.code} source is past its effective_to date.")
    ids = definition.evidence_excerpt_ids or []
    if (not isinstance(ids, list) or not ids
            or any(not isinstance(item, str) or not item.strip() for item in ids)
            or len(ids) != len(set(ids))):
        _fail(f"Rule {definition.code} must contain unique, non-empty evidence excerpt IDs.")
    rows = db.scalars(select(GuidelineExcerpt).where(GuidelineExcerpt.id.in_(ids))).all()
    by_id = {row.id: row for row in rows}
    if set(ids) != set(by_id):
        _fail(f"Rule {definition.code} references missing evidence excerpts.")
    for excerpt_id in ids:
        row = by_id[excerpt_id]
        if row.guideline_source_id != source.id or row.review_status != "approved":
            _fail(f"Rule {definition.code} contains evidence that is not approved under its exact source: {excerpt_id}")


def _record_rule_decision(db: Session, reviewer: User, definition: RecommendationDefinition,
                          decision: str, note: str) -> None:
    if decision == "approve":
        _validate_rule_for_approval(db, definition)
    previous = definition.approval_status
    definition.approval_status = "approved" if decision == "approve" else "rejected"
    definition.reviewed_by_user_id = reviewer.id
    definition.reviewed_at = _now()
    _audit(db, actor=reviewer, action=f"clinical.rule_{definition.approval_status}", resource_type="recommendation_definition",
           resource_id=definition.id, details={"rule_code": definition.code, "previous_status": previous,
                                              "decision": decision, "review_note": note,
                                              "evidence_excerpt_ids": definition.evidence_excerpt_ids or []})
    db.commit()


def cmd_review_rule(args) -> None:
    note = _validate_note(args.note)
    with SessionLocal() as db:
        reviewer, _ = _authenticate(db, args.reviewer_email, {"clinician"})
        definition = db.scalar(select(RecommendationDefinition).where(RecommendationDefinition.code == args.rule_code))
        if not definition:
            _fail("Recommendation rule code not found.")
        print(json.dumps({
            "code": definition.code,
            "category": definition.category,
            "title_en": definition.title_en,
            "explanation_en": definition.explanation_en,
            "rule_conditions": definition.rule_conditions,
            "safety_notes": definition.safety_notes,
            "guideline_source_id": definition.guideline_source_id,
            "evidence_excerpt_ids": definition.evidence_excerpt_ids,
            "approval_status": definition.approval_status,
        }, ensure_ascii=False, indent=2, default=str))
        _record_rule_decision(db, reviewer, definition, args.decision, note)
        print(f"Rule {definition.code}: {definition.approval_status}")


def cmd_review_rules(args) -> None:
    with SessionLocal() as db:
        reviewer, _ = _authenticate(db, args.reviewer_email, {"clinician"})
        stmt = select(RecommendationDefinition).order_by(RecommendationDefinition.code)
        if args.source_code:
            source = _source_by_code(db, args.source_code)
            stmt = stmt.where(RecommendationDefinition.guideline_source_id == source.id)
        rows = db.scalars(stmt).all()[:args.limit]
        if not rows:
            print("No recommendation rules matched.")
            return
        for index, definition in enumerate(rows, start=1):
            db.refresh(definition)
            print("\n" + "=" * 88)
            print(f"[{index}/{len(rows)}] {definition.code} | {definition.approval_status}")
            print(f"Category: {definition.category}\nTitle: {definition.title_en}\nExplanation: {definition.explanation_en}")
            print("Rule conditions:")
            print(json.dumps(definition.rule_conditions, ensure_ascii=False, indent=2))
            print(f"Safety notes: {definition.safety_notes or '[none]'}")
            print(f"Evidence excerpt IDs: {json.dumps(definition.evidence_excerpt_ids or [])}")
            if definition.approval_status in {"approved", "rejected"}:
                print("Already decided; leaving unchanged.")
                continue
            while True:
                decision = input("Decision [a=approve, r=reject, s=skip, q=quit]: ").strip().lower()
                if decision in {"a", "r", "s", "q"}:
                    break
                print("Enter a, r, s, or q.")
            if decision == "q":
                break
            if decision == "s":
                continue
            note = _validate_note(input("Review note (minimum 10 characters): "))
            try:
                _record_rule_decision(db, reviewer, definition, "approve" if decision == "a" else "reject", note)
                print(f"Saved: {definition.code} -> {definition.approval_status}")
            except SystemExit as exc:
                print(f"Approval blocked: {exc}")
        print("Interactive rule review complete. No bulk approval was performed.")


def cmd_summary(args) -> None:
    with SessionLocal() as db:
        sources = db.scalars(select(GuidelineSource)).all()
        print("STAGE 4 READINESS SUMMARY")
        for source in sources:
            counts = _source_counts(db, source)
            rules = db.scalars(select(RecommendationDefinition).where(
                RecommendationDefinition.guideline_source_id == source.id
            )).all()
            approved_rules = sum(1 for row in rules if row.approval_status == "approved")
            print(f"{source.source_code}: source={source.review_status}; excerpts={counts}; rules={approved_rules}/{len(rules)} approved")
        print("No embeddings are created by this reviewer.")
        print("Patient-facing RAG still requires approved source + exact approved evidence + approved rule.")


def _add_queue_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--source-code")
    parser.add_argument("--status", choices=["pending_review", "approved", "rejected", "all"], default="pending_review")
    parser.add_argument("--query", help="Case-insensitive phrase search in excerpt text/section title")
    parser.add_argument("--page", type=int, help="Filter to a cited PDF page number")
    parser.add_argument("--language")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=20)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Granular OneHealthNet clinical evidence reviewer")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("sources", help="List sources, approval states and excerpt counts")
    sub.add_parser("summary", help="Show source/excerpt/rule readiness")

    queue = sub.add_parser("queue", help="List excerpts with filters")
    _add_queue_args(queue)

    preview = sub.add_parser("preview", help="Generate an HTML visual review page for one excerpt")
    preview.add_argument("--excerpt-id", required=True)
    preview.add_argument("--output", default="clinical_excerpt_review.html")
    preview.add_argument("--open", action="store_true")

    export = sub.add_parser("export-html", help="Export a read-only excerpt review workbook")
    _add_queue_args(export)
    export.add_argument("--output", default="clinical_evidence_review_queue.html")
    export.add_argument("--open", action="store_true")

    permission = sub.add_parser(
        "set-source-permission",
        help="Record a legacy audit reference only; use source_rights_admin for activity-scoped authorization",
    )
    permission.add_argument("--reviewer-email", required=True)
    permission.add_argument("--source-code", required=True)
    permission.add_argument("--permission-reference", required=True)
    permission.add_argument("--note", required=True)

    url = sub.add_parser("set-source-url", help="Record verification of the publisher/source URL")
    url.add_argument("--reviewer-email", required=True)
    url.add_argument("--source-code", required=True)
    url.add_argument("--url", required=True)
    url.add_argument("--note", required=True)

    source_review = sub.add_parser("review-source", help="Approve or reject one source record")
    source_review.add_argument("--reviewer-email", required=True)
    source_review.add_argument("--source-code", required=True)
    source_review.add_argument("--decision", choices=["approve", "reject"], required=True)
    source_review.add_argument("--note", required=True)

    excerpt_review = sub.add_parser("review-excerpt", help="Approve or reject one excerpt by ID")
    excerpt_review.add_argument("--reviewer-email", required=True)
    excerpt_review.add_argument("--excerpt-id", required=True)
    excerpt_review.add_argument("--decision", choices=["approve", "reject"], required=True)
    excerpt_review.add_argument("--note", required=True)

    multi_excerpt = sub.add_parser("review-excerpts", help="Interactive, item-by-item excerpt review")
    multi_excerpt.add_argument("--reviewer-email", required=True)
    _add_queue_args(multi_excerpt)
    multi_excerpt.add_argument("--preview-dir", default="clinical_knowledge/stage4/previews")
    multi_excerpt.add_argument("--open-preview", action="store_true")

    rule_review = sub.add_parser("review-rule", help="Approve or reject one recommendation rule")
    rule_review.add_argument("--reviewer-email", required=True)
    rule_review.add_argument("--rule-code", required=True)
    rule_review.add_argument("--decision", choices=["approve", "reject"], required=True)
    rule_review.add_argument("--note", required=True)

    multi_rule = sub.add_parser("review-rules", help="Interactive, item-by-item recommendation rule review")
    multi_rule.add_argument("--reviewer-email", required=True)
    multi_rule.add_argument("--source-code")
    multi_rule.add_argument("--limit", type=int, default=20)

    sub.add_parser("self-test", help="Check imports and review helper invariants")
    return parser


def _self_test() -> None:
    assert _is_placeholder_permission_reference(None)
    assert _is_placeholder_permission_reference("Owner attestation; exact reference not supplied")
    assert not _is_placeholder_permission_reference("B2G-LIC-2026-014 / letter dated 2026-12-01")
    assert _page_number("https://example.org/file.pdf#page=34") == 34
    assert _page_number("guideline.pdf · PDF page 73 · passage 2") == 73
    assert _page_number("unknown") is None
    # Every configured image page maps to the exact source-stem filename format.
    assert _VISUAL_PAGES["PDF-51B4F1E11211"][0] == "3b573af1983144b4adbeda11611d750f"
    print("Stage 4 reviewer self-test: PASS")


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if hasattr(args, "limit") and (args.limit < 1 or args.limit > 100):
        _fail("--limit must be between 1 and 100.")
    if hasattr(args, "offset") and args.offset < 0:
        _fail("--offset cannot be negative.")
    dispatch = {
        "sources": cmd_sources,
        "summary": cmd_summary,
        "queue": cmd_queue,
        "preview": cmd_preview,
        "export-html": cmd_export_html,
        "set-source-permission": cmd_set_permission,
        "set-source-url": cmd_set_source_url,
        "review-source": cmd_review_source,
        "review-excerpt": cmd_decide_excerpt,
        "review-excerpts": cmd_review_excerpts,
        "review-rule": cmd_review_rule,
        "review-rules": cmd_review_rules,
    }
    if args.command == "self-test":
        _self_test()
        return
    dispatch[args.command](args)


if __name__ == "__main__":
    main()
