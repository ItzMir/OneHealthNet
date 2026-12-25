from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import numpy as np

from app.dev_rag_pdf_candidates import is_probable_reference_passage, search_index


class FakeSentenceTransformer:
    def __init__(self, model_name: str):
        self.model_name = model_name

    def encode(self, texts, **kwargs):
        return np.asarray([[1.0, 0.0, 0.0] for _ in texts], dtype=np.float32)


def make_index(tmp_path: Path, rows: list[dict], vectors: np.ndarray) -> Path:
    index_dir = tmp_path / "index"
    index_dir.mkdir()
    (index_dir / "corpus.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8",
    )
    np.save(index_dir / "embeddings.npy", vectors.astype(np.float32))
    (index_dir / "index_metadata.json").write_text(json.dumps({
        "development_only": True,
        "patient_visible": False,
        "embedding_model": "fake-model",
        "embedding_dimension": vectors.shape[1],
        "document_count": len(rows),
    }), encoding="utf-8")
    return index_dir


def row(excerpt_id: str, text: str, source_code: str, *, section: str = "Guideline") -> dict:
    return {
        "excerpt_id": excerpt_id,
        "text": text,
        "source_code": source_code,
        "source_title": "A verified-looking source title",
        "origin_file": f"{source_code}.pdf",
        "section_title": section,
        "page_reference": f"localpdf://{source_code}.pdf#page=2",
        "origin_type": "local_pdf_candidate",
        "development_only": True,
        "review_status": "pending_review",
        "source_review_status": "unreviewed_local_source",
        "rights_review_status": "pending_verification",
    }


def patch_fake_model(monkeypatch):
    monkeypatch.setitem(sys.modules, "sentence_transformers", types.SimpleNamespace(
        SentenceTransformer=FakeSentenceTransformer,
    ))


def test_exact_duplicates_collapse_and_preserve_provenance(tmp_path, monkeypatch):
    patch_fake_model(monkeypatch)
    shared = "At-risk adults should be assessed using urine albumin and GFR."
    rows = [
        row("ex-a", shared, "PDF-A"),
        row("ex-b", "A different passage on unrelated information.", "PDF-C"),
        row("ex-c", "  AT-RISK adults should be assessed using urine albumin and GFR.  ", "PDF-B"),
    ]
    index_dir = make_index(tmp_path, rows, np.asarray([[1, 0, 0]] * 3, dtype=np.float32))
    result = search_index(index_dir, "urine albumin GFR", top_k=10, candidate_only=True)
    assert result["result_count"] == 2
    assert result["collapsed_duplicate_passage_count"] == 1
    duplicate = next(x for x in result["results"] if x["exact_duplicate_count"] == 2)
    assert duplicate["duplicate_source_count"] == 2
    assert {x["source_code"] for x in duplicate["source_references"]} == {"PDF-A", "PDF-B"}


def test_obvious_reference_heading_is_filtered_but_retained_in_index(tmp_path, monkeypatch):
    patch_fake_model(monkeypatch)
    rows = [
        row("clinical", "People at risk should be tested using urine albumin and GFR.", "PDF-A"),
        row("refs", "[1] Smith J. Kidney guideline. 2024. doi:10.1111/a.1\n[2] Doe A. CKD study. 2023. doi:10.2222/b.2", "PDF-A", section="References"),
    ]
    index_dir = make_index(tmp_path, rows, np.asarray([[1, 0, 0]] * 2, dtype=np.float32))
    result = search_index(index_dir, "kidney guideline", top_k=10, candidate_only=True)
    assert result["result_count"] == 1
    assert result["excluded_reference_passage_count"] == 1
    stored = (index_dir / "corpus.jsonl").read_text(encoding="utf-8")
    assert '"excerpt_id": "refs"' in stored


def test_include_reference_passages_disables_conservative_filter(tmp_path, monkeypatch):
    patch_fake_model(monkeypatch)
    rows = [row("refs", "[1] Smith J. Kidney guideline. 2024. doi:10.1111/a.1", "PDF-A", section="References")]
    index_dir = make_index(tmp_path, rows, np.asarray([[1, 0, 0]], dtype=np.float32))
    result = search_index(index_dir, "kidney guideline", top_k=10, candidate_only=True, exclude_reference_passages=False)
    assert result["result_count"] == 1
    assert result["excluded_reference_passage_count"] == 0


def test_reference_detector_does_not_filter_clinical_recommendation_text():
    clinical = row("clinical", "We recommend repeat testing when urine ACR is elevated; see references below.", "PDF-A", section="Kidney evaluation")
    assert not is_probable_reference_passage(clinical)


def test_exact_duplicate_mode_can_be_disabled(tmp_path, monkeypatch):
    patch_fake_model(monkeypatch)
    shared = "The guideline describes kidney function assessment and urine albumin measurement."
    rows = [row("ex-a", shared, "PDF-A"), row("ex-b", shared, "PDF-B")]
    index_dir = make_index(tmp_path, rows, np.asarray([[1, 0, 0]] * 2, dtype=np.float32))
    result = search_index(index_dir, "kidney function", top_k=10, candidate_only=True, deduplicate_exact=False)
    assert result["result_count"] == 2
    assert result["collapsed_duplicate_passage_count"] == 0


def test_obvious_editorial_front_matter_is_filtered_only_at_search_time(tmp_path, monkeypatch):
    patch_fake_model(monkeypatch)
    rows = [row("board", "Editor names and affiliations.", "PDF-A", section="Editorial Board")]
    rows[0]["source_title"] = "Editorial Board"
    index_dir = make_index(tmp_path, rows, np.asarray([[1, 0, 0]], dtype=np.float32))
    result = search_index(index_dir, "editor board", top_k=10, candidate_only=True)
    assert result["result_count"] == 0
    assert result["excluded_front_matter_passage_count"] == 1
    stored = (index_dir / "corpus.jsonl").read_text(encoding="utf-8")
    assert '"excerpt_id": "board"' in stored


def test_front_matter_filter_can_be_disabled(tmp_path, monkeypatch):
    patch_fake_model(monkeypatch)
    rows = [row("board", "Editor names and affiliations.", "PDF-A", section="Editorial Board")]
    rows[0]["source_title"] = "Editorial Board"
    index_dir = make_index(tmp_path, rows, np.asarray([[1, 0, 0]], dtype=np.float32))
    result = search_index(index_dir, "editor board", top_k=10, candidate_only=True, exclude_front_matter=False)
    assert result["result_count"] == 1
    assert result["excluded_front_matter_passage_count"] == 0
