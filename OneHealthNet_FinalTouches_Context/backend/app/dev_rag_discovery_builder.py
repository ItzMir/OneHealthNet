"""CIDE Stage 1: local-only discovery of investigation mentions in OneHealthNet RAG.

This module builds a research catalogue from the existing exported corpus and
aligned E5 passage embeddings. It DOES NOT create clinical recommendations,
patient-specific suggestions, approved rules, test orders, or production data.
All source/review/rights metadata is preserved verbatim in evidence references.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import time
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

try:
    from app.dev_rag_stage1_evaluator import DevRagIndex, DevRagError
except ImportError as exc:  # pragma: no cover - clear installation diagnostic
    raise RuntimeError(
        "CIDE must run from the OneHealthNet backend directory, where "
        "app.dev_rag_stage1_evaluator is available."
    ) from exc


DISEASE_QUERIES: dict[str, str] = {
    "diabetes": (
        "type 2 diabetes mellitus screening diagnosis glycaemia hyperglycemia "
        "fasting plasma glucose fasting blood glucose HbA1c glycated haemoglobin "
        "oral glucose tolerance test OGTT random plasma glucose diabetes complications"
    ),
    "hypertension": (
        "hypertension high blood pressure initial evaluation baseline investigations "
        "electrolytes serum creatinine estimated GFR urinalysis urine albumin ECG "
        "lipid profile glucose cardiovascular target organ damage"
    ),
    "ckd": (
        "chronic kidney disease CKD screening evaluation eGFR estimated glomerular "
        "filtration rate serum creatinine urine albumin creatinine ratio UACR albuminuria "
        "urinalysis potassium bicarbonate calcium phosphorus kidney function monitoring"
    ),
    "dyslipidemia": (
        "dyslipidaemia dyslipidemia lipid disorder lipid profile total cholesterol "
        "LDL cholesterol HDL cholesterol triglycerides apolipoprotein B lipoprotein(a) "
        "cardiovascular risk assessment monitoring"
    ),
    "cvd": (
        "cardiovascular disease CVD ASCVD atherosclerotic cardiovascular disease "
        "coronary heart disease cardiovascular risk evaluation electrocardiogram ECG "
        "echocardiography troponin natriuretic peptide lipid profile diabetes assessment"
    ),
    "metabolic_syndrome": (
        "metabolic syndrome insulin resistance central obesity waist circumference "
        "fasting glucose triglycerides HDL cholesterol blood pressure diagnostic criteria "
        "metabolic risk assessment"
    ),
    "liver_disease": (
        "metabolic dysfunction associated steatotic liver disease MASLD NAFLD fatty liver "
        "liver fibrosis risk assessment ALT AST GGT platelet count FIB-4 transient "
        "elastography VCTE FibroScan liver ultrasound"
    ),
}

# This is a discovery vocabulary, not a clinical test panel. Each mention is
# extracted only when an alias occurs in a retrieved passage and is presented
# with its original passage provenance for later rule/clinical review.
INVESTIGATION_LEXICON: list[dict[str, Any]] = [
    {"code": "LAB_FASTING_PLASMA_GLUCOSE", "name": "Fasting plasma glucose", "kind": "laboratory_test", "aliases": ["fasting plasma glucose", "fasting blood glucose", "fasting glucose", "FPG"]},
    {"code": "LAB_RANDOM_PLASMA_GLUCOSE", "name": "Random plasma glucose", "kind": "laboratory_test", "aliases": ["random plasma glucose", "random blood glucose", "RPG"]},
    {"code": "LAB_HBA1C", "name": "HbA1c", "kind": "laboratory_test", "aliases": ["HbA1c", "A1c", "glycated haemoglobin", "glycated hemoglobin", "glycosylated haemoglobin", "glycosylated hemoglobin"]},
    {"code": "LAB_OGTT", "name": "Oral glucose tolerance test", "kind": "laboratory_test", "aliases": ["oral glucose tolerance test", "oral glucose tolerance", "OGTT"]},
    {"code": "LAB_SERUM_CREATININE", "name": "Serum creatinine", "kind": "laboratory_test", "aliases": ["serum creatinine", "serum creatinine level", "creatinine"]},
    {"code": "CALC_EGFR", "name": "Estimated glomerular filtration rate", "kind": "calculated_measure", "aliases": ["estimated glomerular filtration rate", "eGFR", "GFR"]},
    {"code": "LAB_UACR", "name": "Urine albumin-to-creatinine ratio", "kind": "laboratory_test", "aliases": ["urine albumin-to-creatinine ratio", "urine albumin creatinine ratio", "albumin creatinine ratio", "UACR", "ACR"]},
    {"code": "LAB_URINE_ALBUMIN", "name": "Urine albumin", "kind": "laboratory_test", "aliases": ["urine albumin", "urinary albumin", "albuminuria", "microalbuminuria"]},
    {"code": "LAB_URINALYSIS", "name": "Urinalysis", "kind": "laboratory_test", "aliases": ["urinalysis", "urine analysis", "urine dipstick", "urine routine examination"]},
    {"code": "LAB_SERUM_ELECTROLYTES", "name": "Serum electrolytes", "kind": "laboratory_panel", "aliases": ["serum electrolytes", "electrolyte panel", "electrolytes"]},
    {"code": "LAB_POTASSIUM", "name": "Serum potassium", "kind": "laboratory_test", "aliases": ["serum potassium", "plasma potassium", "potassium level"]},
    {"code": "LAB_SODIUM", "name": "Serum sodium", "kind": "laboratory_test", "aliases": ["serum sodium", "plasma sodium", "sodium level"]},
    {"code": "LAB_BICARBONATE", "name": "Serum bicarbonate", "kind": "laboratory_test", "aliases": ["serum bicarbonate", "bicarbonate"]},
    {"code": "LAB_CALCIUM", "name": "Serum calcium", "kind": "laboratory_test", "aliases": ["serum calcium", "calcium level"]},
    {"code": "LAB_PHOSPHORUS", "name": "Serum phosphorus", "kind": "laboratory_test", "aliases": ["serum phosphorus", "serum phosphate", "phosphate level"]},
    {"code": "LAB_BUN", "name": "Blood urea nitrogen", "kind": "laboratory_test", "aliases": ["blood urea nitrogen", "blood urea", "BUN"]},
    {"code": "LAB_LIPID_PROFILE", "name": "Lipid profile", "kind": "laboratory_panel", "aliases": ["lipid profile", "lipid panel", "fasting lipid profile", "lipid test"]},
    {"code": "LAB_TOTAL_CHOLESTEROL", "name": "Total cholesterol", "kind": "laboratory_test", "aliases": ["total cholesterol", "serum cholesterol"]},
    {"code": "LAB_LDL", "name": "LDL cholesterol", "kind": "laboratory_test", "aliases": ["LDL cholesterol", "LDL-C", "low density lipoprotein"]},
    {"code": "LAB_HDL", "name": "HDL cholesterol", "kind": "laboratory_test", "aliases": ["HDL cholesterol", "HDL-C", "high density lipoprotein"]},
    {"code": "LAB_TRIGLYCERIDES", "name": "Triglycerides", "kind": "laboratory_test", "aliases": ["triglycerides", "triglyceride", "TG level"]},
    {"code": "LAB_LPA", "name": "Lipoprotein(a)", "kind": "laboratory_test", "aliases": ["lipoprotein(a)", "lipoprotein a", "Lp(a)"]},
    {"code": "LAB_APOB", "name": "Apolipoprotein B", "kind": "laboratory_test", "aliases": ["apolipoprotein B", "ApoB", "apo B"]},
    {"code": "LAB_ALT", "name": "Alanine aminotransferase", "kind": "laboratory_test", "aliases": ["alanine aminotransferase", "ALT"]},
    {"code": "LAB_AST", "name": "Aspartate aminotransferase", "kind": "laboratory_test", "aliases": ["aspartate aminotransferase", "AST"]},
    {"code": "LAB_GGT", "name": "Gamma-glutamyl transferase", "kind": "laboratory_test", "aliases": ["gamma-glutamyl transferase", "gamma glutamyl transferase", "GGT"]},
    {"code": "LAB_BILIRUBIN", "name": "Bilirubin", "kind": "laboratory_test", "aliases": ["total bilirubin", "serum bilirubin", "bilirubin"]},
    {"code": "LAB_PLATELET", "name": "Platelet count", "kind": "laboratory_test", "aliases": ["platelet count", "platelet"]},
    {"code": "LAB_CBC", "name": "Complete blood count", "kind": "laboratory_panel", "aliases": ["complete blood count", "full blood count", "CBC", "FBC"]},
    {"code": "LAB_URIC_ACID", "name": "Uric acid", "kind": "laboratory_test", "aliases": ["uric acid", "serum urate"]},
    {"code": "LAB_TSH", "name": "Thyroid-stimulating hormone", "kind": "laboratory_test", "aliases": ["thyroid-stimulating hormone", "thyroid stimulating hormone", "TSH"]},
    {"code": "LAB_HSCRP", "name": "High-sensitivity C-reactive protein", "kind": "laboratory_test", "aliases": ["high sensitivity C-reactive protein", "high-sensitivity CRP", "hs-CRP", "hsCRP"]},
    {"code": "LAB_TROPONIN", "name": "Troponin", "kind": "specialized_biomarker", "aliases": ["troponin", "high-sensitivity troponin", "hs-troponin"], "caution": "Often associated with acute-care evaluation; the mention alone does not establish a screening indication."},
    {"code": "LAB_BNP", "name": "BNP / NT-proBNP", "kind": "specialized_biomarker", "aliases": ["NT-proBNP", "N-terminal pro b-type natriuretic peptide", "B-type natriuretic peptide", "BNP"], "caution": "Context-specific biomarker; the mention alone does not establish a screening indication."},
    {"code": "PROC_ECG", "name": "Electrocardiogram", "kind": "procedure_or_instrumental_investigation", "aliases": ["electrocardiogram", "ECG", "EKG"]},
    {"code": "PROC_ECHOCARDIOGRAM", "name": "Echocardiography", "kind": "procedure_or_instrumental_investigation", "aliases": ["echocardiography", "echocardiogram", "cardiac ultrasound"]},
    {"code": "PROC_LIVER_ULTRASOUND", "name": "Liver / abdominal ultrasound", "kind": "imaging", "aliases": ["liver ultrasound", "hepatic ultrasound", "abdominal ultrasound", "ultrasonography of the liver"]},
    {"code": "PROC_VCTE", "name": "Vibration-controlled transient elastography", "kind": "imaging_or_elastography", "aliases": ["vibration-controlled transient elastography", "transient elastography", "VCTE", "FibroScan"]},
    {"code": "CALC_FIB4", "name": "FIB-4 index", "kind": "calculated_score", "aliases": ["FIB-4", "FIB4", "fibrosis-4", "fibrosis 4 index"], "caution": "Calculated score using clinical/laboratory inputs; it is not a laboratory assay."},
]


def _normalise_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "").casefold()
    return " ".join(value.split())


def _stable_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _compile_lexicon() -> list[tuple[dict[str, Any], list[tuple[str, re.Pattern[str]]]]]:
    compiled: list[tuple[dict[str, Any], list[tuple[str, re.Pattern[str]]]]] = []
    for item in INVESTIGATION_LEXICON:
        patterns = []
        for alias in sorted(set(item["aliases"]), key=len, reverse=True):
            escaped = re.escape(alias).replace(r"\ ", r"\s+")
            patterns.append((alias, re.compile(rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])", re.IGNORECASE)))
        compiled.append((item, patterns))
    return compiled


_COMPILED_LEXICON = _compile_lexicon()


def _source_reference(row: dict[str, Any]) -> dict[str, Any]:
    """Preserve original source fields; never infer missing provenance."""
    return {
        "excerpt_id": row.get("excerpt_id"),
        "source_id": row.get("source_id"),
        "source_code": row.get("source_code"),
        "source_title": row.get("source_title"),
        "issuing_organization": row.get("issuing_organization"),
        "version": row.get("version"),
        "jurisdiction": row.get("jurisdiction"),
        "source_url": row.get("source_url"),
        "section_title": row.get("section_title"),
        "page_reference": row.get("page_reference"),
        "page_references": row.get("page_references") or ([row.get("page_reference")] if row.get("page_reference") else []),
        "origin_type": row.get("origin_type"),
        "origin_file": row.get("origin_file"),
        "review_status": row.get("review_status"),
        "source_review_status": row.get("source_review_status"),
        "rights_review_status": row.get("rights_review_status"),
        "metadata_status": row.get("metadata_status"),
        "development_only": row.get("development_only") is True,
    }


def _make_passage_groups(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate identical normalized text without losing record provenance.

    Identical text with different excerpt IDs/pages/sources becomes one passage
    group with multiple references. Conflicting text under a repeated excerpt ID
    remains in separate groups and is explicitly marked as an ambiguous ID.
    """
    by_normalized: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    id_to_text_hashes: dict[str, set[str]] = defaultdict(set)
    for row in records:
        raw_text = str(row.get("text") or "")
        normalized = _normalise_text(raw_text)
        if not normalized:
            continue
        group_hash = _stable_hash(normalized)
        excerpt_id = str(row.get("excerpt_id") or "")
        if excerpt_id:
            id_to_text_hashes[excerpt_id].add(group_hash)
        if group_hash not in by_normalized:
            by_normalized[group_hash] = {
                "passage_hash": group_hash,
                "text": raw_text,
                "normalized_text": normalized,
                "references": [],
                "excerpt_ids": [],
            }
            order.append(group_hash)
        group = by_normalized[group_hash]
        ref = _source_reference(row)
        signature = (
            ref.get("excerpt_id"), ref.get("source_code"), ref.get("source_id"),
            ref.get("page_reference"), ref.get("origin_file"),
        )
        if not any((x.get("excerpt_id"), x.get("source_code"), x.get("source_id"),
                    x.get("page_reference"), x.get("origin_file")) == signature for x in group["references"]):
            group["references"].append(ref)
        if excerpt_id and excerpt_id not in group["excerpt_ids"]:
            group["excerpt_ids"].append(excerpt_id)
    ambiguous_ids = {key for key, hashes in id_to_text_hashes.items() if len(hashes) > 1}
    for group in by_normalized.values():
        group["ambiguous_excerpt_ids"] = sorted(set(group["excerpt_ids"]) & ambiguous_ids)
        group["ambiguous_excerpt_id_present"] = bool(group["ambiguous_excerpt_ids"])
        group["source_codes"] = sorted({str(x.get("source_code")) for x in group["references"] if x.get("source_code")})
    return [by_normalized[key] for key in order]


