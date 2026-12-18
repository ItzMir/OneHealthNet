"""Synthetic end-to-end tests for deterministic eligibility + rights-gated retrieval.

No real clinical documents, patient records, or external embeddings are used.
"""
import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db import models as _models  # noqa: F401 - register model tables
from app.db.models import (
    GuidelineExcerpt,
    GuidelineExcerptReference,
    GuidelineSource,
    RecommendationDefinition,
)
from app.db.rights_models import GuidelineSourceRights
from app.services.recommendation_engine import generate_evidence_guidance


class SyntheticRagPipelineTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)

        self.source = GuidelineSource(
            source_code="SYNTHETIC-RAG-001",
            title="Synthetic diabetes screening reference",
            issuing_organization="Synthetic Test Publisher",
            version="test-version-1",
            jurisdiction="BD",
            source_url="https://example.test/synthetic-guideline",
            license_note="Synthetic fixture only; not a real publication.",
            reuse_permission_status="pending_verification",
            review_status="approved",
        )
        self.db.add(self.source)
        self.db.flush()

        self.rights = GuidelineSourceRights(
            guideline_source_id=self.source.id,
            rights_basis="creative_commons",
            license_identifier="CC-BY-NC-SA-4.0",
            rights_review_status="verified_limited",
            verified_deployment_context="noncommercial_public_benefit",
            third_party_material_status="reviewed_no_exclusions",
            activity_permissions_json={
                "internal_retrieval": "allowed",
                "excerpt_display": "allowed",
            },
        )
        self.db.add(self.rights)
        self.db.flush()

        excerpt_text = (
            "Type 2 diabetes screening reference: HbA1c is a laboratory measurement "
            "that may be discussed with a qualified healthcare professional. "
            "This synthetic passage exists only to test retrieval and citation handling."
        )
        self.excerpt = GuidelineExcerpt(
            guideline_source_id=self.source.id,
            section_title="Synthetic HbA1c discussion section",
            page_reference="https://example.test/synthetic-guideline#page=12",
            language="en",
            excerpt_text=excerpt_text,
            checksum_sha256="synthetic-checksum-001",
            review_status="approved",
        )
        self.db.add(self.excerpt)
        self.db.flush()
        self.db.add(GuidelineExcerptReference(
            excerpt_id=self.excerpt.id,
            page_reference="https://example.test/synthetic-guideline#page=12",
            section_title="Synthetic HbA1c discussion section",
            language="en",
        ))

        self.rule = RecommendationDefinition(
            code="SYNTHETIC-DIABETES-HBA1C-DISCUSSION",
            category="lab_test_discussion",
            title_en="Discuss HbA1c with a clinician",
            explanation_en="The structured context matched this synthetic test rule.",
            rule_conditions={
                "disease_keys": ["diabetes"],
                "patient_conditions": {
                    "all": [
                        {"field": "age", "op": "gte", "value": 18},
                        {"field": "has_verified_hba1c", "op": "eq", "value": False},
                    ]
                },
            },
            guideline_source_id=self.source.id,
            evidence_excerpt_ids=[self.excerpt.id],
            safety_notes="Synthetic test only. This is not clinical guidance or a test order.",
            approval_status="approved",
            content_version="synthetic-1",
        )
        self.db.add(self.rule)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def run_guidance(self, context, explanation=None):
        with patch("app.services.source_rights.current_deployment_context", return_value="noncommercial_public_benefit"):
            return generate_evidence_guidance(
                self.db,
                "diabetes",
                "High",
                explanation or {},
                health_data=context,
                language="en",
                country_code="BD",
            )

    def test_eligible_patient_gets_exact_approved_evidence_and_provenance(self):
        result = self.run_guidance({
            "age": 45,
            "has_verified_hba1c": False,
        })
        self.assertEqual(result["status"], "approved_evidence_available")
        self.assertEqual(len(result["items"]), 1)
        item = result["items"][0]
        self.assertEqual(item["code"], self.rule.code)
        self.assertEqual(len(item["evidence"]), 1)
        evidence = item["evidence"][0]
        self.assertEqual(evidence["excerpt_id"], self.excerpt.id)
        self.assertEqual(evidence["source_id"], self.source.id)
        self.assertEqual(evidence["reference_count"], 1)
        self.assertEqual(
            evidence["references"][0]["page_reference"],
            "https://example.test/synthetic-guideline#page=12",
        )
        self.assertFalse(item["triggering_features"])
        self.assertTrue(item["not_a_test_order"])

    def test_missing_or_failed_patient_condition_produces_no_suggestion(self):
        result = self.run_guidance({"age": 17, "has_verified_hba1c": False})
        self.assertEqual(result["status"], "no_rule_match")
        self.assertEqual(result["items"], [])

        missing = self.run_guidance({"age": 45})
        self.assertEqual(missing["status"], "no_rule_match")
        self.assertEqual(missing["items"], [])

    def test_deployment_context_mismatch_blocks_retrieval_even_when_rule_matches(self):
        with patch("app.services.source_rights.current_deployment_context", return_value="commercial"):
            result = generate_evidence_guidance(
                self.db,
                "diabetes",
                "High",
                {},
                health_data={"age": 45, "has_verified_hba1c": False},
                country_code="BD",
            )
        self.assertEqual(result["status"], "missing_approved_evidence")
        self.assertEqual(result["items"], [])

    def test_pending_excerpt_is_not_retrieved(self):
        self.excerpt.review_status = "pending_review"
        self.db.commit()
        result = self.run_guidance({"age": 45, "has_verified_hba1c": False})
        self.assertEqual(result["status"], "missing_approved_evidence")
        self.assertEqual(result["items"], [])

    def test_unapproved_rule_is_not_retrieved(self):
        self.rule.approval_status = "draft"
        self.db.commit()
        result = self.run_guidance({"age": 45, "has_verified_hba1c": False})
        self.assertEqual(result["status"], "no_approved_rules")
        self.assertEqual(result["items"], [])


    def test_recent_verified_measurement_suppresses_repeat_topic(self):
        # Let the duplicate guard (rather than the ordinary "no verified
        # HbA1c" eligibility condition) decide this synthetic scenario.
        updated_conditions = dict(self.rule.rule_conditions)
        updated_conditions["patient_conditions"] = {
            "field": "age", "op": "gte", "value": 18,
        }
        updated_conditions["duplicate_measurements"] = [
            {"code": "hba1c", "freshness_days": 180}
        ]
        self.rule.rule_conditions = updated_conditions
        self.db.commit()
        result = self.run_guidance({
            "age": 45,
            "has_verified_hba1c": True,
            "has_dated_verified_hba1c": True,
            "days_since_latest_verified_hba1c": 30,
        })
        self.assertEqual(result["status"], "suppressed_by_measurement_guard")
        self.assertEqual(result["items"], [])

    def test_old_verified_measurement_allows_topic_after_configured_freshness(self):
        # Let the duplicate guard (rather than the ordinary "no verified
        # HbA1c" eligibility condition) decide this synthetic scenario.
        updated_conditions = dict(self.rule.rule_conditions)
        updated_conditions["patient_conditions"] = {
            "field": "age", "op": "gte", "value": 18,
        }
        updated_conditions["duplicate_measurements"] = [
            {"code": "hba1c", "freshness_days": 180}
        ]
        self.rule.rule_conditions = updated_conditions
        self.db.commit()
        result = self.run_guidance({
            "age": 45,
            "has_verified_hba1c": True,
            "has_dated_verified_hba1c": True,
            "days_since_latest_verified_hba1c": 365,
        })
        self.assertEqual(result["status"], "approved_evidence_available")
        self.assertEqual(len(result["items"]), 1)

    def test_undated_or_future_verified_measurement_suppresses_repeat_topic(self):
        # Let the duplicate guard (rather than the ordinary "no verified
        # HbA1c" eligibility condition) decide this synthetic scenario.
        updated_conditions = dict(self.rule.rule_conditions)
        updated_conditions["patient_conditions"] = {
            "field": "age", "op": "gte", "value": 18,
        }
        updated_conditions["duplicate_measurements"] = [
            {"code": "hba1c", "freshness_days": 180}
        ]
        self.rule.rule_conditions = updated_conditions
        self.db.commit()
        undated = self.run_guidance({
            "age": 45,
            "has_verified_hba1c": True,
            "has_dated_verified_hba1c": False,
            "days_since_latest_verified_hba1c": None,
        })
        self.assertEqual(undated["status"], "suppressed_by_measurement_guard")

        future_dated = self.run_guidance({
            "age": 45,
            "has_verified_hba1c": True,
            "has_dated_verified_hba1c": True,
            "days_since_latest_verified_hba1c": None,
        })
        self.assertEqual(future_dated["status"], "suppressed_by_measurement_guard")



if __name__ == "__main__":
    unittest.main()
