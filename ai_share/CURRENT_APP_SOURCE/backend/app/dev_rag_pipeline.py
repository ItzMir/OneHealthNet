"""Local-only development RAG corpus and synthetic evaluation pipeline.

This module is intentionally separate from the patient-facing recommendation
engine. It may index pending excerpts and locally downloaded PDFs for internal
development experiments, but it never writes to OneHealthNet's database,
changes approval/rights states, or exposes results through an API endpoint.

Only synthetic scenarios may be evaluated. Never pass real patient records.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sys
from functools import lru_cache
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

DEFAULT_MODEL = "intfloat/multilingual-e5-small"
DEFAULT_OUTPUT_DIR = "clinical_knowledge/dev_rag"
VALID_RISK_LEVELS = {"Low", "Moderate", "High", "Very High"}
MAX_SCENARIOS = 500
MAX_TOP_K = 20
MAX_CASE_ID_LENGTH = 100
PII_KEYS = {
    "name", "full_name", "first_name", "last_name", "email", "phone",
    "mobile", "address", "street", "national_id", "nid", "passport",
    "patient_id", "user_id", "date_of_birth", "dob", "medical_record_number",
}


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def stable_source_code(value: str) -> str:
    """Create a deterministic, non-authoritative identifier from a filename/title."""
    slug = re.sub(r"[^A-Z0-9]+", "_", str(value).upper()).strip("_")
    slug = slug[:42] or "LOCAL_RESOURCE"
    return f"LOCAL_{slug}_{sha256_text(str(value))[:8].upper()}"


def chunk_page_text(text: str, max_chars: int = 1400, overlap: int = 180) -> list[str]:
    """Chunk one PDF page while retaining page-level provenance."""
    if max_chars < 400 or max_chars > 4000:
        raise ValueError("max_chars must be between 400 and 4000.")
    if overlap < 0 or overlap >= max_chars // 2:
        raise ValueError("overlap must be between 0 and less than half of max_chars.")

    normalised = re.sub(r"[ \t]+", " ", (text or "").replace("\x00", " "))
    normalised = re.sub(r"\n{3,}", "\n\n", normalised).strip()
    if len(normalised) < 40:
        return []

    chunks: list[str] = []
    start = 0
    while start < len(normalised):
        end = min(start + max_chars, len(normalised))
        if end < len(normalised):
            boundaries = [
                normalised.rfind("\n\n", start, end),
                normalised.rfind(". ", start, end),
                normalised.rfind("; ", start, end),
                normalised.rfind("? ", start, end),
                normalised.rfind("! ", start, end),
            ]
            boundary = max(boundaries)
            if boundary > start + max_chars // 2:
                end = boundary + (2 if normalised[boundary:boundary + 2] in {". ", "; ", "? ", "! ", "\n\n"} else 1)
        piece = normalised[start:end].strip()
        if len(piece) >= 40:
            chunks.append(piece)
        if end >= len(normalised):
            break
        start = max(end - overlap, start + 1)
    return chunks


def _json_default(value: Any) -> Any:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if hasattr(value, "item"):
        return value.item()
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable.")


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=_json_default) + "\n",
        encoding="utf-8",
    )


def _read_registry(path: Path | None) -> dict[str, dict[str, Any]]:
    if path is None:
        return {}
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    rows = payload.get("documents", payload) if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        raise ValueError("Registry must be a JSON array or an object with a 'documents' array.")
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        name = str(row.get("file_name") or row.get("filename") or "").strip()
        if name:
            if name in result:
                raise ValueError(f"Duplicate filename in registry: {name}")
            result[name] = row
    return result


def _manifest_document(
    source: dict[str, Any],
    excerpt: dict[str, Any],
    manifest_name: str,
    index: int,
) -> dict[str, Any] | None:
    text = str(
        excerpt.get("excerpt_text")
        or excerpt.get("text")
        or excerpt.get("content")
        or excerpt.get("excerpt")
        or ""
    ).strip()
    if len(text) < 40:
        return None

    source_code = str(source.get("source_code") or stable_source_code(manifest_name))
    title = str(source.get("title") or source.get("source_title") or manifest_name)
    page_reference = str(excerpt.get("page_reference") or "").strip()
    page = excerpt.get("page") or excerpt.get("page_number")
    if not page_reference and page:
        source_url = str(source.get("source_url") or "").strip()
        page_reference = f"{source_url}#page={page}" if source_url else f"localmanifest://{manifest_name}#page={page}"
    if not page_reference:
        page_reference = f"localmanifest://{manifest_name}#excerpt={index + 1}"

    digest = sha256_text(text)
    return {
        "excerpt_id": str(excerpt.get("id") or f"manifest:{digest[:24]}"),
        "source_id": str(excerpt.get("source_id") or "") or None,
        "source_code": source_code,
        "source_title": title,
        "issuing_organization": str(source.get("issuing_organization") or "Not recorded in manifest"),
        "version": str(source.get("version") or "Not recorded in manifest"),
        "jurisdiction": str(source.get("jurisdiction") or "UNKNOWN"),
        "source_url": str(source.get("source_url") or ""),
        "section_title": str(excerpt.get("section_title") or excerpt.get("heading") or ""),
        "page_reference": page_reference,
        "page_references": [page_reference],
        "linked_excerpt_ids": [str(excerpt.get("id") or f"manifest:{digest[:24]}")],
        "language": str(excerpt.get("language") or source.get("language") or "und"),
        "text": text,
        "checksum_sha256": digest,
        "origin_type": "local_manifest",
        "origin_file": Path(manifest_name).name,
        "review_status": str(excerpt.get("review_status") or "pending_review"),
        "source_review_status": str(source.get("review_status") or "pending_review"),
        "metadata_status": "manifest_metadata_not_independently_verified",
        "development_only": True,
    }


def _load_manifests(manifest_dir: Path | None) -> tuple[list[dict[str, Any]], dict[str, int]]:
    docs: list[dict[str, Any]] = []
    stats = {"manifest_files_seen": 0, "manifest_files_used": 0, "manifest_excerpts_loaded": 0,
             "manifest_files_skipped": 0}
    if manifest_dir is None:
        return docs, stats
    if not manifest_dir.is_dir():
        raise FileNotFoundError(f"Manifest directory does not exist: {manifest_dir}")

    for path in sorted(manifest_dir.rglob("*.json")):
        stats["manifest_files_seen"] += 1
        try:
            payload = json.loads(path.read_text(encoding="utf-8-sig"))
            source = payload.get("source") if isinstance(payload, dict) else None
            excerpts = payload.get("excerpts") if isinstance(payload, dict) else None
            if not isinstance(source, dict) or not isinstance(excerpts, list) or not excerpts:
                stats["manifest_files_skipped"] += 1
                continue
            used = 0
            for i, excerpt in enumerate(excerpts):
                if isinstance(excerpt, dict):
                    row = _manifest_document(source, excerpt, path.name, i)
                    if row:
                        docs.append(row)
                        used += 1
            if used:
                stats["manifest_files_used"] += 1
                stats["manifest_excerpts_loaded"] += used
            else:
                stats["manifest_files_skipped"] += 1
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
            stats["manifest_files_skipped"] += 1
    return docs, stats


def _load_database_snapshot() -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Read only clinical-source, excerpt, reference, rule and rights tables."""
    from sqlalchemy import select

    from .db.models import (
        GuidelineExcerpt,
        GuidelineExcerptReference,
        GuidelineSource,
        RecommendationDefinition,
    )
    from .db.rights_models import GuidelineSourceRights
    from .db.session import SessionLocal

    docs: list[dict[str, Any]] = []
    rules: list[dict[str, Any]] = []
    summary: dict[str, Any] = {"database_read": True, "source_count": 0,
                               "excerpt_count": 0, "rule_count": 0,
                               "rights_records": 0, "database_tables_written": False}

    with SessionLocal() as db:
        sources = db.scalars(select(GuidelineSource)).all()
        excerpts = db.scalars(select(GuidelineExcerpt)).all()
        references = db.scalars(select(GuidelineExcerptReference)).all()
        definitions = db.scalars(select(RecommendationDefinition)).all()
        rights_rows = db.scalars(select(GuidelineSourceRights)).all()

        source_by_id = {row.id: row for row in sources}
        rights_by_source = {row.guideline_source_id: row for row in rights_rows}
        refs_by_excerpt: dict[str, list[dict[str, Any]]] = {}
        for ref in references:
            refs_by_excerpt.setdefault(ref.excerpt_id, []).append({
                "page_reference": ref.page_reference,
                "section_title": ref.section_title,
                "language": ref.language,
            })

        for excerpt in excerpts:
            source = source_by_id.get(excerpt.guideline_source_id)
            if source is None:
                continue
            rights = rights_by_source.get(source.id)
            text = str(excerpt.excerpt_text or "").strip()
            if len(text) < 40:
                continue
            docs.append({
                "excerpt_id": str(excerpt.id),
                "source_id": str(source.id),
                "source_code": str(source.source_code),
                "source_title": str(source.title),
                "issuing_organization": str(source.issuing_organization),
                "version": str(source.version),
                "jurisdiction": str(source.jurisdiction),
                "source_url": str(source.source_url or ""),
                "section_title": str(excerpt.section_title or ""),
                "page_reference": str(excerpt.page_reference or ""),
                "page_references": [str(excerpt.page_reference or "")] if excerpt.page_reference else [],
                "linked_excerpt_ids": [str(excerpt.id)],
                "references": refs_by_excerpt.get(excerpt.id, []),
                "language": str(excerpt.language or "und"),
                "text": text,
                "checksum_sha256": str(excerpt.checksum_sha256 or sha256_text(text)),
                "origin_type": "local_database_staging",
                "origin_file": "local-development-database",
                "review_status": str(excerpt.review_status),
                "source_review_status": str(source.review_status),
                "rights_review_status": str(getattr(rights, "rights_review_status", "no_rights_record")),
                "verified_deployment_context": str(getattr(rights, "verified_deployment_context", "unknown")),
                "metadata_status": "registered_database_source",
                "development_only": True,
            })

        for definition in definitions:
            source = source_by_id.get(definition.guideline_source_id) if definition.guideline_source_id else None
            rules.append({
                "rule_id": str(definition.id),
                "code": str(definition.code),
                "category": str(definition.category),
                "title_en": str(definition.title_en),
                "title_bn": definition.title_bn,
                "explanation_en": str(definition.explanation_en),
                "explanation_bn": definition.explanation_bn,
                "safety_notes": definition.safety_notes,
                "approval_status": str(definition.approval_status),
                "content_version": str(definition.content_version),
                "guideline_source_id": str(definition.guideline_source_id or ""),
                "source_code": str(source.source_code) if source else "",
                "source_title": str(source.title) if source else "",
                "evidence_excerpt_ids": list(definition.evidence_excerpt_ids or []),
                "rule_conditions": definition.rule_conditions or {},
            })

        summary.update({
            "source_count": len(sources),
            "excerpt_count": len(docs),
            "rule_count": len(rules),
            "rights_records": len(rights_rows),
        })

    return docs, rules, summary