def _extract_mentions(text: str) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for item, patterns in _COMPILED_LEXICON:
        aliases = [alias for alias, pattern in patterns if pattern.search(text)]
        if aliases:
            found[item["code"]] = aliases
    return found


def _snippet(text: str, aliases: list[str], limit: int = 1300) -> str:
    positions: list[int] = []
    folded = text.casefold()
    for alias in aliases:
        pos = folded.find(alias.casefold())
        if pos >= 0:
            positions.append(pos)
    if not positions:
        return text[:limit].strip()
    pos = min(positions)
    start = max(0, pos - 420)
    end = min(len(text), start + limit)
    if start > 0:
        boundary = text.find(" ", start)
        if 0 <= boundary < pos:
            start = boundary + 1
    return text[start:end].strip()


def _build_tfidf(groups: list[dict[str, Any]]):
    try:
        from sklearn.feature_extraction.text import HashingVectorizer
        from sklearn.feature_extraction.text import TfidfTransformer
    except ImportError as exc:
        raise RuntimeError("scikit-learn is required. Install it with the backend virtual environment.") from exc
    texts = [
        " ".join((str(g["text"]), " ".join(str(r.get("section_title") or "") for r in g["references"])))
        for g in groups
    ]
    # HashingVectorizer avoids a costly vocabulary-building pass over the
    # 60+ MB corpus. The fixed feature space is deterministic across runs.
    vectorizer = HashingVectorizer(
        n_features=2 ** 18,
        alternate_sign=False,
        norm=None,
        lowercase=True,
        strip_accents="unicode",
        ngram_range=(1, 2),
        dtype=np.float32,
        token_pattern=r"(?u)\b[\w./+-]{2,}\b",
    )
    counts = vectorizer.transform(texts)
    transformer = TfidfTransformer(sublinear_tf=True, norm="l2")
    matrix = transformer.fit_transform(counts)
    return vectorizer, transformer, matrix


