"""Local-only candidate PDF corpus tools for OneHealthNet.

This module:
- deduplicates PDF files by SHA-256 without deleting originals;
- merges Stage-2 PDF staging manifests into a separate development index;
- creates E5 passage embeddings compatible with the existing multilingual-e5-small index;
- searches the expanded index and returns exact source/page provenance.

It does not write to the database, approve sources/excerpts/rules, alter the ML model,
or make content patient-visible. Candidate records remain pending/unverified.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return value


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as stream:
        for line_no, raw in enumerate(stream, 1):
            if not raw.strip():
                continue
            try:
                item = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSONL at {path}:{line_no}: {exc}") from exc
            if not isinstance(item, dict):
                raise ValueError(f"JSONL row at {path}:{line_no} is not an object")
            rows.append(item)
    return rows


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def normalize_passage_text(value: str) -> str:
    """Normalize whitespace, Unicode and PDF line-break hyphenation for dedup keys."""
    text = unicodedata.normalize("NFKC", str(value or "")).casefold()
    text = text.replace("\u00ad", "")
    text = re.sub(r"(?<=[a-z])-\s*\n\s*(?=[a-z])", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def is_probable_reference_passage(row: dict[str, Any]) -> bool:
    """Detect obvious bibliography pages without filtering ordinary citation mentions.

    The filter is intentionally conservative. A passage is excluded only when
    its section heading clearly denotes references/bibliography, or when it
    contains several reference-list-shaped lines and no clinical instruction
    language. The original passage remains in corpus.jsonl in all cases.
    """
    section = str(row.get("section_title") or "").strip().casefold()
    heading = re.sub(r"[^a-z ]+", " ", section).strip()
    if re.fullmatch(r"(references?|bibliography|literature cited|works cited|reference list)(\s+\d+)?", heading):
        return True

    text = str(row.get("text") or "")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return False
    reference_line = re.compile(
        r"^(?:\[?\d{1,3}\]?|\d{1,3}[.)])\s+.{25,}|"
        r"^[A-Z][A-Za-z'’.-]+\s+[A-Z].{20,}\b(?:19|20)\d{2}\b.{0,120}(?:doi:|https?://|;|\d{1,3}\s*\()",
        re.IGNORECASE,
    )
    reference_like_count = sum(1 for line in lines if reference_line.search(line))
    doi_count = len(re.findall(r"\bdoi\s*:\s*10\.|https?://doi\.org/10\.", text, re.IGNORECASE))
    clinical_terms = re.search(
        r"\b(we recommend|should be tested|screening|measure|measurement|test for|"
        r"assess|assessment|repeat testing|albuminuria|estimated glomerular|"
        r"fasting glucose|hba1c|creatinine|lipid profile|fibrosis score)\b",
        text,
        re.IGNORECASE,
    )
    return reference_like_count >= 3 and doi_count >= 2 and clinical_terms is None



def is_probable_nonclinical_front_matter(row: dict[str, Any]) -> bool:
    """Identify clearly nonclinical journal front matter by its document label."""
    def norm(value: Any) -> str:
        return re.sub(r"[^a-z0-9 ]+", " ", unicodedata.normalize("NFKC", str(value or "")).casefold()).strip()

    section = norm(row.get("section_title"))
    title = norm(row.get("source_title"))
    filename = norm(Path(str(row.get("origin_file") or "")).stem)
    labels = (
        "table of contents", "editorial board", "masthead", "subscription information",
        "contents jhepat", "jhep at a glance", "from the editor",
    )
    for value in (section, title, filename):
        if any(label.casefold() in value for label in labels):
            return True
    return False

def _source_reference(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "excerpt_id": row.get("excerpt_id"),
        "source_code": row.get("source_code"),
        "source_title": row.get("source_title"),
        "origin_file": row.get("origin_file"),
        "section_title": row.get("section_title"),
        "page_reference": row.get("page_reference"),
        "page_references": row.get("page_references") or (
            [row.get("page_reference")] if row.get("page_reference") else []
        ),
        "origin_type": row.get("origin_type"),
    }


def _group_source_references(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    references: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    for row in rows:
        reference = _source_reference(row)
        signature = (
            reference.get("source_code"), reference.get("origin_file"),
            reference.get("excerpt_id"), reference.get("page_reference"),
        )
        if signature not in seen:
            seen.add(signature)
            references.append(reference)
    return references


def deduplicate_pdfs(source_dir: Path, output_dir: Path, recursive: bool = True, force: bool = False) -> dict[str, Any]:
    source_dir = source_dir.expanduser().resolve()
    output_dir = output_dir.expanduser().resolve()
    if not source_dir.is_dir():
        raise FileNotFoundError(f"PDF folder does not exist: {source_dir}")
    if source_dir == output_dir or source_dir in output_dir.parents or output_dir in source_dir.parents:
        raise ValueError("Input and output folders must be separate and must not contain one another.")
    if output_dir.exists():
        if not force:
            raise FileExistsError(f"Output folder already exists: {output_dir}. Use --force to replace this generated folder.")
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    files = sorted(
        p for p in (source_dir.rglob("*") if recursive else source_dir.glob("*"))
        if p.is_file() and p.suffix.lower() == ".pdf"
    )
    if not files:
        raise FileNotFoundError(f"No PDFs found under {source_dir}")

    by_hash: dict[str, list[Path]] = {}
    for path in files:
        digest = sha256_file(path)
        by_hash.setdefault(digest, []).append(path)

    copied: list[dict[str, Any]] = []
    duplicate_rows: list[dict[str, Any]] = []
    used_names: set[str] = set()
    for digest, paths in sorted(by_hash.items(), key=lambda item: str(item[1][0]).lower()):
        source = paths[0]
        name = source.name
        if name.lower() in used_names:
            name = f"{source.stem}__{digest[:10]}{source.suffix.lower()}"
        used_names.add(name.lower())
        destination = output_dir / name
        shutil.copy2(source, destination)
        copied.append({
            "file_name": name,
            "original_relative_path": str(source.relative_to(source_dir)),
            "sha256": digest,
            "size_bytes": source.stat().st_size,
        })
        if len(paths) > 1:
            duplicate_rows.append({
                "sha256": digest,
                "kept": str(source.relative_to(source_dir)),
                "duplicates": [str(p.relative_to(source_dir)) for p in paths[1:]],
                "duplicate_count": len(paths) - 1,
            })

    report = {
        "source_dir": str(source_dir),
        "unique_pdf_dir": str(output_dir),
        "files_seen": len(files),
        "unique_files": len(copied),
        "exact_duplicate_files_removed_from_working_copy": len(files) - len(copied),
        "duplicate_groups": len(duplicate_rows),
        "copied_files": copied,
        "duplicate_groups_detail": duplicate_rows,
        "originals_deleted": False,
        "database_written": False,
    }
    write_json(output_dir / "PDF_DEDUPLICATION_REPORT.json", report)
    return report


def _candidate_record(
    manifest_path: Path,
    manifest: dict[str, Any],
    excerpt: dict[str, Any],
    manifest_index: int,
    used_ids: set[str],
) -> dict[str, Any]:
    source = manifest.get("source") or {}
    document = manifest.get("document_metadata") or {}
    text = str(excerpt.get("excerpt_text") or "").strip()
    if not text:
        raise ValueError(f"Empty excerpt in {manifest_path} at index {manifest_index}")

    source_code = str(source.get("source_code") or ("PDF-" + str(document.get("file_sha256") or sha256_file(manifest_path))[:12].upper()))
    page_ref = str(excerpt.get("page_reference") or source.get("source_url") or "").strip()
    section = str(excerpt.get("section_title") or "").strip()
    lang = str(excerpt.get("language") or source.get("language") or "und").strip().lower()[:8]
    checksum = sha256_text(text)
    page_number = None
    import re
    match = re.search(r"#page=(\d+)", page_ref, flags=re.IGNORECASE)
    if match:
        page_number = int(match.group(1))
    else:
        match = re.search(r"PDF page\s+(\d+)", section, flags=re.IGNORECASE)
        if match:
            page_number = int(match.group(1))

    base_id = f"candidate:{source_code}:p{page_number or 0}:c{manifest_index + 1}:{checksum[:12]}"
    excerpt_id = base_id
    suffix = 1
    while excerpt_id in used_ids:
        suffix += 1
        excerpt_id = f"{base_id}:{suffix}"
    used_ids.add(excerpt_id)

    metadata_complete = all(
        str(source.get(key) or "").strip()
        and "REVIEW_REQUIRED" not in str(source.get(key)).upper()
        for key in ("title", "issuing_organization", "version", "jurisdiction", "source_url")
    )
    status = "registry_metadata_supplied_unverified" if metadata_complete else "metadata_review_required"

    return {
        "excerpt_id": excerpt_id,
        "source_id": None,
        "source_code": source_code,
        "source_title": str(source.get("title") or manifest_path.name.removesuffix(".staging.json"))[:300],
        "issuing_organization": str(source.get("issuing_organization") or "REVIEW_REQUIRED")[:180],
        "version": str(source.get("version") or "REVIEW_REQUIRED")[:120],
        "jurisdiction": str(source.get("jurisdiction") or "UNKNOWN")[:80],
        "source_url": str(source.get("source_url") or ""),
        "section_title": section[:300],
        "page_reference": page_ref[:1000],
        "page_references": [page_ref] if page_ref else [],
        "linked_excerpt_ids": [excerpt_id],
        "language": lang,
        "text": text,
        "checksum_sha256": checksum,
        "file_sha256": str(document.get("file_sha256") or ""),
        "origin_type": "local_pdf_candidate",
        "origin_file": str(document.get("file_name") or manifest_path.name),
        "review_status": "pending_review",
        "source_review_status": "unreviewed_local_source",
        "rights_review_status": "pending_verification",
        "verified_deployment_context": "unknown",
        "metadata_status": status,
        "development_only": True,
        "patient_visible": False,
        "research_candidate": True,
    }


def build_expanded_index(
    base_dir: Path,
    staging_dir: Path,
    output_dir: Path,
    *,
    model_name: str | None = None,
    batch_size: int = 32,
    force: bool = False,
) -> dict[str, Any]:
    base_dir = base_dir.expanduser().resolve()
    staging_dir = staging_dir.expanduser().resolve()
    output_dir = output_dir.expanduser().resolve()

    if not (base_dir / "corpus.jsonl").is_file():
        raise FileNotFoundError(f"Base corpus.jsonl not found in {base_dir}")
    if not (base_dir / "embeddings.npy").is_file():
        raise FileNotFoundError(f"Base embeddings.npy not found in {base_dir}")
    if not (base_dir / "index_metadata.json").is_file():
        raise FileNotFoundError(f"Base index_metadata.json not found in {base_dir}")
    if not staging_dir.is_dir():
        raise FileNotFoundError(f"Stage-2 manifest folder not found: {staging_dir}")
    if output_dir == base_dir or base_dir in output_dir.parents:
        raise ValueError("Output index must be separate from, and outside, the base index folder.")
    if output_dir.exists():
        if not force:
            raise FileExistsError(f"Output exists: {output_dir}; use --force only for this generated output.")
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    base_rows = load_jsonl(base_dir / "corpus.jsonl")
    base_vectors = np.load(base_dir / "embeddings.npy", allow_pickle=False)
    base_meta = load_json(base_dir / "index_metadata.json")
    if base_meta.get("development_only") is not True or base_meta.get("patient_visible") is not False:
        raise ValueError("Base index is not explicitly marked development_only=true and patient_visible=false.")
    if batch_size < 1 or batch_size > 256:
        raise ValueError("--batch-size must be between 1 and 256.")
    if base_vectors.ndim != 2 or base_vectors.shape[0] != len(base_rows):
        raise ValueError(f"Base corpus/vector row mismatch: {len(base_rows)} rows vs {base_vectors.shape}")
    if base_vectors.dtype != np.float32:
        base_vectors = base_vectors.astype(np.float32)
    if not np.isfinite(base_vectors).all():
        raise ValueError("Base embeddings contain NaN or infinite values.")

    manifests = sorted(p for p in staging_dir.glob("*.staging.json") if p.is_file())
    if not manifests:
        raise FileNotFoundError(f"No *.staging.json manifests found directly in {staging_dir}")

    used_ids = {str(row.get("excerpt_id")) for row in base_rows if row.get("excerpt_id")}
    candidate_rows: list[dict[str, Any]] = []
    for path in manifests:
        manifest = load_json(path)
        if manifest.get("workflow_status") != "staging_only_not_importable":
            raise ValueError(
                f"{path.name} is not an expected Stage-2 staging manifest. "
                "Use app.prepare_clinical_pdf_manifests_v2 for local-only candidate staging."
            )
        excerpts = manifest.get("excerpts") or []
        if not isinstance(excerpts, list):
            raise ValueError(f"Manifest excerpts is not an array: {path}")
        for index, excerpt in enumerate(excerpts):
            if not isinstance(excerpt, dict):
                raise ValueError(f"Invalid excerpt object in {path} index {index}")
            candidate_rows.append(_candidate_record(path, manifest, excerpt, index, used_ids))

    if not candidate_rows:
        raise ValueError("No candidate passages were found in the staging manifests.")

    effective_model = model_name or str(base_meta.get("embedding_model") or "intfloat/multilingual-e5-small")
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise RuntimeError(
            "sentence-transformers is required to embed new PDF candidate passages. "
            "Install the same retrieval dependency already used by the base E5 build."
        ) from exc

    model = SentenceTransformer(effective_model)
    passage_texts = ["passage: " + row["text"] for row in candidate_rows]
    new_vectors = model.encode(
        passage_texts,
        batch_size=batch_size,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=True,
    )
    new_vectors = np.asarray(new_vectors, dtype=np.float32)
    if new_vectors.ndim != 2 or new_vectors.shape[0] != len(candidate_rows):
        raise ValueError(f"Candidate embedding shape mismatch: {new_vectors.shape}")
    if new_vectors.shape[1] != base_vectors.shape[1]:
        raise ValueError(
            f"Embedding dimensions differ: base={base_vectors.shape[1]}, candidates={new_vectors.shape[1]}. "
            "Use the exact model recorded in the base index."
        )
    if not np.isfinite(new_vectors).all():
        raise ValueError("Candidate embeddings contain NaN or infinite values.")

    all_rows = base_rows + candidate_rows
    all_vectors = np.concatenate([base_vectors, new_vectors], axis=0).astype(np.float32, copy=False)

    corpus_path = output_dir / "corpus.jsonl"
    digest = hashlib.sha256()
    with corpus_path.open("wb") as stream:
        for row in all_rows:
            blob = (json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
            stream.write(blob)
            digest.update(blob)

    np.save(output_dir / "embeddings.npy", all_vectors, allow_pickle=False)
    for name in ("rules.json", "scenarios.json"):
        source_path = base_dir / name
        if source_path.is_file():
            shutil.copy2(source_path, output_dir / name)

    origin_counts = Counter(str(row.get("origin_type") or "unknown") for row in all_rows)
    review_counts = Counter(str(row.get("review_status") or "unknown") for row in all_rows)
    metadata = dict(base_meta)
    metadata.update({
        "schema_version": 1,
        "development_only": True,
        "patient_visible": False,
        "research_candidate_index": True,
        "document_count": len(all_rows),
        "document_counts_by_origin": dict(origin_counts),
        "document_counts_by_review_status": dict(review_counts),
        "embedding_enabled": True,
        "embedding_model": effective_model,
        "embedding_dimension": int(all_vectors.shape[1]),
        "base_index_document_count": len(base_rows),
        "pdf_candidate_document_count": len(candidate_rows),
        "pdf_candidate_manifest_count": len(manifests),
        "pdf_candidate_source_status": "pending_review_and_pending_verification",
        "corpus_sha256": digest.hexdigest(),
        "rights_and_review_policy": (
            "Isolated local development research index. New PDF passages are candidates only; "
            "source review, rights review, clinical excerpt review and rule approval remain pending. "
            "No database writes, production API access or patient-visible output."
        ),
    })
    write_json(output_dir / "index_metadata.json", metadata)

    report = {
        "status": "built",
        "development_only": True,
        "patient_visible": False,
        "database_written": False,
        "source_or_excerpt_approval_changed": False,
        "base_index_dir": str(base_dir),
        "staging_dir": str(staging_dir),
        "output_index_dir": str(output_dir),
        "base_passages": len(base_rows),
        "candidate_passages_added": len(candidate_rows),
        "total_passages": len(all_rows),
        "manifest_count": len(manifests),
        "embedding_model": effective_model,
        "embedding_shape": list(all_vectors.shape),
        "embedding_dtype": str(all_vectors.dtype),
        "source_codes": sorted({row["source_code"] for row in candidate_rows}),
        "review_status_counts": dict(Counter(row["review_status"] for row in candidate_rows)),
        "rights_status_counts": dict(Counter(row["rights_review_status"] for row in candidate_rows)),
    }
    write_json(output_dir / "PDF_CANDIDATE_BUILD_REPORT.json", report)
    return report


def search_index(
    index_dir: Path,
    query: str,
    *,
    top_k: int = 10,
    candidate_only: bool = False,
    model_name: str | None = None,
    deduplicate_exact: bool = True,
    exclude_reference_passages: bool = True,
    exclude_front_matter: bool = True,
) -> dict[str, Any]:
    """Search research index while collapsing exact text duplicates at query time.

    No records are deleted or rewritten. Each collapsed result retains all
    source/page provenance in ``source_references``.
    """
    index_dir = index_dir.expanduser().resolve()
    if not query.strip():
        raise ValueError("Search query must not be empty.")
    if not 1 <= top_k <= 100:
        raise ValueError("--top-k must be between 1 and 100.")

    rows = load_jsonl(index_dir / "corpus.jsonl")
    vectors = np.load(index_dir / "embeddings.npy", allow_pickle=False)
    metadata = load_json(index_dir / "index_metadata.json")
    if vectors.ndim != 2 or vectors.shape[0] != len(rows):
        raise ValueError(f"Corpus/vector mismatch: {len(rows)} rows vs {vectors.shape}")
    if vectors.dtype != np.float32:
        vectors = vectors.astype(np.float32)
    if not np.isfinite(vectors).all():
        raise ValueError("Index embeddings contain NaN or infinite values.")
    model_id = model_name or str(metadata.get("embedding_model") or "intfloat/multilingual-e5-small")

    scoped_indices = [
        i for i, row in enumerate(rows)
        if not candidate_only or row.get("origin_type") == "local_pdf_candidate"
    ]
    reference_indices = [
        i for i in scoped_indices if exclude_reference_passages and is_probable_reference_passage(rows[i])
    ]
    reference_set = set(reference_indices)
    front_matter_indices = [
        i for i in scoped_indices
        if i not in reference_set and exclude_front_matter and is_probable_nonclinical_front_matter(rows[i])
    ]
    excluded_set = reference_set | set(front_matter_indices)
    indices = [i for i in scoped_indices if i not in excluded_set]
    if not indices:
        return {
            "mode": "local_development_research_search",
            "query": query, "result_count": 0, "results": [],
            "scoped_passage_count": len(scoped_indices),
            "excluded_reference_passage_count": len(reference_indices),
            "excluded_front_matter_passage_count": len(front_matter_indices),
            "collapsed_duplicate_passage_count": 0,
            "development_only": True, "patient_visible": False,
            "not_a_test_order": True,
            "notice": "No passages remain after the selected scope and conservative reference/front-matter filters.",
        }

    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(model_id)
    query_vector = model.encode(
        ["query: " + query],
        normalize_embeddings=True,
        convert_to_numpy=True,
    )[0]
    query_vector = np.asarray(query_vector, dtype=np.float32)
    if query_vector.shape[0] != vectors.shape[1]:
        raise ValueError("Query embedding dimension does not match the saved index.")
    dense_scores = vectors[indices] @ query_vector

    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    documents = [
        " ".join((str(rows[i].get("source_title") or ""), str(rows[i].get("section_title") or ""), str(rows[i].get("text") or "")))
        for i in indices
    ]
    try:
        vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, max_features=30000)
        matrix = vectorizer.fit_transform(documents + [query])
        lexical_scores = cosine_similarity(matrix[-1], matrix[:-1]).ravel()
    except ValueError:
        lexical_scores = np.zeros(len(indices), dtype=np.float32)

    # Group identical normalized passage text BEFORE rank fusion. Otherwise
    # three copies of one guideline passage can occupy three of the top ranks.
    grouped: dict[str, list[int]] = {}
    group_order: list[str] = []
    for local_pos, row_index in enumerate(indices):
        if deduplicate_exact:
            normalized = normalize_passage_text(str(rows[row_index].get("text") or ""))
            key = sha256_text(normalized) if normalized else f"empty:{row_index}"
        else:
            key = f"row:{row_index}"
        if key not in grouped:
            grouped[key] = []
            group_order.append(key)
        grouped[key].append(local_pos)

    group_dense = {key: max(float(dense_scores[pos]) for pos in positions) for key, positions in grouped.items()}
    group_lexical = {key: max(float(lexical_scores[pos]) for pos in positions) for key, positions in grouped.items()}
    dense_order = sorted(group_order, key=lambda key: group_dense[key], reverse=True)
    lexical_order = sorted(group_order, key=lambda key: group_lexical[key], reverse=True)
    dense_rank = {key: rank for rank, key in enumerate(dense_order, start=1)}
    lexical_rank = {key: rank for rank, key in enumerate(lexical_order, start=1)}
    rrf = {
        key: 1.0 / (60 + dense_rank[key]) + 1.0 / (60 + lexical_rank[key])
        for key in group_order
    }
    ranked_keys = sorted(group_order, key=lambda key: rrf[key], reverse=True)[:top_k]

    results = []
    for rank, key in enumerate(ranked_keys, start=1):
        positions = grouped[key]
        member_rows = [rows[indices[pos]] for pos in positions]
        # Prefer a descriptive document title over an empty/UUID title.
        def title_quality(row: dict[str, Any]) -> tuple[int, int, int]:
            title = str(row.get("source_title") or "").strip()
            looks_placeholder = (not title or title.casefold() in {"untitled", "review_required"}
                                 or bool(re.fullmatch(r"[0-9a-f-]{30,}", title, re.IGNORECASE)))
            return (0 if looks_placeholder else 1, len(title), 1 if row.get("page_reference") else 0)
        representative = max(member_rows, key=title_quality)
        refs = _group_source_references(member_rows)
        unique_sources = {str(ref.get("source_code") or ref.get("origin_file") or "unknown") for ref in refs}
        unique_pages = {
            (str(ref.get("origin_file") or ref.get("source_code") or ""), str(ref.get("page_reference") or ""))
            for ref in refs
        }
        results.append({
            "rank": rank,
            "excerpt_id": representative.get("excerpt_id"),
            "source_code": representative.get("source_code"),
            "source_title": representative.get("source_title"),
            "issuing_organization": representative.get("issuing_organization"),
            "version": representative.get("version"),
            "jurisdiction": representative.get("jurisdiction"),
            "source_url": representative.get("source_url"),
            "section_title": representative.get("section_title"),
            "page_reference": representative.get("page_reference"),
            "language": representative.get("language"),
            "review_status": representative.get("review_status"),
            "source_review_status": representative.get("source_review_status"),
            "rights_review_status": representative.get("rights_review_status"),
            "metadata_status": representative.get("metadata_status"),
            "origin_type": representative.get("origin_type"),
            "origin_file": representative.get("origin_file"),
            "text": representative.get("text"),
            "rrf_score": float(rrf[key]),
            "dense_score": float(group_dense[key]),
            "lexical_score": float(group_lexical[key]),
            "exact_duplicate_count": len(member_rows),
            "duplicate_source_count": len(unique_sources),
            "duplicate_page_count": len(unique_pages),
            "source_references": refs,
            "deduplication_sha256": key if deduplicate_exact else None,
        })

    return {
        "mode": "local_development_research_search",
        "query": query,
        "result_count": len(results),
        "retrieval_method": "multilingual_e5_plus_tfidf_rrf",
        "candidate_only": candidate_only,
        "exact_text_deduplication": deduplicate_exact,
        "reference_passage_filter": "conservative" if exclude_reference_passages else "disabled",
        "front_matter_filter": "conservative" if exclude_front_matter else "disabled",
        "scoped_passage_count": len(scoped_indices),
        "searched_passage_count": len(indices),
        "excluded_reference_passage_count": len(reference_indices),
        "excluded_front_matter_passage_count": len(front_matter_indices),
        "unique_text_group_count": len(grouped),
        "collapsed_duplicate_passage_count": len(indices) - len(grouped),
        "development_only": True,
        "patient_visible": False,
        "not_a_test_order": True,
        "results": results,
        "notice": (
            "Research candidate retrieval only. Exact duplicate passages are collapsed at search time and all source/page references are retained. "
            "Original corpus records are untouched. Similarity does not establish clinical relevance, source approval, reuse permission or a test indication."
        ),
    }


def cmd_deduplicate(args) -> int:
    report = deduplicate_pdfs(
        Path(args.pdf_folder), Path(args.output_dir),
        recursive=not args.no_recursive, force=args.force,
    )
    print(json.dumps({
        "files_seen": report["files_seen"],
        "unique_files": report["unique_files"],
        "exact_duplicate_files_removed_from_working_copy": report["exact_duplicate_files_removed_from_working_copy"],
        "duplicate_groups": report["duplicate_groups"],
        "output_dir": report["unique_pdf_dir"],
        "originals_deleted": False,
    }, ensure_ascii=False, indent=2))
    return 0


def cmd_build(args) -> int:
    report = build_expanded_index(
        Path(args.base_index), Path(args.staging_dir), Path(args.output_dir),
        model_name=args.model, batch_size=args.batch_size, force=args.force,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def cmd_search(args) -> int:
    report = search_index(
        Path(args.index_dir), args.query, top_k=args.top_k,
        candidate_only=args.candidate_only, model_name=args.model,
        deduplicate_exact=not args.keep_exact_duplicates,
        exclude_reference_passages=not args.include_reference_passages,
        exclude_front_matter=not args.include_front_matter,
    )
    if args.output:
        write_json(Path(args.output), report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="OneHealthNet local-only PDF candidate corpus tools; no database writes or approvals."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    dedup = sub.add_parser("deduplicate", help="Copy exact-unique PDFs to a clean flat working folder.")
    dedup.add_argument("--pdf-folder", required=True)
    dedup.add_argument("--output-dir", required=True)
    dedup.add_argument("--no-recursive", action="store_true")
    dedup.add_argument("--force", action="store_true")
    dedup.set_defaults(func=cmd_deduplicate)

    build = sub.add_parser("build", help="Merge Stage-2 candidate passages into a separate E5 index.")
    build.add_argument("--base-index", required=True)
    build.add_argument("--staging-dir", required=True)
    build.add_argument("--output-dir", required=True)
    build.add_argument("--model", default=None)
    build.add_argument("--batch-size", type=int, default=32)
    build.add_argument("--force", action="store_true")
    build.set_defaults(func=cmd_build)

    search = sub.add_parser("search", help="Search the expanded local research index.")
    search.add_argument("--index-dir", required=True)
    search.add_argument("--query", required=True)
    search.add_argument("--top-k", type=int, default=10)
    search.add_argument("--candidate-only", action="store_true")
    search.add_argument("--keep-exact-duplicates", action="store_true", help="Disable search-time exact-text deduplication.")
    search.add_argument("--include-reference-passages", action="store_true", help="Include likely bibliography passages in search results.")
    search.add_argument("--include-front-matter", action="store_true", help="Include obvious journal front-matter pages in search results.")
    search.add_argument("--model", default=None)
    search.add_argument("--output", default=None)
    search.set_defaults(func=cmd_search)

    args = parser.parse_args()
    try:
        return int(args.func(args))
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