def _load_pdf_documents(
    pdf_folder: Path | None,
    registry: dict[str, dict[str, Any]],
    max_chars: int,
    overlap: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    docs: list[dict[str, Any]] = []
    stats: dict[str, Any] = {
        "pdf_files_seen": 0, "pdf_files_read": 0, "pdf_pages_seen": 0,
        "pdf_pages_with_text": 0, "pdf_pages_without_text": 0,
        "pdf_excerpts_created": 0, "pdf_errors": [],
    }
    if pdf_folder is None:
        return docs, stats
    if not pdf_folder.is_dir():
        raise FileNotFoundError(f"PDF folder does not exist: {pdf_folder}")
    try:
        import pdfplumber
    except ImportError as exc:
        raise RuntimeError(
            "pdfplumber is required for local PDF indexing. Install requirements-dev-rag.txt."
        ) from exc

    pdf_files = sorted(p for p in pdf_folder.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf")
    stats["pdf_files_seen"] = len(pdf_files)
    for file_path in pdf_files:
        try:
            file_hash = hashlib.sha256()
            with file_path.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    file_hash.update(block)
            checksum = file_hash.hexdigest()
            meta = registry.get(file_path.name, {})
            with pdfplumber.open(str(file_path)) as pdf:
                pdf_meta = pdf.metadata or {}
                title = str(meta.get("title") or meta.get("source_title")
                            or pdf_meta.get("Title") or file_path.stem)
                source_code = str(meta.get("source_code") or stable_source_code(file_path.name + "_" + checksum[:12]))
                source_url = str(meta.get("source_url") or "")
                organization = str(meta.get("issuing_organization") or "Not recorded in local registry")
                version = str(meta.get("version") or "Not recorded in local registry")
                jurisdiction = str(meta.get("jurisdiction") or "UNKNOWN")
                language = str(meta.get("language") or "und")
                created = 0

                for page_number, page in enumerate(pdf.pages, start=1):
                    stats["pdf_pages_seen"] += 1
                    page_text = (page.extract_text(x_tolerance=2, y_tolerance=3) or "").strip()
                    if len(page_text) < 40:
                        stats["pdf_pages_without_text"] += 1
                        continue
                    stats["pdf_pages_with_text"] += 1
                    for chunk_index, piece in enumerate(chunk_page_text(page_text, max_chars, overlap), start=1):
                        text_hash = sha256_text(piece)
                        docs.append({
                            "excerpt_id": f"pdf:{checksum[:16]}:p{page_number}:c{chunk_index}",
                            "source_id": None,
                            "source_code": source_code,
                            "source_title": title,
                            "issuing_organization": organization,
                            "version": version,
                            "jurisdiction": jurisdiction,
                            "source_url": source_url,
                            "section_title": f"PDF page {page_number}",
                            "page_reference": (
                                f"{source_url.split('#', 1)[0]}#page={page_number}"
                                if source_url else f"localfile://{file_path.name}#page={page_number}"
                            ),
                            "page_references": [
                                f"{source_url.split('#', 1)[0]}#page={page_number}"
                                if source_url else f"localfile://{file_path.name}#page={page_number}"
                            ],
                            "linked_excerpt_ids": [f"pdf:{checksum[:16]}:p{page_number}:c{chunk_index}"],
                            "language": language,
                            "text": piece,
                            "checksum_sha256": text_hash,
                            "file_sha256": checksum,
                            "origin_type": "local_pdf",
                            "origin_file": file_path.name,
                            "review_status": "pending_review",
                            "source_review_status": "unreviewed_local_source",
                            "metadata_status": (
                                "registry_metadata_supplied" if meta else "inferred_filename_metadata_unverified"
                            ),
                            "development_only": True,
                        })
                        created += 1
                stats["pdf_files_read"] += 1
                stats["pdf_excerpts_created"] += created
                if created == 0:
                    stats["pdf_errors"].append({
                        "file": file_path.name,
                        "error": "No extractable text. Use an existing OCR/staging manifest when available.",
                    })
        except Exception as exc:  # Corrupt, encrypted or unsupported PDF; continue inventory.
            stats["pdf_errors"].append({
                "file": file_path.name,
                "error": f"{type(exc).__name__}: {exc}"[:600],
            })
    return docs, stats


def _rrf_scores(rankings: list[list[int]], k: int = 60) -> dict[int, float]:
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, index in enumerate(ranking, start=1):
            scores[index] = scores.get(index, 0.0) + 1.0 / (k + rank)
    return scores


@lru_cache(maxsize=2)
def _load_embedding_model(model_name: str):
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(model_name)


def _embed_passages(docs: list[dict[str, Any]], model_name: str, batch_size: int):
    import numpy as np
    model = _load_embedding_model(model_name)
    passages = ["passage: " + str(doc["text"]) for doc in docs]
    vectors = model.encode(
        passages,
        batch_size=batch_size,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )
    vectors = np.asarray(vectors, dtype=np.float32)
    if vectors.ndim != 2 or vectors.shape[0] != len(docs) or not np.isfinite(vectors).all():
        raise RuntimeError("Embedding model returned an invalid matrix.")
    return vectors


def _read_corpus(index_dir: Path) -> tuple[list[dict[str, Any]], Any | None, dict[str, Any]]:
    import numpy as np

    corpus_path = index_dir / "corpus.jsonl"
    metadata_path = index_dir / "index_metadata.json"
    if not corpus_path.is_file() or not metadata_path.is_file():
        raise FileNotFoundError(f"No complete development index at {index_dir}. Run the build command first.")
    docs = []
    with corpus_path.open("r", encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                docs.append(json.loads(line))
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if metadata.get("development_only") is not True or metadata.get("patient_visible") is not False:
        raise RuntimeError("Index metadata is not marked as a development-only, non-patient-visible corpus.")
    vector_path = index_dir / "embeddings.npy"
    vectors = np.load(vector_path, allow_pickle=False) if vector_path.is_file() else None
    if vectors is not None:
        if vectors.ndim != 2 or vectors.shape[0] != len(docs) or not np.isfinite(vectors).all():
            raise RuntimeError("Stored embedding matrix does not match corpus.jsonl.")
        if metadata.get("embedding_dimension") != int(vectors.shape[1]):
            raise RuntimeError("Stored embedding dimension does not match index metadata.")
    return docs, vectors, metadata


def _rank(
    query: str,
    docs: list[dict[str, Any]],
    vectors: Any | None,
    model_name: str | None,
    top_k: int,
    global_indices: list[int] | None = None,
) -> tuple[list[dict[str, Any]], str]:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity

    if not docs:
        return [], "no_candidates"
    if not query.strip():
        return [], "empty_query"
    indices = global_indices if global_indices is not None else list(range(len(docs)))
    if len(indices) != len(docs):
        raise ValueError("global_indices length must match docs length.")

    candidate_texts = [
        " ".join((str(doc.get("section_title") or ""), str(doc.get("text") or "")))
        for doc in docs
    ]
    try:
        vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, max_features=30000)
        matrix = vectorizer.fit_transform(candidate_texts + [query])
        lexical_scores = cosine_similarity(matrix[-1], matrix[:-1]).ravel()
        lexical_order = sorted(range(len(docs)), key=lambda i: float(lexical_scores[i]), reverse=True)
    except ValueError:
        return [], "tfidf_no_match"

    rankings = [lexical_order]
    method = "tfidf_fallback"
    lexical_has_signal = bool((lexical_scores > 0).any())
    dense_used = False

    if vectors is not None and model_name:
        try:
            model = _load_embedding_model(model_name)
            query_vector = model.encode(
                ["query: " + query],
                convert_to_numpy=True,
                normalize_embeddings=True,
            )[0]
            candidate_vectors = vectors[indices]
            if (candidate_vectors.ndim == 2
                    and candidate_vectors.shape[1] == query_vector.shape[0]
                    and np_all_finite(candidate_vectors)
                    and np_all_finite(query_vector)):
                dense_order = sorted(
                    range(len(docs)),
                    key=lambda i: float(candidate_vectors[i] @ query_vector),
                    reverse=True,
                )
                rankings.append(dense_order)
                method = "multilingual_e5_plus_tfidf_rrf"
                dense_used = True
        except Exception:
            # Retrieval remains available through an explicit lexical fallback.
            pass

    if not lexical_has_signal and not dense_used:
        return [], "tfidf_no_match"

    fused = _rrf_scores(rankings)
    ordered = sorted(fused, key=fused.get, reverse=True)[:top_k]
    results: list[dict[str, Any]] = []
    for rank, local_index in enumerate(ordered, start=1):
        row = dict(docs[local_index])
        row["retrieval_rank"] = rank
        row["rrf_score"] = round(float(fused[local_index]), 8)
        row["retrieval_method"] = method
        results.append(row)
    return results, method


def np_all_finite(value: Any) -> bool:
    import numpy as np
    return bool(np.isfinite(value).all())


def _ensure_development_environment() -> None:
    from .core.config import get_settings

    settings = get_settings()
    if settings.is_production:
        raise RuntimeError(
            "The development RAG corpus is disabled when APP_ENV=production. "
            "Use a separate local development checkout and database."
        )
    database_url = str(settings.DATABASE_URL or "")
    if not database_url.startswith("sqlite:///") or database_url.startswith("sqlite:///:memory:"):
        raise RuntimeError(
            "This development tool only reads a local SQLite development database. "
            "It refuses non-SQLite/remote database URLs to avoid touching hosted records."
        )


def build_index(args: argparse.Namespace) -> None:
    _ensure_development_environment()
    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    registry = _read_registry(Path(args.registry).expanduser().resolve() if args.registry else None)
    database_summary: dict[str, Any] = {
        "database_read": False, "source_count": 0, "excerpt_count": 0,
        "rule_count": 0, "rights_records": 0, "database_tables_written": False,
    }
    docs: list[dict[str, Any]] = []
    rules: list[dict[str, Any]] = []

    if not args.no_db:
        db_docs, rules, database_summary = _load_database_snapshot()
        docs.extend(db_docs)

    manifest_docs, manifest_stats = _load_manifests(
        Path(args.manifest_dir).expanduser().resolve() if args.manifest_dir else None
    )
    docs.extend(manifest_docs)

    pdf_docs, pdf_stats = _load_pdf_documents(
        Path(args.pdf_folder).expanduser().resolve() if args.pdf_folder else None,
        registry,
        args.max_chars,
        args.overlap,
    )
    docs.extend(pdf_docs)

    # Deduplicate identical passages within a source while preserving every
    # linked excerpt ID and every page citation needed by pre-existing rules.
    seen: dict[tuple[str, str], int] = {}
    unique_docs: list[dict[str, Any]] = []
    for doc in docs:
        passage = str(doc.get("text") or "").strip()
        if len(passage) < 40:
            continue
        content_hash = str(doc.get("checksum_sha256") or sha256_text(passage))
        key = (str(doc.get("source_code") or ""), content_hash)
        if key not in seen:
            doc = dict(doc)
            linked_ids = list(doc.get("linked_excerpt_ids") or [])
            primary_id = str(doc.get("excerpt_id") or "")
            if primary_id and primary_id not in linked_ids:
                linked_ids.append(primary_id)
            doc["linked_excerpt_ids"] = linked_ids
            page_refs = list(doc.get("page_references") or [])
            primary_ref = str(doc.get("page_reference") or "")
            if primary_ref and primary_ref not in page_refs:
                page_refs.append(primary_ref)
            doc["page_references"] = page_refs
            seen[key] = len(unique_docs)
            unique_docs.append(doc)
        else:
            existing = unique_docs[seen[key]]
            for excerpt_id in (doc.get("linked_excerpt_ids") or [doc.get("excerpt_id")]):
                if excerpt_id and excerpt_id not in existing.setdefault("linked_excerpt_ids", []):
                    existing["linked_excerpt_ids"].append(excerpt_id)
            for page_ref in (doc.get("page_references") or [doc.get("page_reference")]):
                if page_ref and page_ref not in existing.setdefault("page_references", []):
                    existing["page_references"].append(page_ref)
            if not existing.get("references") and doc.get("references"):
                existing["references"] = list(doc["references"])
    docs = unique_docs
    if not docs:
        raise RuntimeError(
            "No clinical passages were indexed. Provide a local database with excerpts, "
            "a valid manifest folder, and/or a PDF folder."
        )

    docs.sort(key=lambda row: (str(row.get("source_code")), str(row.get("page_reference")), str(row.get("excerpt_id"))))
    corpus_path = output_dir / "corpus.jsonl"
    with corpus_path.open("w", encoding="utf-8", newline="\n") as stream:
        for row in docs:
            stream.write(json.dumps(row, ensure_ascii=False, default=_json_default) + "\n")

    # Rule snapshots preserve drafts for simulation; no approval field is changed.
    _write_json(output_dir / "rules.json", rules)

    from .core.config import get_settings
    model_name = args.model_name or get_settings().RAG_EMBEDDING_MODEL or DEFAULT_MODEL
    vectors = None
    embedding_error = None
    if not args.no_e5:
        try:
            vectors = _embed_passages(docs, model_name, args.batch_size)
            import numpy as np
            np.save(output_dir / "embeddings.npy", vectors, allow_pickle=False)
        except ImportError as exc:
            embedding_error = f"{type(exc).__name__}: {exc}"
            if args.require_e5:
                raise RuntimeError(
                    "sentence-transformers/numpy are required. Install requirements-dev-rag.txt."
                ) from exc
        except Exception as exc:
            embedding_error = f"{type(exc).__name__}: {exc}"
            if args.require_e5:
                raise RuntimeError(f"E5 embedding build failed: {embedding_error}") from exc
    else:
        embedding_error = "E5 disabled by --no-e5; index will use TF-IDF fallback."

    if vectors is None:
        stale_vectors = output_dir / "embeddings.npy"
        if stale_vectors.exists():
            stale_vectors.unlink()

    counts = Counter(str(row.get("origin_type")) for row in docs)
    review_counts = Counter(str(row.get("review_status")) for row in docs)
    metadata = {
        "schema_version": 1,
        "development_only": True,
        "patient_visible": False,
        "built_from": {
            "database_snapshot": not args.no_db,
            "manifest_dir": str(Path(args.manifest_dir).expanduser().resolve()) if args.manifest_dir else None,
            "pdf_folder": str(Path(args.pdf_folder).expanduser().resolve()) if args.pdf_folder else None,
        },
        "document_count": len(docs),
        "document_counts_by_origin": dict(counts),
        "document_counts_by_review_status": dict(review_counts),
        "rule_count": len(rules),
        "rule_counts_by_status": dict(Counter(str(row.get("approval_status")) for row in rules)),
        "embedding_enabled": vectors is not None,
        "embedding_model": model_name if vectors is not None else None,
        "embedding_dimension": int(vectors.shape[1]) if vectors is not None else None,
        "embedding_error_or_note": embedding_error,
        "database_summary": database_summary,
        "manifest_summary": manifest_stats,
        "pdf_summary": pdf_stats,
        "rights_and_review_policy": (
            "This isolated development index intentionally includes pending content for internal evaluation. "
            "It does not alter source rights, clinical review, excerpt review or rule approval. "
            "It is not connected to patient-facing APIs."
        ),
        "corpus_sha256": hashlib.sha256(corpus_path.read_bytes()).hexdigest(),
    }
    _write_json(output_dir / "index_metadata.json", metadata)
    _write_json(output_dir / "build_report.json", metadata)

    print("========== OneHealthNet DEVELOPMENT RAG INDEX ==========")
    print(f"Indexed passages: {len(docs)}")
    print(f"Database excerpts: {database_summary.get('excerpt_count', 0)}")
    print(f"Manifest excerpts: {manifest_stats['manifest_excerpts_loaded']}")
    print(f"PDF passages: {pdf_stats['pdf_excerpts_created']}")
    print(f"Rules available for simulation: {len(rules)}")
    print(f"E5 embeddings: {'ENABLED' if vectors is not None else 'DISABLED (TF-IDF only)'}")
    if embedding_error:
        print(f"Embedding note: {embedding_error}")
    print(f"Index directory: {output_dir}")
    print("Patient-visible: NO | Database writes: NO | Approval changes: NO")


def search_index(args: argparse.Namespace) -> None:
    _ensure_development_environment()
    index_dir = Path(args.index_dir).expanduser().resolve()
    docs, vectors, metadata = _read_corpus(index_dir)
    if vectors is None:
        model_name = None
    else:
        model_name = str(metadata.get("embedding_model") or "")
    if args.top_k < 1 or args.top_k > MAX_TOP_K:
        raise ValueError(f"top-k must be between 1 and {MAX_TOP_K}.")
    results, method = _rank(args.query, docs, vectors, model_name, args.top_k)
    payload = {
        "mode": "development_search",
        "development_only": True,
        "patient_visible": False,
        "retrieval_method": method,
        "query": args.query,
        "result_count": len(results),
        "results": results,
        "notice": "Search results are for internal development and are not patient recommendations.",
    }
    if args.output:
        _write_json(Path(args.output).expanduser().resolve(), payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _validate_scenarios(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(payload, dict) or payload.get("synthetic_only") is not True:
        raise ValueError("Scenario file must be an object with synthetic_only: true.")
    cases = payload.get("cases")
    if not isinstance(cases, list) or not cases or len(cases) > MAX_SCENARIOS:
        raise ValueError(f"Scenario file must contain 1..{MAX_SCENARIOS} cases.")
    from .services.patient_context import ALLOWED_CONTEXT_FIELDS

    allowed_case_keys = {
        "case_id", "description", "disease_key", "risk_level",
        "patient_context", "expected_rule_codes",
    }
    checked: list[dict[str, Any]] = []
    for i, case in enumerate(cases):
        if not isinstance(case, dict) or set(case) - allowed_case_keys:
            raise ValueError(f"Case {i + 1} has unsupported fields.")
        case_id = str(case.get("case_id") or "").strip()
        if not case_id or len(case_id) > MAX_CASE_ID_LENGTH:
            raise ValueError(f"Case {i + 1} requires a short case_id.")
        disease_key = str(case.get("disease_key") or "")
        if disease_key not in {"diabetes", "hypertension", "ckd", "dyslipidemia", "cvd", "metabolic_syndrome", "liver_disease"}:
            raise ValueError(f"Case {case_id}: unsupported disease_key.")
        risk_level = str(case.get("risk_level") or "")
        if risk_level not in VALID_RISK_LEVELS:
            raise ValueError(f"Case {case_id}: unsupported risk_level.")
        context = case.get("patient_context")
        if not isinstance(context, dict):
            raise ValueError(f"Case {case_id}: patient_context must be an object.")
        unknown = set(context) - set(ALLOWED_CONTEXT_FIELDS)
        pii = {key for key in context if str(key).lower() in PII_KEYS}
        if unknown or pii:
            raise ValueError(
                f"Case {case_id}: unsupported/identifying context fields are not allowed: "
                + ", ".join(sorted(unknown | pii))
            )
        for key, value in context.items():
            if value is not None and not isinstance(value, (str, bool, int, float)):
                raise ValueError(f"Case {case_id}: context value for {key} must be scalar or null.")
            if isinstance(value, float) and not math.isfinite(value):
                raise ValueError(f"Case {case_id}: non-finite value for {key}.")
        expected = case.get("expected_rule_codes")
        if expected is not None and (
            not isinstance(expected, list)
            or any(not isinstance(code, str) for code in expected)
        ):
            raise ValueError(f"Case {case_id}: expected_rule_codes must be an array of strings.")
        checked.append({
            "case_id": case_id,
            "description": str(case.get("description") or ""),
            "disease_key": disease_key,
            "risk_level": risk_level,
            "patient_context": context,
            "expected_rule_codes": expected,
        })
    return checked


def _load_evidence_linked_rules(path: str | Path) -> list[dict[str, Any]]:
    """Load legacy rule arrays or the executable_rules portion of a v2 bundle.

    The pipeline evaluator intentionally evaluates evidence-linked executable
    rules only. Feature-investigation rules have a different schema and are
    exercised by the feature matcher/simulator pathway.
    """
    rules_path = Path(path).expanduser().resolve()
    if not rules_path.is_file():
        return []
    document = json.loads(rules_path.read_text(encoding="utf-8"))
    if isinstance(document, list):
        rules = document
    elif isinstance(document, dict) and document.get("schema_version") == 2:
        rules = document.get("executable_rules")
    else:
        raise ValueError("rules.json must be a legacy array or a schema_version 2 unified bundle.")
    if not isinstance(rules, list) or any(not isinstance(rule, dict) for rule in rules):
        raise ValueError("rules.json executable_rules must be an array of rule objects.")
    codes = [str(rule.get("code") or "") for rule in rules]
    if any(not code for code in codes) or len(codes) != len(set(codes)):
        raise ValueError("rules.json executable rules contain missing or duplicate rule codes.")
    return rules


def evaluate_scenarios(args: argparse.Namespace) -> None:
    _ensure_development_environment()
    index_dir = Path(args.index_dir).expanduser().resolve()
    docs, vectors, metadata = _read_corpus(index_dir)
    model_name = str(metadata.get("embedding_model") or "") if vectors is not None else None
    rules_path = index_dir / "rules.json"
    rules = _load_evidence_linked_rules(rules_path)
    scenarios = _validate_scenarios(Path(args.scenarios).expanduser().resolve())

    from .diseases_meta import DISEASES
    from .services.recommendation_engine import (
        _evaluate_patient_conditions,
        _match_attribution_rule,
        _verified_measurement_blocks_duplicate,
        validate_recommendation_rule,
    )

    docs_by_excerpt: dict[str, list[int]] = {}
    for idx, doc in enumerate(docs):
        linked_ids = doc.get("linked_excerpt_ids") or [doc.get("excerpt_id")]
        for linked_id in linked_ids:
            if linked_id:
                docs_by_excerpt.setdefault(str(linked_id), []).append(idx)

    case_results: list[dict[str, Any]] = []
    for case in scenarios:
        disease_key = case["disease_key"]
        context = case["patient_context"]
        matched_rules: list[str] = []
        preview_items: list[dict[str, Any]] = []
        blocked_rules: list[dict[str, str]] = []

        for rule in rules:
            status = str(rule.get("approval_status") or "draft")
            if status == "rejected":
                continue
            conditions = rule.get("rule_conditions") or {}
            if not validate_recommendation_rule(conditions):
                blocked_rules.append({"code": str(rule.get("code")), "reason": "invalid_rule_schema"})
                continue
            if disease_key not in conditions.get("disease_keys", []):
                continue
            risk_levels = conditions.get("risk_levels_any", [])
            if risk_levels and case["risk_level"] not in risk_levels:
                continue
            if not _evaluate_patient_conditions(conditions["patient_conditions"], context):
                continue

            attribution_ok, triggers = _match_attribution_rule(
                conditions, disease_key, case["risk_level"], {}
            )
            if not attribution_ok:
                blocked_rules.append({"code": str(rule.get("code")), "reason": "optional_attribution_filter_not_satisfied_by_scenario"})
                continue
            if _verified_measurement_blocks_duplicate(conditions, context):
                blocked_rules.append({"code": str(rule.get("code")), "reason": "duplicate_measurement_guard_suppressed"})
                continue

            rule_code = str(rule.get("code") or "")
            matched_rules.append(rule_code)
            excerpt_ids = rule.get("evidence_excerpt_ids") or []
            source_id = str(rule.get("guideline_source_id") or "")
            candidate_indices: list[int] = []
            for excerpt_id in excerpt_ids:
                for idx in docs_by_excerpt.get(str(excerpt_id), []):
                    doc = docs[idx]
                    if source_id and str(doc.get("source_id") or "") != source_id:
                        continue
                    if str(doc.get("review_status") or "").lower() == "rejected":
                        continue
                    if str(doc.get("source_review_status") or "").lower() == "rejected":
                        continue
                    candidate_indices.append(idx)

            # Exact rule-linked excerpts only: the engine must never invent a
            # new test by searching unrelated passages after a rule match.
            candidate_indices = list(dict.fromkeys(candidate_indices))
            candidates = [docs[idx] for idx in candidate_indices]
            disease_name = str(DISEASES[disease_key].get("name") or disease_key)
            title = str(rule.get("title_en") or "")
            explanation = str(rule.get("explanation_en") or "")
            query = " ".join(part for part in (disease_name, case["risk_level"], title, explanation) if part).strip()
            retrieved, method = _rank(
                query, candidates, vectors, model_name, min(args.top_k, MAX_TOP_K),
                global_indices=candidate_indices,
            )
            if not retrieved:
                blocked_rules.append({"code": rule_code, "reason": "no_exact_linked_evidence_found"})
                continue

            preview_items.append({
                "code": rule_code,
                "category": str(rule.get("category") or "clinician_discussion"),
                "title": title,
                "explanation": explanation,
                "safety_notes": rule.get("safety_notes"),
                "source_code": str(rule.get("source_code") or ""),
                "rule_approval_status": status,
                "development_status": "preview_only",
                "development_only": True,
                "patient_visible": False,
                "not_a_test_order": True,
                "triggering_features": triggers,
                "retrieval_method": method,
                "evidence": [
                    {
                        "excerpt_id": row["excerpt_id"],
                        "linked_excerpt_ids": row.get("linked_excerpt_ids") or [row["excerpt_id"]],
                        "source_id": row.get("source_id"),
                        "source_code": row["source_code"],
                        "source_title": row["source_title"],
                        "issuing_organization": row["issuing_organization"],
                        "version": row["version"],
                        "source_url": row.get("source_url") or "",
                        "page_reference": row["page_reference"],
                        "page_references": row.get("page_references") or [row["page_reference"]],
                        "references": row.get("references") or [],
                        "language": row["language"],
                        "review_status": row.get("review_status"),
                        "source_review_status": row.get("source_review_status"),
                        "metadata_status": row.get("metadata_status"),
                        "retrieval_rank": row["retrieval_rank"],
                        "rrf_score": row["rrf_score"],
                        "excerpt": row["text"],
                    }
                    for row in retrieved
                ],
            })

        returned_codes = sorted(item["code"] for item in preview_items)
        case_result: dict[str, Any] = {
            "case_id": case["case_id"],
            "disease_key": disease_key,
            "risk_level": case["risk_level"],
            "matched_rule_codes": sorted(matched_rules),
            "returned_preview_codes": returned_codes,
            "blocked_rules": blocked_rules,
            "preview_items": preview_items,
            "development_only": True,
            "patient_visible": False,
            "not_a_test_order": True,
        }
        expected = case.get("expected_rule_codes")
        if expected is not None:
            expected_codes = sorted(set(expected))
            case_result["expected_rule_codes"] = expected_codes
            case_result["expected_match_pass"] = returned_codes == expected_codes
        case_results.append(case_result)

    evaluated = sum(1 for row in case_results if "expected_match_pass" in row)
    passed = sum(1 for row in case_results if row.get("expected_match_pass") is True)
    report = {
        "report_type": "synthetic_development_rag_evaluation",
        "synthetic_only": True,
        "development_only": True,
        "patient_visible": False,
        "not_a_test_order": True,
        "index_document_count": len(docs),
        "rule_count": len(rules),
        "scenario_count": len(case_results),
        "cases_with_expected_outputs": evaluated,
        "expected_output_pass_count": passed,
        "expected_output_fail_count": evaluated - passed,
        "cases": case_results,
        "limitations": [
            "This is a software integration benchmark, not evidence of clinical validity.",
            "Draft rules are simulated but are not approved or activated.",
            "Evidence search is restricted to excerpts explicitly linked to each rule.",
            "No real patient data or patient-facing API is used.",
        ],
    }
    report_path = Path(args.report).expanduser().resolve()
    _write_json(report_path, report)
    print("========== SYNTHETIC RAG EVALUATION ==========")
    print(f"Scenarios: {len(case_results)} | rules in snapshot: {len(rules)} | index passages: {len(docs)}")
    print(f"Expected-output checks: {passed}/{evaluated} passed")
    print(f"Report: {report_path}")
    print("Development preview only. No patient-facing suggestions were created.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="OneHealthNet local development RAG corpus; never patient-facing."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser("build", help="Build an isolated index from local DB excerpts, manifests and PDFs.")
    build.add_argument("--pdf-folder", default=None, help="Folder of manually downloaded PDFs; scanned pages require OCR manifests.")
    build.add_argument("--manifest-dir", default=None, help="Folder containing staged JSON manifests.")
    build.add_argument("--registry", default=None, help="Optional JSON document registry keyed by file_name.")
    build.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR)
    build.add_argument("--no-db", action="store_true", help="Do not read the existing OneHealthNet clinical tables.")
    build.add_argument("--no-e5", action="store_true", help="Build a lexical-only index for quick debugging.")
    build.add_argument("--require-e5", action="store_true", help="Fail unless E5 embeddings build successfully.")
    build.add_argument("--model-name", default=None, help="Defaults to the backend RAG_EMBEDDING_MODEL.")
    build.add_argument("--batch-size", type=int, default=32)
    build.add_argument("--max-chars", type=int, default=1400)
    build.add_argument("--overlap", type=int, default=180)
    build.set_defaults(func=build_index)

    search = sub.add_parser("search", help="Search all indexed documents using E5 + TF-IDF RRF when available.")
    search.add_argument("--index-dir", default=DEFAULT_OUTPUT_DIR)
    search.add_argument("--query", required=True)
    search.add_argument("--top-k", type=int, default=8)
    search.add_argument("--output", default=None)
    search.set_defaults(func=search_index)

    evaluate = sub.add_parser("evaluate", help="Simulate draft/approved rules against synthetic cases.")
    evaluate.add_argument("--index-dir", default=DEFAULT_OUTPUT_DIR)
    evaluate.add_argument("--scenarios", required=True)
    evaluate.add_argument("--report", default="clinical_knowledge/dev_rag/evaluation_report.json")
    evaluate.add_argument("--top-k", type=int, default=3)
    evaluate.set_defaults(func=evaluate_scenarios)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if getattr(args, "batch_size", 1) < 1 or getattr(args, "batch_size", 1) > 256:
        parser.error("--batch-size must be between 1 and 256.")
    if getattr(args, "top_k", 1) < 1 or getattr(args, "top_k", 1) > MAX_TOP_K:
        parser.error(f"--top-k must be between 1 and {MAX_TOP_K}.")
    if getattr(args, "require_e5", False) and getattr(args, "no_e5", False):
        parser.error("--require-e5 and --no-e5 cannot be used together.")
    try:
        args.func(args)
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc


if __name__ == "__main__":
    main()
