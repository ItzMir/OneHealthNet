import json
import tempfile
import unittest
from pathlib import Path

from app.dev_rag_pipeline import (
    _manifest_document,
    _rrf_scores,
    _validate_scenarios,
    chunk_page_text,
    stable_source_code,
)


class DevelopmentRagPipelineTests(unittest.TestCase):
    def test_chunking_preserves_content_and_is_bounded(self):
        text = ("Clinical passage about screening and evaluation. " * 90).strip()
        chunks = chunk_page_text(text, max_chars=500, overlap=80)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(40 <= len(chunk) <= 501 for chunk in chunks))
        self.assertIn("Clinical passage", " ".join(chunks))

    def test_short_or_empty_pdf_page_is_not_indexed(self):
        self.assertEqual(chunk_page_text("Only a few words."), [])

    def test_invalid_chunk_parameters_are_rejected(self):
        with self.assertRaises(ValueError):
            chunk_page_text("A" * 500, max_chars=300)
        with self.assertRaises(ValueError):
            chunk_page_text("A" * 500, max_chars=600, overlap=400)

    def test_source_code_is_stable(self):
        self.assertEqual(stable_source_code("WHO PEN.pdf"), stable_source_code("WHO PEN.pdf"))
        self.assertTrue(stable_source_code("WHO PEN.pdf").startswith("LOCAL_"))

    def test_manifest_row_preserves_page_reference_and_is_marked_development_only(self):
        row = _manifest_document(
            {
                "source_code": "WHO-PEN-2020",
                "title": "WHO PEN",
                "issuing_organization": "World Health Organization",
                "version": "2020",
                "jurisdiction": "GLOBAL",
                "source_url": "https://example.test/who-pen.pdf",
            },
            {
                "excerpt_text": "A sufficiently long synthetic passage used to verify manifest parsing and source provenance.",
                "page_reference": "https://example.test/who-pen.pdf#page=7",
                "section_title": "Risk assessment",
                "language": "en",
            },
            "manifest.json",
            0,
        )
        self.assertEqual(row["source_code"], "WHO-PEN-2020")
        self.assertEqual(row["page_reference"], "https://example.test/who-pen.pdf#page=7")
        self.assertTrue(row["development_only"])
        self.assertEqual(row["review_status"], "pending_review")

    def test_rrf_combines_two_rankings(self):
        scores = _rrf_scores([[0, 1, 2], [1, 2, 0]])
        self.assertGreater(scores[1], scores[0])
        self.assertGreater(scores[0], 0)

    def test_tfidf_retrieval_ranks_relevant_passage_first(self):
        from app.dev_rag_pipeline import _rank
        docs = [
            {"section_title": "Glycaemic assessment", "text": "HbA1c is a blood test used to assess average blood glucose."},
            {"section_title": "Blood pressure", "text": "Blood pressure is recorded using systolic and diastolic measurements."},
        ]
        results, method = _rank("HbA1c blood glucose test", docs, None, None, 2)
        self.assertEqual(method, "tfidf_fallback")
        self.assertEqual(results[0]["section_title"], "Glycaemic assessment")

    def test_tfidf_abstains_when_there_is_no_lexical_match(self):
        from app.dev_rag_pipeline import _rank
        docs = [{"section_title": "Blood pressure", "text": "Systolic and diastolic measurements."}]
        results, method = _rank("quasar-velvet-unknown-token", docs, None, None, 3)
        self.assertEqual(results, [])
        self.assertEqual(method, "tfidf_no_match")

    def _scenario_file(self, directory, case):
        path = Path(directory) / "scenarios.json"
        path.write_text(json.dumps({"synthetic_only": True, "cases": [case]}), encoding="utf-8")
        return path

    def test_synthetic_case_requires_allowlisted_scalar_context(self):
        case = {
            "case_id": "synthetic-diabetes-01",
            "disease_key": "diabetes",
            "risk_level": "High",
            "patient_context": {"age": 45, "has_verified_hba1c": False},
        }
        with tempfile.TemporaryDirectory() as directory:
            path = self._scenario_file(directory, case)
            checked = _validate_scenarios(path)
        self.assertEqual(checked[0]["case_id"], case["case_id"])

    def test_scenario_rejects_identifying_context_fields(self):
        case = {
            "case_id": "synthetic-diabetes-02",
            "disease_key": "diabetes",
            "risk_level": "High",
            "patient_context": {"age": 45, "patient_id": "not-a-real-id"},
        }
        with tempfile.TemporaryDirectory() as directory:
            path = self._scenario_file(directory, case)
            with self.assertRaises(ValueError):
                _validate_scenarios(path)

    def test_scenario_requires_synthetic_only_marker(self):
        case = {
            "case_id": "synthetic-diabetes-03",
            "disease_key": "diabetes",
            "risk_level": "High",
            "patient_context": {"age": 45},
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scenarios.json"
            path.write_text(json.dumps({"synthetic_only": False, "cases": [case]}), encoding="utf-8")
            with self.assertRaises(ValueError):
                _validate_scenarios(path)


if __name__ == "__main__":
    unittest.main()
