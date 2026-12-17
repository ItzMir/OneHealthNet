"""Import Stage 3 clinical sources/excerpts as non-patient-facing staging records.

- Downloads the seven staging manifests from the confirmed public GitHub folder.
- Verifies each manifest against the PDF SHA-256 from the user's extraction report.
- Requires each source to be registered in the existing rights registry first.
- Requires verified text_extraction and full_text_storage activities for the
  current deployment context before writing excerpt content.
- Does not copy a legacy permission claim from the staging registry.
- Imports excerpts and page-level GuidelineExcerptReference records as pending_review.
- Creates clinician-review-only RecommendationDefinition drafts linked to exact
  excerpt records. No source, excerpt, or rule is approved and no embeddings are run.

This script is designed for the OneHealthNet v6.5 backend schema at Alembic head
f65d9c2a1b70. It does not migrate the database or touch the ML model artifacts.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from sqlalchemy import select

from .db.models import (
    GuidelineExcerpt,
    GuidelineExcerptReference,
    GuidelineSource,
    RecommendationDefinition,
)
from .db.session import SessionLocal
from .db.rights_models import GuidelineSourceRights
from .services.source_rights import can_source_activity, current_deployment_context
from .services.recommendation_engine import _ALLOWED_CATEGORIES, validate_recommendation_rule

GITHUB_RAW_BASE = (
    "https://raw.githubusercontent.com/ItzMir/OneHealthNet/main/"
    "OHN_Stage3_Input_20261215_215047/"
)


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.strip().encode("utf-8")).hexdigest()


def download_manifest(file_name: str, target: Path) -> None:
    url = GITHUB_RAW_BASE + file_name
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "OneHealthNet-Clinical-Staging-Importer/1.0", "Accept": "application/json"},
    )
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                data = response.read()
            parsed = json.loads(data.decode("utf-8"))
            if not isinstance(parsed, dict):
                raise ValueError("Manifest root must be a JSON object.")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            return
        except (urllib.error.URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            last_error = exc
    raise RuntimeError(f"Could not download {url}: {last_error}")


def local_page_to_public_reference(local_ref: str, source_url: str) -> str:
    """Map localpdf://...#page=N into the verified source PDF URL#page=N."""
    match = re.search(r"#page=(\d+)", local_ref or "")
    if match:
        return source_url.split("#", 1)[0] + "#page=" + match.group(1)
    return source_url


def reference_tuple(item: dict[str, Any], source: dict[str, Any]) -> tuple[str, str, str]:
    raw_page_ref = str(item.get("page_reference") or "").strip()
    page_ref = local_page_to_public_reference(raw_page_ref, str(source["source_url"]))
    section = str(item.get("section_title") or "").strip()[:300]
    language = str(item.get("language") or source.get("language") or "en").strip().lower()[:8]
    if not page_ref:
        raise ValueError("Missing page reference.")
    return page_ref[:1000], section, language or "en"


def ensure_reference(db, excerpt_id: str, values: tuple[str, str, str]) -> bool:
    page_ref, section, language = values
    existing = db.scalar(select(GuidelineExcerptReference.id).where(
        GuidelineExcerptReference.excerpt_id == excerpt_id,
        GuidelineExcerptReference.page_reference == page_ref,
        GuidelineExcerptReference.section_title == section,
        GuidelineExcerptReference.language == language,
    ))
    if existing:
        return False
    db.add(GuidelineExcerptReference(
        excerpt_id=excerpt_id,
        page_reference=page_ref,
        section_title=section,
        language=language,
    ))
    return True


def load_and_verify_manifests(registry: dict[str, Any], manifest_dir: Path, download: bool) -> dict[str, dict]:
    manifests: dict[str, dict] = {}
    for source in registry["sources"]:
        file_name = source["staging_manifest"]
        path = manifest_dir / file_name
        if not path.exists():
            if not download:
                raise FileNotFoundError(f"Missing staging manifest: {path}")
            download_manifest(file_name, path)
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest_source = manifest.get("source") or {}
        metadata = manifest.get("document_metadata") or {}
        if manifest_source.get("source_code") != source["source_code"]:
            raise ValueError(f"Source code mismatch in {file_name}.")
        actual_hash = str(metadata.get("file_sha256") or "").lower()
        if actual_hash != str(source["file_sha256"]).lower():
            raise ValueError(
                f"PDF checksum mismatch for {source['source_code']}: "
                f"expected {source['file_sha256']}, manifest reports {actual_hash}."
            )
        excerpts = manifest.get("excerpts") or []
        if not excerpts:
            raise ValueError(f"No excerpts found in {file_name}.")
        manifests[source["source_code"]] = manifest
    return manifests


