import json
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from app.services import llm_service


class LLMServiceTests(unittest.TestCase):
    def test_empty_context_does_not_call_model(self):
        with patch.object(llm_service, "get_settings", return_value=SimpleNamespace(LLM_ENABLED=True)):
            result = llm_service.attach_patient_explanation_drafts([], "en")
        self.assertEqual(result["status"], "no_approved_evidence")

    def test_nonapproved_guidance_is_not_sent_to_model(self):
        row = {"disease": "diabetes", "evidence_guidance": {"status": "no_approved_rules", "items": []}}
        self.assertEqual(llm_service._collect_grounded_context([row]), [])

    def test_only_approved_context_is_collected(self):
        row = {"disease": "diabetes", "evidence_guidance": {
            "status": "approved_evidence_available",
            "items": [{"title": "Discussion", "explanation": "Clinician approved wording.",
                       "evidence": [{"source_title": "Source", "excerpt": "Approved excerpt."}]}],
        }}
        result = llm_service._collect_grounded_context([row])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["evidence"][0]["excerpt"], "Approved excerpt.")

    def test_json_parser_rejects_prose(self):
        self.assertIsNone(llm_service._parse_json_object("The answer is probably a blood test."))
        self.assertEqual(llm_service._parse_json_object('{"summaries": []}'), {"summaries": []})


if __name__ == "__main__":
    unittest.main()
