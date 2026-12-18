from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from app.dev_rag_stage1_evaluator import (
    DevRagError,
    DevRagIndex,
    evaluate_case,
    evaluate_scenarios,
    validate_condition_ast,
)


def _record(excerpt_id: str, *, page: str = "https://example.test/guideline.pdf#page=10",
            checksum: str = "same-checksum", source_code: str = "SRC-A") -> dict:
    return {
        "excerpt_id": excerpt_id,
        "source_id": "source-1",
        "source_code": source_code,
        "source_title": "Synthetic diabetes guideline",
        "issuing_organization": "Synthetic testing fixture",
        "version": "2026",
        "jurisdiction": "BD",
        "source_url": "https://example.test/guideline.pdf",
        "section_title": "Diabetes screening",
        "page_reference": page,
        "page_references": [page],
        "language": "en",
        "text": "For eligible adults, fasting plasma glucose and HbA1c may be used for screening.",
        "checksum_sha256": checksum,
        "origin_type": "local_database_staging",
        "review_status": "pending_review",
        "metadata_status": "registered_database_source",
        "development_only": True,
    }


def _rule(evidence_ids: list[str] | None = None) -> dict:
    return {
        "code": "OHN_DM_SCREENING_SYNTHETIC",
        "category": "lab_test_discussion",
        "title_en": "Discuss diabetes screening tests with a clinician",
        "explanation_en": "The synthetic source discusses fasting plasma glucose and HbA1c screening.",
        "safety_notes": "Synthetic test fixture only. Not clinical guidance.",
        "approval_status": "draft",
        "evidence_excerpt_ids": evidence_ids or ["ex-1"],
        "rule_conditions": {
            "disease_keys": ["diabetes"],
            "patient_conditions": {
                "all": [
                    {"field": "age", "op": "gte", "value": 30},
                    {"field": "known_diabetes", "op": "eq", "value": False},
                    {"field": "has_verified_fasting_glucose", "op": "eq", "value": False},
                    {"field": "has_verified_hba1c", "op": "eq", "value": False},
                ]
            },
        },
    }


def _index(tmp_path: Path, records: list[dict] | None = None) -> DevRagIndex:
    rows = records or [_record("ex-1")]
    (tmp_path / "corpus.jsonl").write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )
    vectors = np.eye(max(2, len(rows)), 4, dtype=np.float32)[:len(rows)]
    np.save(tmp_path / "embeddings.npy", vectors)
    metadata = {
        "development_only": True,
        "patient_visible": False,
        "document_count": len(rows),
        "embedding_dimension": 4,
        "embedding_model": "synthetic-test-model",
        "database_summary": {"database_tables_written": False},
    }
    (tmp_path / "index_metadata.json").write_text(
        json.dumps(metadata), encoding="utf-8"
    )
    return DevRagIndex.load(tmp_path)


def test_index_validates_alignment_and_keeps_development_only(tmp_path: Path):
    index = _index(tmp_path)
    assert len(index.records) == 1
    assert index.embeddings.shape == (1, 4)
    assert index.metadata["development_only"] is True


def test_index_rejects_patient_visible_or_misaligned_data(tmp_path: Path):
    _index(tmp_path)
    metadata_path = tmp_path / "index_metadata.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata["patient_visible"] = True
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
    with pytest.raises(DevRagError, match="patient_visible=false"):
        DevRagIndex.load(tmp_path)


def test_any_ast_validates_every_branch_and_rejects_unknown_fields():
    valid = {
        "any": [
            {"field": "age", "op": "gte", "value": 30},
            {"all": [
                {"field": "bmi", "op": "gte", "value": 23},
                {"field": "known_diabetes", "op": "eq", "value": False},
            ]},
        ]
    }
    invalid = {
        "any": [
            {"field": "age", "op": "gte", "value": 30},
            {"field": "unknown_clinical_field", "op": "eq", "value": True},
        ]
    }
    assert validate_condition_ast(valid, {"age", "bmi", "known_diabetes"})
    assert not validate_condition_ast(invalid, {"age", "bmi", "known_diabetes"})


