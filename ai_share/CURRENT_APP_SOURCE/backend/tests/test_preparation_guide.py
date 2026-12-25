import sys
import types
import unittest
from types import SimpleNamespace

# The patch bundle is intentionally partial; on an installed project, import the real modules.
try:
    import app.core.config  # noqa: F401
except ModuleNotFoundError:
    core_module = types.ModuleType("app.core")
    config_module = types.ModuleType("app.core.config")
    config_module.get_settings = lambda: SimpleNamespace(LLM_ENABLED=False)
    diseases_module = types.ModuleType("app.diseases_meta")
    diseases_module.DISEASES = {
        "diabetes": {"name": "Type 2 Diabetes"},
        "hypertension": {"name": "Hypertension"},
    }
    sys.modules["app.core"] = core_module
    sys.modules["app.core.config"] = config_module
    sys.modules["app.diseases_meta"] = diseases_module

from app.services.preparation_guide import (
    build_patient_context, build_static_fallback, generate_personalized_preparation_guide,
    validate_generated_guide,
)


class PreparationGuideTests(unittest.TestCase):
    def test_context_excludes_identifiers_free_text_and_medication_names(self):
        assessment = SimpleNamespace(
            input_snapshot={"age": 58, "sex": 1, "bmi": 27.3, "fasting_glucose": 112},
            symptoms_json={"fatigue": True, "unlisted_symptom": True},
            medical_history_json={"hypertension": True, "unknown_condition": True},
            family_history_json={"heart_disease": False},
            medication_history_json={"status": "reported", "entries": [{"medication_name": "SECRET-MED", "status": "current"}]},
            language="en", chief_concern="SECRET FREE TEXT", id="SECRET-ID", patient_id="SECRET-PATIENT",
        )
        predictions = [SimpleNamespace(
            disease_key="diabetes", risk_level="Moderate", probability=0.36,
            explanation_json={"explanation": {
                "top_positive": [{"feature_name": "Fasting glucose", "direction": "increases"}],
                "top_negative": [{"feature_name": "Physical activity", "direction": "decreases"}],
            }},
        )]
        context = build_patient_context(assessment, predictions)
        encoded = repr(context)
        self.assertEqual(context["measurements"]["age"], 58.0)
        self.assertEqual(context["screening_estimates"][0]["probability_percent"], 36.0)
        self.assertEqual(context["screening_estimates"][0]["model_signals"][0]["feature"], "Fasting glucose")
        self.assertEqual(context["medical_history_flags"], {"hypertension": True})
        self.assertEqual(context["symptoms_reported"], ["fatigue"])
        self.assertEqual(context["medication_entry_count"], 1)
        for secret in ("SECRET-MED", "SECRET FREE TEXT", "SECRET-ID", "SECRET-PATIENT"):
            self.assertNotIn(secret, encoded)

    def test_static_fallback_is_available(self):
        guide = build_static_fallback({"not_entered": ["HbA1c"], "measurements": {"age": 50}}, "disabled", "Local model disabled.")
        self.assertFalse(guide["ai_generated"])
        self.assertTrue(guide["patient_visible"])
        self.assertTrue(guide["preparation_tips"])
        self.assertTrue(guide["questions_for_clinician"])
        self.assertTrue(guide["context_summary"])
        self.assertEqual(guide["not_entered"], ["HbA1c"])

    def test_remote_llm_url_is_rejected_without_network_call(self):
        assessment = SimpleNamespace(
            input_snapshot={"age": 52}, symptoms_json={}, medical_history_json={},
            family_history_json={}, medication_history_json={}, language="en",
        )
        settings = SimpleNamespace(
            LLM_ENABLED=True, LLM_PROVIDER="ollama", LLM_BASE_URL="https://example.com",
            LLM_MODEL="qwen3.5:9b", LLM_NUM_PREDICT=256, LLM_TIMEOUT_SECONDS=5,
        )
        from unittest.mock import patch
        with patch("app.services.preparation_guide.get_settings", return_value=settings):
            guide = generate_personalized_preparation_guide(assessment, [])
        self.assertEqual(guide["status"], "local_endpoint_required")
        self.assertFalse(guide["ai_generated"])

    def test_output_validation_rejects_medical_directives(self):
        valid = {
            "preparation_tips": ["Bring reports you already have."],
            "bring_to_appointment": ["A dated symptom timeline."],
            "questions_for_clinician": ["Which parts of my history are most relevant?"],
            "overall_overview": "This brief organises the saved screening estimates for discussion.",
            "screening_explanations": [{"disease_key": "diabetes", "explanation": "This screening result reflects information recorded in the assessment."}],
            "context_summary": "Your saved assessment contains some measurements and history details.",
            "why_information_matters": "Dated records help a clinician understand the information being discussed.",
        }
        self.assertIsNotNone(validate_generated_guide(valid))
        self.assertIsNotNone(validate_generated_guide(valid, {"diabetes"}))
        self.assertIsNone(validate_generated_guide(valid, {"diabetes", "hypertension"}))
        numeric = {**valid, "screening_explanations": [{"disease_key": "diabetes", "explanation": "This score is 36 percent."}]}
        self.assertIsNone(validate_generated_guide(numeric))
        unsafe = {**valid, "preparation_tips": ["You should obtain a test tomorrow."]}
        self.assertIsNone(validate_generated_guide(unsafe))

    def test_structured_screening_explanation_required(self):
        valid = {
            "preparation_tips": ["Bring reports you already have."],
            "bring_to_appointment": ["Bring a dated symptom timeline."],
            "questions_for_clinician": ["Which parts of my history are relevant?"],
            "overall_overview": "This page organises the saved screening estimates for discussion.",
            "screening_explanations": [{
                "disease_key": "diabetes",
                "explanation": "This result reflects the information recorded in the assessment and is not a confirmed condition.",
            }],
            "context_summary": "The assessment contains recorded measurements and history details.",
            "why_information_matters": "Dated records help the clinician interpret information in context.",
        }
        self.assertIsNotNone(validate_generated_guide(valid))
        invalid = {**valid, "screening_explanations": [{"disease_key": "unknown", "explanation": "A neutral explanation."}]}
        self.assertIsNone(validate_generated_guide(invalid))


if __name__ == "__main__":
    unittest.main()
