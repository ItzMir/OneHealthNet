"""Rights-aware, local staging extraction for registered clinical PDF sources.

Unlike the historical v2 tool, this command requires a registered database
source and a rights record that permits text extraction and full-text storage.
It writes only local staging files; it does not import, approve, embed or
activate evidence. Synthetic fixtures should be used for automated tests.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from sqlalchemy import select

from .db.models import GuidelineSource
from .db.rights_models import GuidelineSourceRights
from .db.session import SessionLocal
from .services.source_rights import can_source_activity
from .prepare_clinical_pdf_manifests_v2 import extract_pdf


def main() -> None:
    parser = argparse.ArgumentParser(description="Rights-aware clinical PDF staging; no database writes.")
    parser.add_argument("--pdf-folder", required=True)
    parser.add_argument("--registry", required=True, help="JSON mapping file_name to source_code")
    parser.add_argument("--output-dir", default="clinical_knowledge/pdf_stage3_rights")
    parser.add_argument("--review-dir", default="clinical_knowledge/pdf_stage3_visual_review")
    parser.add_argument("--max-chars", type=int, default=1300)
    parser.add_argument("--overlap", type=int, default=160)
    parser.add_argument("--ocr", action="store_true")
    parser.add_argument("--ocr-language", default="eng")
    parser.add_argument("--ocr-dpi", type=int, default=220)
    parser.add_argument("--min-text-chars", type=int, default=80)
    args = parser.parse_args()

    root = Path(args.pdf_folder).expanduser().resolve()
    if not root.is_dir():
        raise SystemExit(f"PDF folder not found: {root}")
    registry_path = Path(args.registry).expanduser().resolve()
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    documents = registry.get("documents") or []
    if not documents:
        raise SystemExit("Registry must contain a non-empty 'documents' array.")

    pdfs_by_name: dict[str, Path] = {}
    duplicate_names: set[str] = set()
    for path in root.rglob("*.pdf"):
        if path.name in pdfs_by_name:
            duplicate_names.add(path.name)
        else:
            pdfs_by_name[path.name] = path
    if duplicate_names:
        raise SystemExit("Duplicate PDF basenames found; use unique filenames before proceeding: " + ", ".join(sorted(duplicate_names)))

    output_dir = Path(args.output_dir).expanduser().resolve()
    review_dir = Path(args.review_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    review_dir.mkdir(parents=True, exist_ok=True)

    reports: list[dict[str, Any]] = []
    with SessionLocal() as db:
        for index, item in enumerate(documents, start=1):
            file_name = str(item.get("file_name") or "").strip()
            source_code = str(item.get("source_code") or "").strip()
            print(f"\n[{index}/{len(documents)}] {file_name} | {source_code}", flush=True)
            try:
                if not file_name or not source_code:
                    raise ValueError("Each registry document requires file_name and source_code.")
                pdf_path = pdfs_by_name.get(file_name)
                if pdf_path is None:
                    raise FileNotFoundError(f"PDF not found recursively under {root}: {file_name}")
                source = db.scalar(select(GuidelineSource).where(GuidelineSource.source_code == source_code))
                if source is None:
                    raise PermissionError(f"Source {source_code} is not registered in OneHealthNet.")
                rights = db.scalar(select(GuidelineSourceRights).where(
                    GuidelineSourceRights.guideline_source_id == source.id
                ))
                if rights is None:
                    raise PermissionError(f"Source {source_code} has no source-rights record.")
                for activity in ("text_extraction", "full_text_storage"):
                    if not can_source_activity(source, rights, activity):
                        raise PermissionError(
                            f"Rights do not permit {activity}. Rights status={rights.rights_review_status}; "
                            f"context={rights.verified_deployment_context}; record activity '{activity}' after review."
                        )

                metadata = {
                    "source_code": source.source_code,
                    "title": source.title,
                    "issuing_organization": source.issuing_organization,
                    "version": source.version,
                    "jurisdiction": source.jurisdiction,
                    "source_url": source.source_url or "",
                    "language": str(item.get("language") or "en"),
                }
                report = extract_pdf(
                    pdf_path, metadata, output_dir, review_dir,
                    max_chars=args.max_chars, overlap=args.overlap,
                    do_ocr=args.ocr, ocr_language=args.ocr_language,
                    ocr_dpi=args.ocr_dpi, min_text_chars=args.min_text_chars,
                )
                manifest_path = output_dir / f"{source.source_code}.staging.json"
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest["source_rights_snapshot"] = {
                    "rights_record_id": rights.id,
                    "rights_basis": rights.rights_basis,
                    "license_identifier": rights.license_identifier,
                    "license_url": rights.license_url,
                    "rights_review_status": rights.rights_review_status,
                    "verified_deployment_context": rights.verified_deployment_context,
                    "third_party_material_status": rights.third_party_material_status,
                    "extraction_permitted": True,
                    "full_text_storage_permitted": True,
                    "embedding_permitted": can_source_activity(source, rights, "embedding"),
                    "retrieval_permitted": can_source_activity(source, rights, "internal_retrieval"),
                    "excerpt_display_permitted": can_source_activity(source, rights, "excerpt_display"),
                }
                manifest["workflow_status"] = "rights_checked_local_staging_only"
                manifest["database_written"] = False
                manifest["source_approved"] = source.review_status == "approved"
                manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
                report["source_code"] = source.source_code
                report["rights_record_id"] = rights.id
                report["status"] = "staged"
                reports.append(report)
                print(
                    f"STAGED: pages={report['page_count']} | text_pages={report['pages_with_extractable_text']} "
                    f"| OCR_pages={len(report['pages_ocr'])} "
                    f"| visual_review_pages={len(report['pages_needing_visual_review'])} "
                    f"| excerpts={report['excerpt_count']} "
                    f"| embedding_allowed={manifest['source_rights_snapshot']['embedding_permitted']}"
                )
            except Exception as exc:
                row = {
                    "file_name": file_name, "source_code": source_code,
                    "status": "skipped", "error": f"{type(exc).__name__}: {exc}"[:1000],
                }
                reports.append(row)
                print(f"SKIPPED: {row['error']}")

    summary = {
        "pdf_folder": str(root),
        "registry": str(registry_path),
        "document_count": len(documents),
        "staged_count": sum(1 for row in reports if row.get("status") == "staged"),
        "skipped_count": sum(1 for row in reports if row.get("status") == "skipped"),
        "total_pages": sum(int(row.get("page_count", 0)) for row in reports),
        "total_excerpts": sum(int(row.get("excerpt_count", 0)) for row in reports),
        "database_written": False,
        "sources_or_excerpts_approved": False,
        "summary": reports,
    }
    (output_dir / "RIGHTS_AWARE_STAGE3_SUMMARY.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with (output_dir / "RIGHTS_AWARE_STAGE3_SUMMARY.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        fields = ["file_name", "source_code", "status", "page_count", "pages_with_extractable_text", "excerpt_count", "error"]
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(reports)
    print("\n========== RIGHTS-AWARE STAGE 3 COMPLETE ==========")
    print(f"Staged: {summary['staged_count']}/{len(documents)} | Skipped: {summary['skipped_count']}")
    print(f"Output: {output_dir}")
    print("No database writes, approvals, embeddings or patient-facing activations occurred.")


if __name__ == "__main__":
    main()
