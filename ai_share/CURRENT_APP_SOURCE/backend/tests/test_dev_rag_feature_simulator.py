"""Unit tests for the local synthetic feature simulator."""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from app.dev_rag_feature_simulator import (
    FeatureSimulationError,
    _normalise_measurements,
    load_feature_case,
    run_simulation,
    simulate_features,
)


def rule_with_evidence(code="OHN_DM_SCREENING_DGHS_2024", excerpt_id="ex-1"):
    return {
        "code": code,
        "category": "lab_test_discussion",
        "title_en": "Discuss diabetes screening tests with a clinician",
        "title_bn": "ডায়াবেটিস পরীক্ষা নিয়ে চিকিৎসকের সঙ্গে আলোচনা করুন",
        "explanation_en": "The selected guideline discusses FPG, OGTT and HbA1c.",
        "explanation_bn": "গাইডলাইনে FPG, OGTT এবং HbA1c উল্লেখ করা হয়েছে।",
        "safety_notes": "DRAFT ONLY. Not a diagnosis or test order.",
        "approval_status": "draft",
        "content_version": "test",
        "source_title": "Synthetic test source",
        "source_code": "TEST-SOURCE",
        "guideline_source_id": "source-1",
        "evidence_excerpt_ids": [excerpt_id],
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


class FakeIndex:
    records = [{
        "excerpt_id": "ex-1",
        "source_id": "source-1",
        "source_code": "TEST-SOURCE",
        "source_title": "Synthetic test source",
        "jurisdiction": "BD",
        "review_status": "pending_review",
        "source_review_status": "pending_review",
        "rights_review_status": "no_rights_record",
        "metadata_status": "registered_database_source",
        "origin_type": "local_database_staging",
        "page_reference": "https://example.invalid/guideline#page=1",
        "source_url": "https://example.invalid/guideline",
    }]
    by_excerpt_id = {"ex-1": [0]}
    record_count = 1

    def retrieve_linked_evidence(self, rule, *, top_k=3, retrieval="auto"):
        return ([{
            "excerpt_id": "ex-1",
            "excerpt_ids": ["ex-1"],
            "text": "Synthetic test evidence states FPG and HbA1c are screening options.",
            "checksum_sha256": "abc",
            "sources": [{"source_code": "TEST-SOURCE"}],
        }], "tfidf_fallback", [], [])


class FeatureSimulatorTests(unittest.TestCase):
    def test_load_synthetic_feature_file_and_derive_verified_flags(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "case.json"
            path.write_text(json.dumps({
                "synthetic_only": True,
                "case_id": "diabetes-sample",
                "evaluation_date": "2026-12-18",
                "patient_context": {
                    "age": 45,
                    "bmi": 26.5,
                    "known_diabetes": False,
                },
                "verified_measurements_complete": True,
                "verified_measurements": {
                    "fasting_glucose": {
                        "value": 5.4, "unit": "mmol/L",
                        "date": "2026-11-01", "verified": True,
                    }
                },
            }), encoding="utf-8")
            case_id, context, eval_date = load_feature_case(path)
        self.assertEqual(case_id, "diabetes-sample")
        self.assertEqual(eval_date, date(2026, 12, 18))
        self.assertTrue(context["has_verified_fasting_glucose"])
        self.assertEqual(context["days_since_latest_verified_fasting_glucose"], 47)
        self.assertFalse(context["has_verified_hba1c"])

    def test_unverified_measurement_does_not_count_as_verified(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "case.json"
            path.write_text(json.dumps({
                "synthetic_only": True,
                "patient_context": {"age": 45, "known_diabetes": False},
                "verified_measurements_complete": True,
                "verified_measurements": {
                    "hba1c": {"value": 6.1, "unit": "%", "date": "2026-11-01", "verified": False}
                },
            }), encoding="utf-8")
            _, context, _ = load_feature_case(path)
        self.assertFalse(context["has_verified_hba1c"])

    def test_missing_measurement_completeness_leaves_unknown_flag_missing(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "case.json"
            path.write_text(json.dumps({
                "synthetic_only": True,
                "patient_context": {"age": 45, "known_diabetes": False},
            }), encoding="utf-8")
            _, context, _ = load_feature_case(path)
        self.assertNotIn("has_verified_hba1c", context)

    def test_non_synthetic_payload_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "case.json"
            path.write_text(json.dumps({
                "synthetic_only": False, "patient_context": {"age": 45}
            }), encoding="utf-8")
            with self.assertRaises(FeatureSimulationError):
                load_feature_case(path)

    def test_unknown_feature_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "case.json"
            path.write_text(json.dumps({
                "synthetic_only": True,
                "patient_context": {"age": 45, "patient_name": "not allowed"},
            }), encoding="utf-8")
            with self.assertRaises(FeatureSimulationError):
                load_feature_case(path)

    def test_boolean_feature_must_be_boolean(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "case.json"
            path.write_text(json.dumps({
                "synthetic_only": True,
                "patient_context": {"age": 45, "known_diabetes": "false"},
            }), encoding="utf-8")
            with self.assertRaises(FeatureSimulationError):
                load_feature_case(path)

    def test_future_measurement_date_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "case.json"
            path.write_text(json.dumps({
                "synthetic_only": True,
                "evaluation_date": "2026-12-18",
                "patient_context": {"age": 45},
                "verified_measurements": {
                    "hba1c": {"value": 6.0, "unit": "%", "date": "2027-01-01", "verified": True}
                },
            }), encoding="utf-8")
            with self.assertRaises(FeatureSimulationError):
                load_feature_case(path)

    def test_future_days_since_value_is_rejected(self):
        with self.assertRaises(FeatureSimulationError):
            from app.dev_rag_feature_simulator import _validate_scalar_context
            _validate_scalar_context({"days_since_latest_verified_hba1c": -1})

    def test_unreviewed_source_is_exposed_with_clear_status(self):
        context = {
            "age": 45,
            "known_diabetes": False,
            "has_verified_fasting_glucose": False,
            "has_verified_hba1c": False,
        }
        result = simulate_features(
            FakeIndex(), [rule_with_evidence()], case_id="synthetic-case",
            context=context, evaluation_date=date(2026, 12, 18),
        )
        self.assertEqual(result["preview_rule_codes"], ["OHN_DM_SCREENING_DGHS_2024"])
        self.assertTrue(result["development_only"])
        source_summary = result["suggestions"][0]["source_status_summary"]
        self.assertTrue(source_summary["contains_unreviewed_or_unknown_material"])
        self.assertIn("no_rights_record", source_summary["rights_review_states"])

    def test_investigation_candidates_are_returned_and_labeled(self):
        context = {
            "age": 45,
            "known_diabetes": False,
            "has_verified_fasting_glucose": False,
            "has_verified_hba1c": False,
        }
        result = simulate_features(
            FakeIndex(), [rule_with_evidence()], case_id="synthetic-case",
            context=context, evaluation_date=date(2026, 12, 18),
        )
        candidate_codes = {x["code"] for x in result["consolidated_investigation_candidates"]}
        self.assertIn("fasting_plasma_glucose", candidate_codes)
        self.assertIn("hba1c", candidate_codes)
        self.assertTrue(result["not_a_test_order"])

    def test_unknown_completion_history_shows_record_check_candidates(self):
        context = {"age": 45, "known_diabetes": False}
        result = simulate_features(
            FakeIndex(), [rule_with_evidence()], case_id="completion-unknown",
            context=context, evaluation_date=date(2026, 12, 18),
        )
        self.assertFalse(result["abstained"])
        self.assertEqual(
            result["suggestions"][0]["match_status"],
            "eligibility_matched_but_test_history_requires_record_check",
        )
        by_code = {x["code"]: x for x in result["consolidated_investigation_candidates"]}
        self.assertEqual(
            by_code["fasting_plasma_glucose"]["completion_status"],
            "unknown_requires_record_check",
        )
        self.assertEqual(
            by_code["hba1c"]["completion_status"],
            "unknown_requires_record_check",
        )
        self.assertIn(
            "ogtt_2_sample", by_code,
            "Untracked guideline alternatives remain visible with a chart-check note.",
        )

    def test_no_exact_linked_evidence_means_no_suggestion(self):
        class MissingIndex(FakeIndex):
            def retrieve_linked_evidence(self, rule, *, top_k=3, retrieval="auto"):
                return [], "none", ["ex-1"], []
        context = {
            "age": 45,
            "known_diabetes": False,
            "has_verified_fasting_glucose": False,
            "has_verified_hba1c": False,
        }
        result = simulate_features(
            MissingIndex(), [rule_with_evidence()], case_id="missing-evidence",
            context=context, evaluation_date=date(2026, 12, 18),
        )
        self.assertTrue(result["abstained"])
        self.assertIn("OHN_DM_SCREENING_DGHS_2024", result["missing_linked_excerpt_ids"])

    def test_development_candidate_access_requires_explicit_acknowledgement(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaises(FeatureSimulationError):
                run_simulation(
                    index_dir=root, rules_path=root/"rules.json", features_path=root/"features.json",
                    retrieval="tfidf", top_k=3, disease_filter=None, allow_unreviewed=False,
                )


if __name__ == "__main__":
    unittest.main()

class CandidateFilteringTests(unittest.TestCase):
    def test_random_plasma_glucose_is_not_suggested_without_symptoms(self):
        from app.dev_rag_feature_simulator import (
            RULE_INVESTIGATION_CANDIDATES, _filter_investigation_candidates,
        )
        candidates = RULE_INVESTIGATION_CANDIDATES["OHN_DM_SCREENING_DGHS_2024"]
        context = {
            "has_verified_fasting_glucose": False,
            "has_verified_hba1c": False,
            "symptom_polyuria": False,
            "symptom_polydipsia": False,
            "symptom_unintentional_weight_loss": False,
        }
        selected, withheld, suppressed = _filter_investigation_candidates(
            "OHN_DM_SCREENING_DGHS_2024", candidates, context,
        )
        self.assertNotIn("random_plasma_glucose", {x["code"] for x in selected})
        self.assertIn("random_plasma_glucose", {x["code"] for x in suppressed})
        self.assertEqual(withheld, [])

    def test_random_plasma_glucose_is_withheld_when_symptom_state_is_unknown(self):
        from app.dev_rag_feature_simulator import (
            RULE_INVESTIGATION_CANDIDATES, _filter_investigation_candidates,
        )
        candidates = RULE_INVESTIGATION_CANDIDATES["OHN_DM_SCREENING_DGHS_2024"]
        context = {"has_verified_fasting_glucose": False, "has_verified_hba1c": False}
        selected, withheld, _ = _filter_investigation_candidates(
            "OHN_DM_SCREENING_DGHS_2024", candidates, context,
        )
        self.assertNotIn("random_plasma_glucose", {x["code"] for x in selected})
        self.assertIn("random_plasma_glucose", {x["code"] for x in withheld})
        row = next(x for x in withheld if x["code"] == "random_plasma_glucose")
        self.assertEqual(row["withheld_reason"], "symptom_status_incomplete")

    def test_kidney_suggestions_only_include_the_unverified_test(self):
        from app.dev_rag_feature_simulator import (
            RULE_INVESTIGATION_CANDIDATES, _filter_investigation_candidates,
        )
        candidates = RULE_INVESTIGATION_CANDIDATES["OHN_CKD_SCREEN_HTN_CVD_KDIGO_2024"]
        context = {
            "has_verified_creatinine": True,
            "has_verified_urine_albumin_creatinine_ratio": False,
        }
        selected, withheld, suppressed = _filter_investigation_candidates(
            "OHN_CKD_SCREEN_HTN_CVD_KDIGO_2024", candidates, context,
        )
        self.assertEqual({x["code"] for x in selected}, {"urine_acr"})
        self.assertEqual({x["code"] for x in suppressed}, {"serum_creatinine_egfr"})
        self.assertEqual(withheld, [])

    def test_missing_completion_flag_is_withheld_not_treated_as_negative(self):
        from app.dev_rag_feature_simulator import (
            RULE_INVESTIGATION_CANDIDATES, _filter_investigation_candidates,
        )
        candidates = RULE_INVESTIGATION_CANDIDATES["OHN_DM_KIDNEY_SCREEN_DGHS_2024"]
        context = {"has_verified_urine_albumin_creatinine_ratio": False}
        selected, withheld, _ = _filter_investigation_candidates(
            "OHN_DM_KIDNEY_SCREEN_DGHS_2024", candidates, context,
        )
        self.assertEqual(
            {x["code"] for x in selected},
            {"urine_acr", "serum_creatinine_egfr"},
        )
        creatinine = next(x for x in selected if x["code"] == "serum_creatinine_egfr")
        self.assertEqual(
            creatinine["completion_status"], "unknown_requires_record_check"
        )
        self.assertEqual(withheld, [])

    def test_annual_lipid_panel_still_shows_when_verified_values_are_outdated(self):
        from app.dev_rag_feature_simulator import (
            RULE_INVESTIGATION_CANDIDATES, _filter_investigation_candidates,
        )
        candidates = RULE_INVESTIGATION_CANDIDATES["OHN_DM_ANNUAL_LIPID_PROTOCOL_DRAFT"]
        context = {
            "has_verified_total_cholesterol": True,
            "has_verified_hdl": True,
            "has_verified_triglycerides": True,
            "has_verified_ldl": True,
            "days_since_latest_verified_hdl": 400,
        }
        selected, withheld, _ = _filter_investigation_candidates(
            "OHN_DM_ANNUAL_LIPID_PROTOCOL_DRAFT", candidates, context,
        )
        self.assertEqual({x["code"] for x in selected}, {"lipid_profile"})
        self.assertEqual(selected[0]["completion_status"], "overdue_by_recorded_date")
        self.assertEqual(withheld, [])

    def test_simulation_returns_only_unverified_kidney_test(self):
        from app.dev_rag_feature_simulator import simulate_features
        rule = rule_with_evidence()
        rule["code"] = "OHN_DM_KIDNEY_SCREEN_DGHS_2024"
        rule["rule_conditions"] = {
            "disease_keys": ["diabetes"],
            "patient_conditions": {
                "all": [
                    {"field": "known_diabetes", "op": "eq", "value": True},
                    {"field": "has_verified_creatinine", "op": "eq", "value": True},
                    {"field": "has_verified_urine_albumin_creatinine_ratio", "op": "eq", "value": False},
                ],
            },
        }
        context = {
            "known_diabetes": True,
            "has_verified_creatinine": True,
            "has_verified_urine_albumin_creatinine_ratio": False,
        }
        result = simulate_features(
            FakeIndex(), [rule], case_id="synthetic-kidney-check",
            context=context, evaluation_date=date(2026, 12, 18), retrieval="tfidf",
        )
        self.assertEqual(result["preview_rule_codes"], ["OHN_DM_KIDNEY_SCREEN_DGHS_2024"])
        self.assertEqual(
            {x["code"] for x in result["consolidated_investigation_candidates"]},
            {"urine_acr"},
        )
        self.assertIn(
            "serum_creatinine_egfr",
            {x["code"] for x in result["suppressed_investigation_candidates"]},
        )
        self.assertTrue(result["not_a_test_order"])


    def test_missing_completion_history_does_not_turn_symptom_gated_rpg_on(self):
        context = {"age": 45, "known_diabetes": False}
        result = simulate_features(
            FakeIndex(), [rule_with_evidence()], case_id="unknown-symptoms",
            context=context, evaluation_date=date(2026, 12, 18),
        )
        self.assertNotIn(
            "random_plasma_glucose",
            {x["code"] for x in result["consolidated_investigation_candidates"]},
        )
        self.assertIn(
            "random_plasma_glucose",
            {x["code"] for x in result["withheld_investigation_candidates"]},
        )

    def test_rule_and_candidate_priority_follow_supplied_disease_scores(self):
        diabetes_rule = rule_with_evidence()
        hypertension_rule = rule_with_evidence(
            code="OHN_HTN_BASELINE_INVESTIGATIONS_NATIONAL_2023",
            excerpt_id="ex-1",
        )
        hypertension_rule["rule_conditions"] = {
            "disease_keys": ["hypertension"],
            "patient_conditions": {
                "all": [
                    {"field": "age", "op": "gte", "value": 18},
                    {"field": "known_hypertension", "op": "eq", "value": True},
                ],
            },
        }
        context = {
            "age": 45,
            "known_diabetes": False,
            "known_hypertension": True,
            "has_verified_fasting_glucose": False,
            "has_verified_hba1c": False,
        }
        result = simulate_features(
            FakeIndex(), [diabetes_rule, hypertension_rule], case_id="risk-priority",
            context=context, evaluation_date=date(2026, 12, 18),
            risk_scores={
                "diabetes": {"score": 0.61, "level": "High"},
                "hypertension": {"score": 0.88, "level": "Very High"},
            },
        )
        self.assertEqual(
            result["suggestions"][0]["code"],
            "OHN_HTN_BASELINE_INVESTIGATIONS_NATIONAL_2023",
        )
        candidates = result["consolidated_investigation_candidates"]
        self.assertEqual(candidates[0]["priority_disease"], "hypertension")
        self.assertEqual(candidates[0]["priority_score"], 0.88)
        self.assertTrue(result["risk_score_priority_enabled"])

    def test_load_risk_scores_accepts_assessment_results(self):
        from app.dev_rag_feature_simulator import load_risk_scores
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "assessment.json"
            path.write_text(json.dumps({
                "results": [
                    {"disease": "diabetes", "risk": 0.82, "level": "Very High"},
                    {"disease": "ckd", "risk": 0.67, "level": "High"},
                ]
            }), encoding="utf-8")
            scores = load_risk_scores(path)
        self.assertEqual(scores["diabetes"]["score"], 0.82)
        self.assertEqual(scores["ckd"]["level"], "High")

    def test_load_risk_scores_rejects_out_of_range_probability(self):
        from app.dev_rag_feature_simulator import load_risk_scores
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "assessment.json"
            path.write_text(json.dumps({
                "results": [{"disease": "diabetes", "risk": 1.2}]
            }), encoding="utf-8")
            with self.assertRaises(FeatureSimulationError):
                load_risk_scores(path)
