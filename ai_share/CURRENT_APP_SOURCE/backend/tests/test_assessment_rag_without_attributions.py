"""Regression test: clinical rules still run if model explanations fail."""
import unittest

from app.routers import assessments as route


class AssessmentRagWithoutAttributionsTests(unittest.TestCase):
    def setUp(self):
        # Reuse the synthetic persistence fixture without exposing its TestCase
        # class as a module global (which would make unittest rediscover it).
        from tests.test_assessment_persistence import AssessmentPersistenceTests
        self.fixture = AssessmentPersistenceTests()
        self.fixture.setUp()
        self.db = self.fixture.db
        self.user = self.fixture.user

    def tearDown(self):
        self.fixture.tearDown()

    def test_rag_is_invoked_when_attributions_are_unavailable(self):
        calls = []

        def no_attributions(service, payload, **kwargs):
            return {}, "Synthetic attribution failure"

        def record_guidance(db, disease_key, risk_level, explanation, **kwargs):
            calls.append((disease_key, explanation, kwargs.get("health_data")))
            return {"status": "no_rule_match", "items": [], "message": "No test fixture rule matched."}

        route.explain_for_request = no_attributions
        route.generate_evidence_guidance = record_guidance
        response = route.create_assessment(self.fixture.make_payload(), None, self.db, self.user)

        self.assertEqual(len(calls), 7)
        self.assertTrue(all(isinstance(row[2], dict) for row in calls))
        self.assertTrue(all("attributions" not in row[1] for row in calls))
        self.assertEqual(response["explainability_warning"], "Synthetic attribution failure")
        self.assertTrue(all(
            row["evidence_guidance"]["status"] != "attribution_unavailable"
            for row in response["results"]
        ))


if __name__ == "__main__":
    unittest.main()