def _make_group_embeddings(index: DevRagIndex, groups: list[dict[str, Any]]) -> np.ndarray:
    """Mean-pool existing passage vectors for duplicate text groups."""
    # Recover all original row indices by hashing their normalized passage text.
    row_map: dict[str, list[int]] = defaultdict(list)
    for i, row in enumerate(index.records):
        row_map[_stable_hash(_normalise_text(str(row.get("text") or "")))].append(i)
    result = np.zeros((len(groups), index.embeddings.shape[1]), dtype=np.float32)
    for i, group in enumerate(groups):
        members = row_map[group["passage_hash"]]
        vectors = np.asarray(index.embeddings[members], dtype=np.float32)
        mean = vectors.mean(axis=0)
        norm = float(np.linalg.norm(mean))
        if norm > 0 and np.isfinite(norm):
            result[i] = mean / norm
    return result


def _load_optional_query_model(model_name: str):
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        return None
    try:
        # Never initiate a network download as a side effect of catalogue build.
        return SentenceTransformer(model_name, local_files_only=True)
    except TypeError:
        # Older versions may not expose local_files_only; do not risk a download.
        return None
    except Exception:
        return None


def _rank_groups(
    query: str,
    groups: list[dict[str, Any]],
    vectorizer: Any,
    tfidf_transformer: Any,
    tfidf_matrix: Any,
    *,
    retrieval: str,
    query_model: Any | None,
    group_embeddings: np.ndarray | None,
    top_n: int,
) -> list[tuple[int, int, float]]:
    q_counts = vectorizer.transform([query])
    q_matrix = tfidf_transformer.transform(q_counts)
    lexical_scores = np.asarray((tfidf_matrix @ q_matrix.T).toarray()).ravel()
    lexical_order = np.argsort(-lexical_scores, kind="stable")
    dense_scores: np.ndarray | None = None
    if retrieval in {"auto", "hybrid"} and query_model is not None and group_embeddings is not None:
        try:
            qvec = query_model.encode(
                ["query: " + query], normalize_embeddings=True,
                convert_to_numpy=True,
            )[0].astype(np.float32, copy=False)
            if qvec.ndim == 1 and qvec.shape[0] == group_embeddings.shape[1] and np.isfinite(qvec).all():
                dense_scores = group_embeddings @ qvec
        except Exception:
            dense_scores = None
    if retrieval == "hybrid" and dense_scores is None:
        raise RuntimeError("Hybrid retrieval requested, but the cached E5 query encoder is unavailable.")
    if dense_scores is None:
        selected = lexical_order[:top_n]
        return [(int(i), rank + 1, float(lexical_scores[i])) for rank, i in enumerate(selected) if lexical_scores[i] > 0]

    dense_order = np.argsort(-dense_scores, kind="stable")
    fused: dict[int, float] = defaultdict(float)
    for order in (lexical_order, dense_order):
        for rank, i in enumerate(order, start=1):
            fused[int(i)] += 1.0 / (60.0 + rank)
    ranked = sorted(fused.items(), key=lambda x: (-x[1], x[0]))[:top_n]
    return [(i, rank + 1, float(fused_score)) for rank, (i, fused_score) in enumerate(ranked)]