def main() -> None:
    parser = argparse.ArgumentParser(description="Import Stage 3 clinical sources as pending review.")
    parser.add_argument("--registry", default="clinical_knowledge/stage3/stage3_source_registry.json")
    parser.add_argument("--rules", default="clinical_knowledge/stage3/stage3_rule_drafts.json")
    parser.add_argument("--manifest-dir", default="clinical_knowledge/stage3/manifests")
    parser.add_argument("--output-dir", default="clinical_knowledge/stage3/output")
    parser.add_argument("--download", action="store_true", help="Download absent manifests from the confirmed public GitHub folder.")
    args = parser.parse_args()

    registry_path = Path(args.registry).resolve()
    rules_path = Path(args.rules).resolve()
    manifest_dir = Path(args.manifest_dir).resolve()
    output_dir = Path(args.output_dir).resolve()
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    rule_payload = json.loads(rules_path.read_text(encoding="utf-8"))

    if registry.get("github_repo") != "ItzMir/OneHealthNet":
        raise SystemExit("Unexpected GitHub repository in source registry.")
    if not isinstance(registry.get("sources"), list) or len(registry["sources"]) != 7:
        raise SystemExit("Stage 3 registry must contain exactly seven identified sources.")
    if not isinstance(rule_payload.get("rules"), list) or not rule_payload["rules"]:
        raise SystemExit("Stage 3 rule draft file is empty or malformed.")

    manifests = load_and_verify_manifests(registry, manifest_dir, args.download)
    source_meta = {row["source_code"]: row for row in registry["sources"]}

    source_report: list[dict[str, Any]] = []
    excerpt_report: list[dict[str, Any]] = []
    rule_report: list[dict[str, Any]] = []
    evidence_catalog: list[dict[str, Any]] = []

    with SessionLocal() as db:
        try:
            source_rows: dict[str, GuidelineSource] = {}
            excerpt_ids_by_index: dict[str, list[str]] = {}
            created_source_count = 0
            created_excerpt_count = 0
            reused_excerpt_count = 0
            created_reference_count = 0
            existing_reference_count = 0

            deployment_context = current_deployment_context()
            for code, manifest in manifests.items():
                meta = source_meta[code]
                source = db.scalar(select(GuidelineSource).where(GuidelineSource.source_code == code))
                if source is None:
                    raise RuntimeError(
                        f"Source {code} is not registered. Register and verify its rights scope with "
                        "app.source_rights_admin before importing clinical text."
                    )
                if source.review_status == "approved":
                    raise RuntimeError(
                        f"Source {code} is already clinically approved. Do not mutate approved provenance; "
                        "create a reviewed source version."
                    )

                # The source registry is bibliographic metadata only. It cannot
                # grant rights or overwrite a separately reviewed source record.
                for field, value in (
                    ("title", meta["title"]),
                    ("issuing_organization", meta["issuing_organization"]),
                    ("version", meta["version"]),
                    ("jurisdiction", meta["jurisdiction"]),
                    ("source_url", meta["source_url"]),
                    ("license_note", meta["license_note"]),
                ):
                    if str(getattr(source, field) or "") != str(value or ""):
                        raise RuntimeError(
                            f"Registered source {code} has a different {field}. Reconcile the source record "
                            "or register a new source version; this staging importer will not overwrite it."
                        )

                rights = db.scalar(select(GuidelineSourceRights).where(
                    GuidelineSourceRights.guideline_source_id == source.id
                ))
                for activity in ("text_extraction", "full_text_storage"):
                    if not can_source_activity(source, rights, activity, deployment_context):
                        raise RuntimeError(
                            f"Source {code} is not rights-cleared for {activity} in deployment context "
                            f"'{deployment_context}'. No staging excerpts were written."
                        )

                source_rows[code] = source

                rows = manifest.get("excerpts") or []
                ids_for_indexes: list[str] = []
                new_for_source = 0
                reused_for_source = 0
                ref_for_source = 0
                for index, item in enumerate(rows):
                    text = str(item.get("excerpt_text") or "").strip()
                    if not text:
                        raise ValueError(f"Empty excerpt: {code}[{index}].")
                    checksum = sha256_text(text)
                    ref_values = reference_tuple(item, meta)
                    excerpt = db.scalar(select(GuidelineExcerpt).where(
                        GuidelineExcerpt.guideline_source_id == source.id,
                        GuidelineExcerpt.checksum_sha256 == checksum,
                    ))
                    if excerpt is None:
                        excerpt = GuidelineExcerpt(
                            guideline_source_id=source.id,
                            section_title=ref_values[1] or None,
                            page_reference=ref_values[0],
                            language=ref_values[2],
                            excerpt_text=text,
                            checksum_sha256=checksum,
                            embedding_json=None,
                            embedding_model=None,
                            review_status="pending_review",
                        )
                        db.add(excerpt)
                        db.flush()
                        new_for_source += 1
                        created_excerpt_count += 1
                    else:
                        reused_for_source += 1
                        reused_excerpt_count += 1
                        if excerpt.review_status == "approved":
                            # Approved excerpt provenance is immutable. Do not add
                            # a newly discovered reference to an approved excerpt.
                            existing_ref = db.scalar(select(GuidelineExcerptReference.id).where(
                                GuidelineExcerptReference.excerpt_id == excerpt.id,
                                GuidelineExcerptReference.page_reference == ref_values[0],
                                GuidelineExcerptReference.section_title == ref_values[1],
                                GuidelineExcerptReference.language == ref_values[2],
                            ))
                            if existing_ref is None:
                                raise RuntimeError(
                                    f"Approved excerpt {excerpt.id} is missing source reference; "
                                    "create a new source version instead of mutating approved provenance."
                                )
                    if ensure_reference(db, excerpt.id, ref_values):
                        ref_for_source += 1
                        created_reference_count += 1
                    else:
                        existing_reference_count += 1
                    ids_for_indexes.append(excerpt.id)

                excerpt_ids_by_index[code] = ids_for_indexes
                source_report.append({
                    "source_code": code,
                    "source_id": source.id,
                    "title": source.title,
                    "review_status": source.review_status,
                    "rights_review_status": getattr(rights, "rights_review_status", "no_rights_record"),
                    "verified_deployment_context": getattr(rights, "verified_deployment_context", "unknown"),
                    "manifest_entries": len(rows),
                    "new_excerpts": new_for_source,
                    "reused_excerpts": reused_for_source,
                    "new_references": ref_for_source,
                    "file_sha256": meta["file_sha256"],
                })

            # Create rules as DRAFT only. They may reference only excerpts from the same source.
            for item in rule_payload["rules"]:
                code = str(item.get("code") or "").strip()
                source_code = str(item.get("source_code") or "").strip()
                if source_code not in source_rows:
                    raise ValueError(f"Rule {code} references unknown source {source_code}.")
                category = str(item.get("category") or "").strip()
                if category not in _ALLOWED_CATEGORIES:
                    raise ValueError(f"Unsupported category for rule {code}: {category}")
                rule_conditions = item.get("rule_conditions")
                if not validate_recommendation_rule(rule_conditions):
                    raise ValueError(f"Rule conditions failed v6.5 validation: {code}")
                indexes = item.get("evidence_excerpt_indexes")
                if not isinstance(indexes, list) or not indexes:
                    raise ValueError(f"Rule {code} has no evidence_excerpt_indexes.")
                id_rows = excerpt_ids_by_index[source_code]
                evidence_ids = []
                for idx in indexes:
                    if not isinstance(idx, int) or idx < 0 or idx >= len(id_rows):
                        raise ValueError(f"Invalid evidence index {idx} for rule {code}.")
                    excerpt_id = id_rows[idx]
                    if excerpt_id not in evidence_ids:
                        evidence_ids.append(excerpt_id)
                if not evidence_ids:
                    raise ValueError(f"Rule {code} resolved to no unique excerpt IDs.")
                existing_rule = db.scalar(select(RecommendationDefinition).where(RecommendationDefinition.code == code))
                if existing_rule is not None:
                    # Idempotent reruns leave existing rules untouched.
                    rule_report.append({"code": code, "status": "already_exists_unchanged", "evidence_excerpt_ids": existing_rule.evidence_excerpt_ids or []})
                    continue
                if not item.get("title_en") or not item.get("explanation_en") or not item.get("safety_notes"):
                    raise ValueError(f"Rule {code} must include title, explanation and safety notes.")
                rule = RecommendationDefinition(
                    code=code,
                    category=category,
                    title_en=str(item["title_en"])[:240],
                    title_bn=(str(item["title_bn"])[:240] if item.get("title_bn") else None),
                    explanation_en=str(item["explanation_en"]),
                    explanation_bn=(str(item["explanation_bn"]) if item.get("explanation_bn") else None),
                    rule_conditions=rule_conditions,
                    guideline_source_id=source_rows[source_code].id,
                    evidence_excerpt_ids=evidence_ids,
                    safety_notes=str(item["safety_notes"]),
                    approval_status="draft",
                    content_version=str(item.get("content_version") or "stage3-draft-1")[:40],
                )
                db.add(rule)
                db.flush()
                rule_report.append({"code": code, "status": "created_draft", "source_code": source_code, "evidence_excerpt_ids": evidence_ids})

            # Build an evidence catalogue from every rule link and selected supplementary references.
            for item in rule_payload["rules"]:
                source_code = item["source_code"]
                manifest = manifests[source_code]
                meta = source_meta[source_code]
                for idx in item.get("evidence_excerpt_indexes", []):
                    row = manifest["excerpts"][idx]
                    evidence_catalog.append({
                        "topic": item["code"],
                        "source_code": source_code,
                        "source_title": meta["title"],
                        "excerpt_index_zero_based": idx,
                        "pdf_page_reference": reference_tuple(row, meta)[0],
                        "section_title": row.get("section_title"),
                        "excerpt_text": row.get("excerpt_text"),
                        "use": "draft_rule_evidence; requires human source/excerpt/rule review",
                    })

            db.commit()
        except Exception:
            db.rollback()
            raise

    output_dir.mkdir(parents=True, exist_ok=True)
    report = {
        "status": "staging_import_completed",
        "sources": source_report,
        "source_count": len(source_report),
        "new_sources": created_source_count,
        "new_excerpts": created_excerpt_count,
        "reused_excerpts": reused_excerpt_count,
        "new_provenance_references": created_reference_count,
        "existing_provenance_references": existing_reference_count,
        "rule_drafts": rule_report,
        "rule_draft_count_created": sum(1 for row in rule_report if row["status"] == "created_draft"),
        "database_approvals_performed": False,
        "embeddings_created": False,
        "patient_visible_content_enabled": False,
        "note": (
            "Source registration and verified source-rights records were required before importing excerpt text. "
            "The importer checked text_extraction and full_text_storage for the configured deployment context. "
            "No approvals were performed; all new excerpts remain pending_review and all recommendation rules remain draft. "
            "No embeddings were created and no patient-visible guidance was enabled."
        ),
    }
    (output_dir / "STAGE3_IMPORT_REPORT.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "STAGE3_EVIDENCE_CATALOG.json").write_text(json.dumps(evidence_catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    with (output_dir / "STAGE3_EVIDENCE_CATALOG.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=[
            "topic", "source_code", "source_title", "excerpt_index_zero_based",
            "pdf_page_reference", "section_title", "excerpt_text", "use",
        ])
        writer.writeheader()
        writer.writerows(evidence_catalog)

    print("\n========== ONEHEALTHNET STAGE 3 IMPORT ==========")
    print(f"Sources processed: {len(source_report)}")
    print(f"New sources: {created_source_count}")
    print(f"New excerpts: {created_excerpt_count}; reused excerpts: {reused_excerpt_count}")
    print(f"New page/section references: {created_reference_count}; existing: {existing_reference_count}")
    print(f"Draft rules created: {report['rule_draft_count_created']}")
    print("Approvals: NONE")
    print("Embeddings: NONE")
    print("Patient-visible guidance: DISABLED")
    print(f"Report: {output_dir / 'STAGE3_IMPORT_REPORT.json'}")
    print(f"Evidence catalogue: {output_dir / 'STAGE3_EVIDENCE_CATALOG.csv'}")


if __name__ == "__main__":
    main()