def test_positive_rule_returns_only_linked_evidence_and_development_preview(tmp_path: Path):
    index = _index(tmp_path, [_record("ex-1"), _record("unlinked-excerpt", checksum="other")])
    case = {
        "case_id": "synthetic-positive",
        "disease_key": "diabetes",
        "patient_context": {
            "age": 45,
            "known_diabetes": False,
            "has_verified_fasting_glucose": False,
            "has_verified_hba1c": False,
        },
    }
    result = evaluate_case(index, [_rule()], case, retrieval="tfidf", top_k=3)
    assert result["matched_rule_codes"] == ["OHN_DM_SCREENING_SYNTHETIC"]
    assert result["returned_preview_codes"] == ["OHN_DM_SCREENING_SYNTHETIC"]
    assert result["preview_items"][0]["development_only"] is True
    assert result["preview_items"][0]["patient_visible"] is False
    assert result["preview_items"][0]["not_a_test_order"] is True
    assert [x for e in result["preview_items"][0]["evidence"] for x in e["excerpt_ids"]] == ["ex-1"]
    assert "unlinked-excerpt" not in json.dumps(result)


def test_missing_context_abstains(tmp_path: Path):
    index = _index(tmp_path)
    result = evaluate_case(
        index, [_rule()],
        {"case_id": "synthetic-insufficient", "disease_key": "diabetes", "patient_context": {}},
        retrieval="tfidf",
    )
    assert result["matched_rule_codes"] == []
    assert result["preview_items"] == []


def test_missing_linked_evidence_does_not_search_the_rest_of_the_corpus(tmp_path: Path):
    index = _index(tmp_path, [_record("unlinked-excerpt")])
    result = evaluate_case(
        index, [_rule(["not-in-corpus"])],
        {
            "case_id": "missing-evidence",
            "disease_key": "diabetes",
            "patient_context": {
                "age": 45, "known_diabetes": False,
                "has_verified_fasting_glucose": False, "has_verified_hba1c": False,
            },
        },
        retrieval="tfidf",
    )
    assert result["matched_rule_codes"] == ["OHN_DM_SCREENING_SYNTHETIC"]
    assert result["returned_preview_codes"] == []
    assert result["missing_linked_excerpt_ids"]["OHN_DM_SCREENING_SYNTHETIC"] == ["not-in-corpus"]


def test_duplicate_text_merges_but_preserves_exact_source_references(tmp_path: Path):
    rows = [
        _record("ex-1", page="https://example.test/a.pdf#page=10", source_code="SRC-A"),
        _record("ex-2", page="https://example.test/b.pdf#page=22", source_code="SRC-B"),
    ]
    index = _index(tmp_path, rows)
    case = {
        "case_id": "synthetic-duplicate-evidence",
        "disease_key": "diabetes",
        "patient_context": {
            "age": 45, "known_diabetes": False,
            "has_verified_fasting_glucose": False, "has_verified_hba1c": False,
        },
    }
    result = evaluate_case(index, [_rule(["ex-1", "ex-2"])], case, retrieval="tfidf", top_k=2)
    evidence = result["preview_items"][0]["evidence"]
    assert len(evidence) == 1
    assert set(evidence[0]["excerpt_ids"]) == {"ex-1", "ex-2"}
    assert {s["source_code"] for s in evidence[0]["sources"]} == {"SRC-A", "SRC-B"}


def test_evaluator_requires_real_expected_output_assertions(tmp_path: Path):
    index = _index(tmp_path)
    bad_scenarios = {"synthetic_only": True, "cases": [
        {"case_id": "missing-expected", "patient_context": {}}
    ]}
    with pytest.raises(DevRagError, match="no `expected` object"):
        evaluate_scenarios(index, [_rule()], bad_scenarios, retrieval="tfidf")