def _source_quality(refs: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "references": len(refs),
        "missing_source_id": sum(1 for x in refs if x.get("source_id") in (None, "")),
        "unknown_jurisdiction": sum(1 for x in refs if str(x.get("jurisdiction") or "UNKNOWN").upper() in {"UNKNOWN", ""}),
        "unreviewed_source": sum(1 for x in refs if x.get("source_review_status") not in {"approved", "reviewed"}),
        "pending_or_unreviewed_excerpt": sum(1 for x in refs if x.get("review_status") != "approved"),
        "rights_pending_or_missing": sum(1 for x in refs if x.get("rights_review_status") not in {"verified_limited", "verified_authorized", "authorized", "approved"}),
        "unverified_metadata": sum(1 for x in refs if str(x.get("metadata_status") or "").startswith(("inferred_", "unknown", "unverified"))),
    }


def build_catalogue(
    *, index_dir: str | Path, output_dir: str | Path,
    retrieval: str = "auto", top_passages: int = 400,
    max_evidence_per_candidate: int = 6,
) -> dict[str, Any]:
    if retrieval not in {"auto", "tfidf", "hybrid"}:
        raise ValueError("retrieval must be one of: auto, tfidf, hybrid")
    if not 50 <= top_passages <= 10_000:
        raise ValueError("top_passages must be between 50 and 10000")
    if not 1 <= max_evidence_per_candidate <= 20:
        raise ValueError("max_evidence_per_candidate must be between 1 and 20")

    started = time.perf_counter()
    print("[CIDE] Validating corpus, metadata and embedding alignment...", flush=True)
    index = DevRagIndex.load(index_dir)
    print(f"[CIDE] Loaded {len(index.records):,} passages in {time.perf_counter() - started:.1f}s.", flush=True)
    stage_started = time.perf_counter()
    groups = _make_passage_groups(index.records)
    print(f"[CIDE] Grouped {len(index.records):,} records into {len(groups):,} unique passages in {time.perf_counter() - stage_started:.1f}s.", flush=True)
    if not groups:
        raise RuntimeError("The index contains no non-empty passage groups.")
    stage_started = time.perf_counter()
    vectorizer, tfidf_transformer, tfidf_matrix = _build_tfidf(groups)
    print(f"[CIDE] Built lexical index ({tfidf_matrix.shape[0]:,} passages) in {time.perf_counter() - stage_started:.1f}s.", flush=True)
    model_name = str(index.metadata.get("embedding_model") or "")
    query_model = _load_optional_query_model(model_name) if retrieval in {"auto", "hybrid"} else None
    if retrieval == "hybrid" and query_model is None:
        raise RuntimeError("Hybrid retrieval requires the configured E5 sentence-transformers model cached locally.")
    group_embeddings = _make_group_embeddings(index, groups) if query_model is not None else None
    effective_retrieval = "e5_plus_tfidf_rrf" if query_model is not None else "tfidf_fallback"

    all_refs = [_source_reference(row) for row in index.records]
    disease_results: dict[str, Any] = {}
    total_candidate_links = 0
    for disease_number, (disease_key, query) in enumerate(DISEASE_QUERIES.items(), start=1):
        stage_started = time.perf_counter()
        ranked = _rank_groups(
            query, groups, vectorizer, tfidf_transformer, tfidf_matrix,
            retrieval=retrieval, query_model=query_model,
            group_embeddings=group_embeddings, top_n=top_passages,
        )
        aggregated: dict[str, dict[str, Any]] = {}
        for group_index, rank, score in ranked:
            group = groups[group_index]
            mentions = _extract_mentions(group["text"])
            if not mentions:
                continue
            for code, aliases in mentions.items():
                entry = aggregated.get(code)
                if entry is None:
                    lex_item = next(x for x in INVESTIGATION_LEXICON if x["code"] == code)
                    entry = {
                        "code": code,
                        "name": lex_item["name"],
                        "kind": lex_item["kind"],
                        "aliases_seen": set(),
                        "passage_group_hashes": set(),
                        "source_codes": set(),
                        "best_retrieval_rank": rank,
                        "best_retrieval_score": score,
                        "evidence": [],
                        "caution": lex_item.get("caution"),
                    }
                    aggregated[code] = entry
                entry["aliases_seen"].update(aliases)
                entry["passage_group_hashes"].add(group["passage_hash"])
                entry["source_codes"].update(group["source_codes"])
                if rank < entry["best_retrieval_rank"]:
                    entry["best_retrieval_rank"] = rank
                    entry["best_retrieval_score"] = score
                if len(entry["evidence"]) < max_evidence_per_candidate:
                    entry["evidence"].append({
                        "retrieval_rank": rank,
                        "retrieval_score": round(score, 8),
                        "passage_hash": group["passage_hash"],
                        "matched_aliases": aliases,
                        "snippet": _snippet(group["text"], aliases),
                        "ambiguous_excerpt_ids": group["ambiguous_excerpt_ids"],
                        "source_references": group["references"],
                    })
        candidates = []
        for entry in aggregated.values():
            entry["aliases_seen"] = sorted(entry["aliases_seen"], key=str.casefold)
            entry["passage_group_count"] = len(entry.pop("passage_group_hashes"))
            entry["source_code_count"] = len(entry.pop("source_codes"))
            entry["evidence"] = sorted(entry["evidence"], key=lambda x: x["retrieval_rank"])
            entry["discovery_priority"] = (
                "higher_research_priority" if entry["best_retrieval_rank"] <= 25
                else "review_priority" if entry["best_retrieval_rank"] <= 150
                else "lower_retrieval_rank"
            )
            candidates.append(entry)
        candidates.sort(key=lambda x: (
            -x["passage_group_count"], x["best_retrieval_rank"], x["code"]
        ))
        print(f"[CIDE] {disease_key}: {len(candidates)} investigation candidates from {len(ranked)} passages ({time.perf_counter() - stage_started:.1f}s).", flush=True)
        total_candidate_links += len(candidates)
        disease_results[disease_key] = {
            "search_query": query,
            "retrieved_passage_groups": len(ranked),
            "investigation_candidate_count": len(candidates),
            "candidates": candidates,
        }

    stage_started = time.perf_counter()
    source_quality = _source_quality(all_refs)
    print(f"[CIDE] Summarized source metadata in {time.perf_counter() - stage_started:.1f}s.", flush=True)
    stage_started = time.perf_counter()
    group_counts = Counter(_stable_hash(_normalise_text(str(row.get("text") or ""))) for row in index.records if str(row.get("text") or "").strip())
    exact_duplicate_groups = sum(1 for n in group_counts.values() if n > 1)
    records_in_duplicate_groups = sum(n for n in group_counts.values() if n > 1)
    print(f"[CIDE] Counted duplicate passage groups in {time.perf_counter() - stage_started:.1f}s.", flush=True)
    stage_started = time.perf_counter()
    duplicate_id_groups = index.diagnostics().duplicate_excerpt_id_groups
    print(f"[CIDE] Audited duplicate excerpt IDs in {time.perf_counter() - stage_started:.1f}s.", flush=True)

    output = {
        "report_type": "onehealthnet_cide_discovery_catalogue",
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "development_only": True,
        "synthetic_only": True,
        "patient_visible": False,
        "not_a_test_order": True,
        "not_a_clinical_recommendation": True,
        "purpose": "Extract investigation mentions from local research passages for human review and future rule authoring.",
        "source_access_mode": "local_development_research_all_index_records",
        "approval_or_rights_status_changed": False,
        "database_written": False,
        "production_api_used": False,
        "index": {
            "document_count": len(index.records),
            "unique_normalized_passage_groups": len(groups),
            "embedding_shape": list(index.embeddings.shape),
            "embedding_dtype": str(index.embeddings.dtype),
            "embedding_model": model_name,
            "corpus_sha256": index.metadata.get("corpus_sha256"),
        },
        "deduplication": {
            "method": "SHA-256 of Unicode-NFKC, casefolded, whitespace-normalized passage text",
            "exact_duplicate_text_groups": exact_duplicate_groups,
            "records_in_exact_duplicate_groups": records_in_duplicate_groups,
            "duplicate_excerpt_id_groups": duplicate_id_groups,
            "conflicting_duplicate_excerpt_ids_are_flagged_not_merged": True,
            "all_distinct_source_and_page_references_preserved": True,
        },
        "source_quality_summary": source_quality,
        "retrieval": {
            "requested": retrieval,
            "effective": effective_retrieval,
            "top_passage_groups_per_disease": top_passages,
            "max_evidence_per_candidate": max_evidence_per_candidate,
            "uses_existing_passage_embeddings": bool(query_model is not None),
            "no_model_download_attempted": True,
            "lexical_index": "HashingVectorizer(2^18) + fitted TF-IDF; deterministic fixed feature space",
        },
        "candidate_semantics": {
            "meaning": "A matching term was found in a disease-retrieved passage. This is evidence discovery only, not proof of indication or appropriateness.",
            "discovery_priority_is_not_clinical_confidence": True,
            "all_candidates_require_source_and_clinical_review_before_rule_approval": True,
        },
        "total_disease_candidate_links": total_candidate_links,
        "diseases": disease_results,
        "limitations": [
            "A passage mention does not establish that an investigation is indicated for an individual.",
            "The disease association is based on corpus retrieval, not a validated clinical eligibility rule.",
            "Pending, unreviewed and unknown-provenance records are included for private synthetic research and retain their original status metadata.",
            "No patient input, model risk score, model attribution, LLM, application database or production endpoint is used.",
            "FIB-4 is represented as a calculated score, not a laboratory test. VCTE/FibroScan and ultrasound are represented as non-laboratory investigations.",
        ],
    }

    out_dir = Path(output_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "cide_discovery_catalogue.json"
    summary_path = out_dir / "cide_discovery_summary.json"
    csv_path = out_dir / "cide_investigation_candidates.csv"
    stage_started = time.perf_counter()
    print("[CIDE] Writing JSON and CSV catalogue files...", flush=True)
    _write_json(json_path, output)
    summary = {
        "report_type": output["report_type"],
        "development_only": True,
        "patient_visible": False,
        "index_document_count": len(index.records),
        "unique_passage_groups": len(groups),
        "embedding_shape": list(index.embeddings.shape),
        "effective_retrieval": effective_retrieval,
        "exact_duplicate_text_groups": exact_duplicate_groups,
        "duplicate_excerpt_id_groups": duplicate_id_groups,
        "disease_candidate_counts": {
            disease: value["investigation_candidate_count"]
            for disease, value in disease_results.items()
        },
        "total_disease_candidate_links": total_candidate_links,
        "outputs": [json_path.name, summary_path.name, csv_path.name],
    }
    _write_json(summary_path, summary)
    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=[
            "disease_key", "code", "name", "kind", "passage_group_count",
            "source_code_count", "best_retrieval_rank", "discovery_priority",
            "aliases_seen", "caution",
        ])
        writer.writeheader()
        for disease, value in disease_results.items():
            for candidate in value["candidates"]:
                writer.writerow({
                    "disease_key": disease,
                    "code": candidate["code"],
                    "name": candidate["name"],
                    "kind": candidate["kind"],
                    "passage_group_count": candidate["passage_group_count"],
                    "source_code_count": candidate["source_code_count"],
                    "best_retrieval_rank": candidate["best_retrieval_rank"],
                    "discovery_priority": candidate["discovery_priority"],
                    "aliases_seen": " | ".join(candidate["aliases_seen"]),
                    "caution": candidate.get("caution") or "",
                })
    print(f"[CIDE] Wrote catalogue files in {time.perf_counter() - stage_started:.1f}s. Total build: {time.perf_counter() - started:.1f}s.", flush=True)
    return summary


def _write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build the local-only CIDE investigation discovery catalogue.")
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build", help="Validate the exported index and build the discovery catalogue.")
    build.add_argument("--index-dir", required=True)
    build.add_argument("--output-dir", required=True)
    build.add_argument("--retrieval", choices=("auto", "tfidf", "hybrid"), default="auto")
    build.add_argument("--top-passages", type=int, default=400)
    build.add_argument("--max-evidence-per-candidate", type=int, default=6)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        summary = build_catalogue(
            index_dir=args.index_dir,
            output_dir=args.output_dir,
            retrieval=args.retrieval,
            top_passages=args.top_passages,
            max_evidence_per_candidate=args.max_evidence_per_candidate,
        )
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:  # CLI boundary: provide non-zero code and clear message
        print(f"CIDE ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
