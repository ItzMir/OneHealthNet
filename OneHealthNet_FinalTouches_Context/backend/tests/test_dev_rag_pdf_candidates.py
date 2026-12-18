from __future__ import annotations

import json
from pathlib import Path

from app.dev_rag_pdf_candidates import (
    _candidate_record,
    deduplicate_pdfs,
    load_json,
    build_expanded_index,
    load_jsonl,
)


def test_deduplicate_copies_one_of_exact_duplicates_and_keeps_originals(tmp_path: Path):
    source = tmp_path / "pdfs"
    source.mkdir()
    (source / "a.pdf").write_bytes(b"%PDF-synthetic-same")
    (source / "b.pdf").write_bytes(b"%PDF-synthetic-same")
    (source / "c.pdf").write_bytes(b"%PDF-synthetic-different")

    output = tmp_path / "unique"
    report = deduplicate_pdfs(source, output)

    assert report["files_seen"] == 3
    assert report["unique_files"] == 2
    assert report["exact_duplicate_files_removed_from_working_copy"] == 1
    assert len(list(output.glob("*.pdf"))) == 2
    assert (source / "a.pdf").exists()
    assert (source / "b.pdf").exists()
    assert (source / "c.pdf").exists()
    assert load_json(output / "PDF_DEDUPLICATION_REPORT.json")["originals_deleted"] is False


def test_candidate_record_is_pending_and_not_patient_visible(tmp_path: Path):
    manifest_path = tmp_path / "PDF-ABC.staging.json"
    manifest = {
        "workflow_status": "staging_only_not_importable",
        "source": {
            "source_code": "PDF-ABC123",
            "title": "Example Clinical Guideline",
            "issuing_organization": "Example Ministry",
            "version": "2024",
            "jurisdiction": "BD",
            "source_url": "https://example.org/guideline.pdf",
        },
        "document_metadata": {
            "file_name": "example.pdf",
            "file_sha256": "a" * 64,
        },
    }
    excerpt = {
        "section_title": "Chapter 1 · PDF page 5 · passage 1",
        "page_reference": "https://example.org/guideline.pdf#page=5",
        "language": "en",
        "excerpt_text": "This is synthetic clinical passage content for unit testing only.",
    }

    row = _candidate_record(manifest_path, manifest, excerpt, 0, set())

    assert row["excerpt_id"].startswith("candidate:PDF-ABC123:p5:")
    assert row["source_id"] is None
    assert row["review_status"] == "pending_review"
    assert row["source_review_status"] == "unreviewed_local_source"
    assert row["rights_review_status"] == "pending_verification"
    assert row["metadata_status"] == "registry_metadata_supplied_unverified"
    assert row["development_only"] is True
    assert row["patient_visible"] is False
    assert row["research_candidate"] is True
    assert row["page_reference"].endswith("#page=5")


def test_missing_registry_metadata_is_marked_for_review(tmp_path: Path):
    manifest_path = tmp_path / "draft.staging.json"
    manifest = {
        "source": {"source_code": "PDF-DRAFT", "title": "", "jurisdiction": ""},
        "document_metadata": {"file_name": "unknown.pdf"},
    }
    excerpt = {"excerpt_text": "Synthetic pending source passage."}

    row = _candidate_record(manifest_path, manifest, excerpt, 0, set())

    assert row["source_title"] == "draft"
    assert row["jurisdiction"] == "UNKNOWN"
    assert row["metadata_status"] == "metadata_review_required"
    assert row["rights_review_status"] == "pending_verification"


def test_candidate_ids_are_unique_when_same_input_is_repeated(tmp_path: Path):
    path = tmp_path / "same.staging.json"
    manifest = {
        "source": {"source_code": "PDF-SAME", "title": "Same"},
        "document_metadata": {"file_name": "same.pdf"},
    }
    excerpt = {"excerpt_text": "A stable synthetic excerpt."}
    used = set()

    first = _candidate_record(path, manifest, excerpt, 0, used)
    second = _candidate_record(path, manifest, excerpt, 0, used)

    assert first["excerpt_id"] != second["excerpt_id"]
    assert first["checksum_sha256"] == second["checksum_sha256"]


