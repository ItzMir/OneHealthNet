import json

import pytest

from app.dev_rag_pipeline import _load_evidence_linked_rules


def test_loads_legacy_array(tmp_path):
    path = tmp_path / "rules.json"
    path.write_text(json.dumps([{"code": "BASE_A"}]), encoding="utf-8")
    assert _load_evidence_linked_rules(path) == [{"code": "BASE_A"}]


def test_loads_executable_rules_from_unified_bundle(tmp_path):
    path = tmp_path / "rules.json"
    bundle = {
        "schema_version": 2,
        "executable_rules": [{"code": "BASE_A"}, {"code": "CIDE_B"}],
        "feature_investigation_rules": [{"id": "FEATURE_A"}],
    }
    path.write_text(json.dumps(bundle), encoding="utf-8")
    assert [r["code"] for r in _load_evidence_linked_rules(path)] == ["BASE_A", "CIDE_B"]


def test_rejects_duplicate_executable_codes(tmp_path):
    path = tmp_path / "rules.json"
    path.write_text(json.dumps({
        "schema_version": 2,
        "executable_rules": [{"code": "DUP"}, {"code": "DUP"}],
    }), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        _load_evidence_linked_rules(path)


def test_rejects_unknown_document_shape(tmp_path):
    path = tmp_path / "rules.json"
    path.write_text(json.dumps({"rules": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="schema_version 2"):
        _load_evidence_linked_rules(path)
