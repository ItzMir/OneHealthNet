import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import urllib.request

from app.dev_rag_rule_discovery import (
    _condition_fields_supported_by_quote,
    _focused_statement_window,
    _ollama_extract_batch,
    _find_mentions,
    _make_satisfying_context,
    extract_conditions,
    _rule_candidate,
    _merge_rule_candidates,
    _combine_rule_sets,
    discover_rules,
    build,
)
from app.dev_rag_stage1_evaluator import validate_rule, evaluate_condition_ast
from app.dev_rag_discovery_builder import INVESTIGATION_LEXICON


class FakeIndex:
    def __init__(self, records):
        self.records = records

    def retrieve_linked_evidence(self, rule, top_k=3, retrieval="tfidf"):
        ids = rule["evidence_excerpt_ids"]
        return ([{"excerpt_ids": ids}], "tfidf", [], [])


class CideRuleDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.investigation = next(x for x in INVESTIGATION_LEXICON if x["code"] == "LAB_HBA1C")
        self.row = {
            "excerpt_id": "excerpt-001",
            "source_id": "source-001",
            "source_code": "DGHS-DM-2024",
            "source_title": "National Guideline on Diabetes Mellitus",
            "issuing_organization": "DGHS",
            "version": "2024",
            "jurisdiction": "BD",
            "source_url": "https://example.org/guideline.pdf",
            "page_reference": "https://example.org/guideline.pdf#page=12",
            "section_title": "Screening",
            "review_status": "pending_review",
            "source_review_status": "pending_review",
            "rights_review_status": "pending_verification",
            "metadata_status": "registered",
            "origin_type": "local_pdf_candidate",
            "origin_file": "guideline.pdf",
            "text": "Asymptomatic adults aged 30 years and above should be screened for diabetes using fasting plasma glucose or HbA1c.",
        }

    def test_extracts_explicit_diabetes_population_and_age(self):
        ast = extract_conditions(self.row["text"], "diabetes")
        self.assertIsNotNone(ast)
        self.assertTrue(evaluate_condition_ast(ast, {"age": 35}))
        self.assertTrue(evaluate_condition_ast(ast, {"age": 35, "known_diabetes": True}))

    def test_candidate_rule_is_valid_and_keeps_provenance(self):
        ast = extract_conditions(self.row["text"], "diabetes")
        rule = _rule_candidate("diabetes", self.investigation, self.row["text"], self.row, ast, "ollama_structured_extraction", "candidate_requires_review")
        valid, reason = validate_rule(rule)
        self.assertTrue(valid, reason)
        self.assertEqual(rule["approval_status"], "draft")
        self.assertEqual(rule["evidence_excerpt_ids"], ["excerpt-001"])
        self.assertEqual(rule["discovery_metadata"]["source_reference"]["source_code"], "DGHS-DM-2024")
        self.assertEqual(rule["candidate_investigations"][0]["code"], "hba1c")

    def test_generated_context_satisfies_condition_ast(self):
        ast = extract_conditions(self.row["text"], "diabetes")
        context = _make_satisfying_context(ast)
        self.assertTrue(evaluate_condition_ast(ast, context))

    def test_model_fields_must_be_supported_by_exact_quote(self):
        self.assertTrue(_condition_fields_supported_by_quote(
            {"field": "age", "op": "gte", "value": 30},
            "Asymptomatic adults aged 30 years and above should be screened."
        ))
        self.assertFalse(_condition_fields_supported_by_quote(
            {"field": "bmi", "op": "gte", "value": 23},
            "Asymptomatic adults aged 30 years and above should be screened."
        ))


    def test_expanded_vocab_finds_additional_source_investigations(self):
        hits = _find_mentions("Assess cystatin C, urine protein-to-creatinine ratio and enhanced liver fibrosis test.")
        codes = {item["code"] for item, _, _, _ in hits}
        self.assertIn("LAB_CYSTATIN_C", codes)
        self.assertIn("LAB_URINE_PCR", codes)
        self.assertIn("LAB_ELF", codes)

    def test_no_condition_means_not_an_executable_rule(self):
        ast = extract_conditions("HbA1c is a laboratory test used in diabetes evaluation.", "diabetes")
        self.assertIsNone(ast)

    def test_merge_retains_multiple_evidence_ids(self):
        ast = extract_conditions(self.row["text"], "diabetes")
        one = _rule_candidate("diabetes", self.investigation, self.row["text"], self.row, ast, "deterministic_regex", "medium")
        second_row = {**self.row, "excerpt_id": "excerpt-002", "page_reference": "https://example.org/guideline.pdf#page=13"}
        two = _rule_candidate("diabetes", self.investigation, self.row["text"], second_row, ast, "deterministic_regex", "medium")
        merged = _merge_rule_candidates([one, two])
        self.assertEqual(len(merged), 1)
        self.assertEqual(set(merged[0]["evidence_excerpt_ids"]), {"excerpt-001", "excerpt-002"})


    def test_model_cannot_invent_symptom_condition_from_generic_symptom_word(self):
        self.assertFalse(_condition_fields_supported_by_quote(
            {"field": "symptom_polyuria", "op": "eq", "value": True},
            "Diabetes screening should be considered in symptomatic adults."
        ))
        self.assertTrue(_condition_fields_supported_by_quote(
            {"field": "symptom_polyuria", "op": "eq", "value": True},
            "People with polyuria should undergo clinical evaluation."
        ))

    def test_model_cannot_invent_age_threshold_or_reverse_condition_polarity(self):
        self.assertFalse(_condition_fields_supported_by_quote(
            {"field": "age", "op": "gte", "value": 40},
            "Adults aged 30 years and above should be screened."
        ))
        self.assertFalse(_condition_fields_supported_by_quote(
            {"field": "known_diabetes", "op": "eq", "value": True},
            "People without diabetes may be screened for kidney disease."
        ))
        self.assertTrue(_condition_fields_supported_by_quote(
            {"field": "known_diabetes", "op": "eq", "value": False},
            "People without diabetes may be screened for kidney disease."
        ))


    def test_focused_window_clips_merged_pdf_context_around_investigation(self):
        text = (
            "A long discussion of cardiovascular trial outcomes and CKD context "
            + ("unrelated table text " * 80)
            + " estimated glomerular filtration rate was assessed in the study cohort "
            + ("more unrelated table text " * 80)
        )
        alias = "estimated glomerular filtration rate"
        start = text.index(alias)
        quote = _focused_statement_window(text, start, start + len(alias), max_chars=640)
        self.assertLessEqual(len(quote), 640)
        self.assertIn(alias, quote)

    def test_multi_disease_local_window_is_discovery_not_disease_specific_rule(self):
        text = (
            "Cardiovascular disease and chronic kidney disease trial participants "
            "should have estimated glomerular filtration rate assessed for the study outcome."
        )
        row = {**self.row, "text": text, "excerpt_id": "ambiguous-001"}
        result = discover_rules(FakeIndex([row]), use_llm=False)
        self.assertEqual(result["report"]["generated_rule_candidate_count"], 0)
        self.assertGreaterEqual(result["report"]["ambiguous_multi_disease_context_count"], 1)
        self.assertTrue(any(x["candidate_status"] == "ambiguous_multi_disease_context" for x in result["evidence_discoveries"]))

    def test_ollama_timeout_is_reported_instead_of_silently_swallowed(self):
        candidate = _rule_candidate(
            "diabetes", self.investigation, self.row["text"], self.row, None,
            "deterministic_regex", "low",
        )
        diagnostics = {}
        with patch("app.dev_rag_rule_discovery.urllib.request.urlopen", side_effect=TimeoutError("local runner timeout")):
            result = _ollama_extract_batch(
                base_url="http://127.0.0.1:11434", model="qwen3.5:9b",
                candidates=[candidate], allowed_fields={"age"}, timeout=10,
                diagnostics=diagnostics,
            )
        self.assertEqual(result, {})
        self.assertEqual(diagnostics["status"], "request_error")
        self.assertEqual(diagnostics["error_type"], "TimeoutError")
        self.assertIn("local runner timeout", diagnostics["error_message"])

    def test_ollama_model_rejection_is_distinguished_from_request_failure(self):
        candidate = _rule_candidate(
            "diabetes", self.investigation, self.row["text"], self.row, None,
            "deterministic_regex", "low",
        )
        model_content = json.dumps({"items": [{
            "candidate_index": 0, "relevant": False,
            "evidence_quote": self.row["text"], "patient_conditions": None,
            "interpretation": "This is a test mention, not an indication.",
        }]})
        envelope = json.dumps({"message": {"content": model_content}}).encode("utf-8")

        class FakeResponse:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return envelope

        diagnostics = {}
        with patch("app.dev_rag_rule_discovery.urllib.request.urlopen", return_value=FakeResponse()):
            result = _ollama_extract_batch(
                base_url="http://127.0.0.1:11434", model="qwen3.5:9b",
                candidates=[candidate], allowed_fields={"age"}, timeout=10,
                diagnostics=diagnostics,
            )
        self.assertEqual(result, {})
        self.assertEqual(diagnostics["status"], "completed_zero_accepts")
        self.assertEqual(diagnostics["outcome_counts"]["model_marked_not_relevant"], 1)

    def test_combined_rules_preserve_existing_rules_and_dedupe_codes(self):
        base = [{"code": "EXISTING_1", "approval_status": "draft"}, {"code": "SHARED", "approval_status": "draft"}]
        generated = [{"code": "CIDE_NEW_1", "approval_status": "draft"}, {"code": "SHARED", "approval_status": "draft"}]
        combined = _combine_rule_sets(base, generated)
        self.assertEqual([x["code"] for x in combined], ["EXISTING_1", "SHARED", "CIDE_NEW_1"])

    def test_no_llm_mode_never_promotes_heuristics_to_executable_rules(self):
        result = discover_rules(FakeIndex([self.row]), use_llm=False)
        self.assertGreaterEqual(result["report"]["evidence_discovery_count"], 1)
        self.assertGreaterEqual(result["report"]["generated_rule_candidate_count"], 1)
        self.assertEqual(result["report"]["executable_draft_rule_count"], 0)
        candidate = result["generated_rule_candidates"][0]
        self.assertIsNone(candidate["rule_conditions"])
        self.assertIsNotNone(candidate["discovery_metadata"]["heuristic_condition_ast"])

    def test_llm_candidate_is_kept_as_draft_with_exact_source_status(self):
        ast = extract_conditions(self.row["text"], "diabetes")
        with patch("app.dev_rag_rule_discovery._ollama_extract_batch", return_value={0: {
            "condition_ast": ast,
            "evidence_quote": self.row["text"],
            "interpretation": "Explicit adult screening threshold.",
        }}):
            result = discover_rules(FakeIndex([self.row]), use_llm=True, max_llm_calls=2)
        self.assertGreaterEqual(result["report"]["executable_draft_rule_count"], 1)
        rule = result["generated_executable_rules"][0]
        self.assertEqual(rule["approval_status"], "draft")
        self.assertEqual(rule["discovery_metadata"]["source_reference"]["rights_review_status"], "pending_verification")

    def test_build_accepts_cli_llm_parameters_and_writes_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            index_dir = root / "index"
            output_dir = root / "output"
            index_dir.mkdir()
            (index_dir / "rules.json").write_text("[]", encoding="utf-8")

            fake_result = {
                "evidence_discoveries": [],
                "generated_rule_candidates": [],
                "generated_executable_rules": [],
                "report": {"index_document_count": 1},
            }
            fake_index = FakeIndex([self.row])

            with patch("app.dev_rag_rule_discovery.DevRagIndex.load", return_value=fake_index), \
                 patch("app.dev_rag_rule_discovery.discover_rules", return_value=fake_result) as discover, \
                 patch("app.dev_rag_rule_discovery.load_rules", return_value=[{"code": "BASE_RULE"}]):
                report = build(
                    index_dir, output_dir,
                    use_llm=False,
                    ollama_url="http://127.0.0.1:11434",
                    ollama_model="qwen3.5:9b",
                    ollama_timeout=180,
                    max_llm_calls=0,
                    llm_batch_size=1,
                    llm_num_predict=512,
                )

            self.assertEqual(report["base_rule_count"], 1)
            self.assertEqual(report["combined_rule_count"], 1)
            kwargs = discover.call_args.kwargs
            self.assertEqual(kwargs["llm_batch_size"], 1)
            self.assertEqual(kwargs["llm_num_predict"], 512)
            for filename in (
                "evidence_discoveries.json",
                "generated_rule_candidates.json",
                "generated_executable_rules.json",
                "rules_combined.json",
                "rule_discovery_report.json",
            ):
                self.assertTrue((output_dir / filename).is_file(), filename)


if __name__ == "__main__":
    unittest.main()