def test_deduplicate_requires_force_before_replacing_existing_output(tmp_path: Path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "x.pdf").write_bytes(b"%PDF-synthetic")
    output = tmp_path / "out"
    output.mkdir()
    (output / "do-not-delete.txt").write_text("keep", encoding="utf-8")

    try:
        deduplicate_pdfs(source, output)
    except FileExistsError:
        pass
    else:
        raise AssertionError("Expected FileExistsError")

    assert (output / "do-not-delete.txt").exists()


def test_build_expanded_index_is_separate_and_preserves_candidate_status(tmp_path: Path, monkeypatch):
    import hashlib
    import numpy as np
    import sys
    from types import SimpleNamespace

    base = tmp_path / "base"
    stage = tmp_path / "stage"
    out = tmp_path / "expanded"
    base.mkdir()
    stage.mkdir()

    base_rows = [
        {"excerpt_id": "base:1", "text": "Synthetic base passage.", "origin_type": "local_database_staging"}
    ]
    with (base / "corpus.jsonl").open("w", encoding="utf-8") as stream:
        stream.write(json.dumps(base_rows[0]) + "\n")
    np.save(base / "embeddings.npy", np.ones((1, 4), dtype=np.float32))
    (base / "index_metadata.json").write_text(json.dumps({
        "development_only": True,
        "patient_visible": False,
        "embedding_model": "unit-test-model",
        "embedding_dimension": 4,
        "document_count": 1,
    }), encoding="utf-8")
    (base / "rules.json").write_text("[]", encoding="utf-8")
    (base / "scenarios.json").write_text("[]", encoding="utf-8")

    manifest = {
        "workflow_status": "staging_only_not_importable",
        "source": {
            "source_code": "PDF-TEST",
            "title": "Synthetic Test Source",
            "issuing_organization": "Synthetic Publisher",
            "version": "2026",
            "jurisdiction": "BD",
            "source_url": "https://example.invalid/test.pdf",
        },
        "document_metadata": {"file_name": "test.pdf", "file_sha256": "b" * 64},
        "excerpts": [{
            "section_title": "Test section · PDF page 2 · passage 1",
            "page_reference": "https://example.invalid/test.pdf#page=2",
            "language": "en",
            "excerpt_text": "Synthetic candidate passage for local-only index tests.",
        }],
    }
    (stage / "PDF-TEST.staging.json").write_text(json.dumps(manifest), encoding="utf-8")

    class FakeSentenceTransformer:
        def __init__(self, name):
            assert name == "unit-test-model"

        def encode(self, texts, **kwargs):
            return np.full((len(texts), 4), 0.5, dtype=np.float32)

    monkeypatch.setitem(sys.modules, "sentence_transformers",
                        SimpleNamespace(SentenceTransformer=FakeSentenceTransformer))

    report = build_expanded_index(base, stage, out, batch_size=2)

    assert report["base_passages"] == 1
    assert report["candidate_passages_added"] == 1
    assert report["total_passages"] == 2
    assert (out / "rules.json").is_file()
    assert (out / "scenarios.json").is_file()
    rows = load_jsonl(out / "corpus.jsonl")
    assert rows[1]["origin_type"] == "local_pdf_candidate"
    assert rows[1]["review_status"] == "pending_review"
    assert rows[1]["rights_review_status"] == "pending_verification"
    assert rows[1]["patient_visible"] is False
    vectors = np.load(out / "embeddings.npy", allow_pickle=False)
    assert vectors.shape == (2, 4)
    meta = load_json(out / "index_metadata.json")
    assert meta["development_only"] is True
    assert meta["patient_visible"] is False
    assert meta["document_count"] == 2
    assert meta["corpus_sha256"] == hashlib.sha256((out / "corpus.jsonl").read_bytes()).hexdigest()