def test_evaluator_reports_nonzero_assertion_count_and_passes(tmp_path: Path):
    index = _index(tmp_path)
    scenarios = {
        "synthetic_only": True,
        "cases": [
            {
                "case_id": "positive",
                "disease_key": "diabetes",
                "patient_context": {
                    "age": 45, "known_diabetes": False,
                    "has_verified_fasting_glucose": False, "has_verified_hba1c": False,
                },
                "expected": {
                    "expected_rule_codes": ["OHN_DM_SCREENING_SYNTHETIC"],
                    "forbidden_rule_codes": [],
                    "expect_abstain": False,
                    "minimum_evidence_items_by_rule": {"OHN_DM_SCREENING_SYNTHETIC": 1},
                },
            },
            {
                "case_id": "negative",
                "disease_key": "diabetes",
                "patient_context": {},
                "expected": {
                    "expected_rule_codes": [],
                    "forbidden_rule_codes": ["OHN_DM_SCREENING_SYNTHETIC"],
                    "expect_abstain": True,
                },
            },
        ],
    }
    report = evaluate_scenarios(index, [_rule()], scenarios, retrieval="tfidf")
    assert report["expected_output_checks"] > 0
    assert report["expected_output_fail_count"] == 0
    assert report["all_expected_checks_passed"] is True


def test_risk_score_and_attribution_fields_are_not_part_of_rule_ast():
    rule = _rule()
    rule["rule_conditions"]["patient_conditions"] = {
        "field": "risk_probability", "op": "gte", "value": 0.7
    }
    # risk outputs / attribution fields are intentionally absent from the
    # pre-prediction local rule allow-list.
    assert not validate_condition_ast(
        rule["rule_conditions"]["patient_conditions"], {"age", "bmi", "known_diabetes"}
    )


def test_duplicate_excerpt_ids_with_same_text_are_preserved_and_diagnosed(tmp_path: Path):
    first = _record("shared-id", page="https://example.test/a.pdf#page=10", source_code="SRC-A")
    second = _record("shared-id", page="https://example.test/b.pdf#page=12", source_code="SRC-B")
    index = _index(tmp_path, [first, second])
    diagnostics = index.diagnostics()
    assert diagnostics.duplicate_excerpt_id_groups == 1
    assert diagnostics.duplicate_excerpt_id_records == 2
    assert diagnostics.ambiguous_excerpt_ids == 0

    case = {
        "case_id": "same-id-two-sources",
        "disease_key": "diabetes",
        "patient_context": {
            "age": 45, "known_diabetes": False,
            "has_verified_fasting_glucose": False, "has_verified_hba1c": False,
        },
    }
    result = evaluate_case(index, [_rule(["shared-id"])], case, retrieval="tfidf", top_k=3)
    assert result["returned_preview_codes"] == ["OHN_DM_SCREENING_SYNTHETIC"]
    sources = result["preview_items"][0]["evidence"][0]["sources"]
    assert {source["source_code"] for source in sources} == {"SRC-A", "SRC-B"}


def test_conflicting_duplicate_excerpt_id_fails_closed(tmp_path: Path):
    first = _record("collision-id", checksum="checksum-a")
    second = _record("collision-id", checksum="checksum-b")
    second["text"] = "Conflicting text under the same excerpt identifier."
    index = _index(tmp_path, [first, second])
    assert index.diagnostics().ambiguous_excerpt_ids == 1

    case = {
        "case_id": "ambiguous-linked-id",
        "disease_key": "diabetes",
        "patient_context": {
            "age": 45, "known_diabetes": False,
            "has_verified_fasting_glucose": False, "has_verified_hba1c": False,
        },
    }
    result = evaluate_case(index, [_rule(["collision-id"])], case, retrieval="tfidf", top_k=3)
    assert result["matched_rule_codes"] == ["OHN_DM_SCREENING_SYNTHETIC"]
    assert result["returned_preview_codes"] == []
    assert result["ambiguous_linked_excerpt_ids"]["OHN_DM_SCREENING_SYNTHETIC"] == ["collision-id"]

