
"""Synthetic integration tests for assessment persistence and patient scoping.

Run from backend with: python -m unittest tests.test_assessment_persistence
No trained model is loaded; ML/explanation functions are replaced with deterministic fixtures.
"""
import unittest
from datetime import datetime, timezone

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db import models as _models  # register all mapped tables
from app.db.models import (
    Assessment, AssessmentAnswer, AuditLog, ConsentRecord, PatientMeasurement,
    PatientProfile, Prediction, RecommendationItem, RecommendationSet,
    User, UserProfile,
)
from app.schemas import HealthInput
from app.assessment_schemas import AssessmentCreateRequest
from app.routers import assessments as route
from fastapi import HTTPException


class FakeMLService:
    def predict_all(self, payload):
        results = []
        for index, key in enumerate(route.DISEASES.keys()):
            disease = route.DISEASES[key]
            results.append({
                "disease": key, "name": disease["name"], "guideline": disease.get("guideline", ""),
                "risk": 0.31 + index / 100, "level": "Moderate", "top_factors": [], "recommendations": [],
            })
        return results, ["ALT"], {"model_name": "synthetic-test"}


def fake_explanations(service, payload, **kwargs):
    result = {}
    for key in route.DISEASES:
        result[key] = {
            "method": "Integrated Gradients (test fixture)",
            "attributions": [{
                "feature_code": "BMXBMI", "feature_name": "BMI", "input_value": payload.get("bmi"),
                "direction": "increases", "attribution": 0.02, "percentage_points": 2.0,
            }],
            "top_positive": [{"feature_code": "BMXBMI", "feature_name": "BMI", "input_value": payload.get("bmi"), "direction": "increases", "attribution": 0.02, "percentage_points": 2.0}],
            "top_negative": [],
            "limitations": ["Synthetic test only."],
        }
    return result, None


def fake_guidance(db, disease_key, risk_level, explanation, **kwargs):
    if disease_key != "diabetes":
        return {"status": "no_rule_match", "items": [], "message": "No rule matched."}
    return {
        "status": "approved_evidence_available", "message": "Synthetic approved test fixture.",
        "items": [{
            "code": "synthetic-diabetes-discussion", "category": "clinician_discussion",
            "title": "Discuss observed BMI signal", "explanation": "Synthetic test fixture; not clinical guidance.",
            "safety_notes": "Test only.", "content_version": "test-1",
            "triggering_features": [{"feature_code": "BMXBMI", "feature_name": "BMI", "direction": "increases", "percentage_points": 2.0}],
            "evidence": [{"excerpt_id": "fake-excerpt", "source_id": "fake-source", "source_code": "TEST", "source_title": "Synthetic source", "issuing_organization": "Test", "version": "1", "jurisdiction": "BD", "source_url": None, "section_title": "Test", "page_reference": "1", "language": "en", "excerpt": "Synthetic fixture only.", "retrieval_score": 0.5}],
        }],
    }


class AssessmentPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False, expire_on_commit=False)
        self.db = self.Session()
        self.user = User(email="patient@example.test", password_hash="not-a-real-password-hash", full_name="Synthetic Patient", is_active=True, is_email_verified=True)
        self.db.add(self.user)
        self.db.flush()
        self.profile = UserProfile(user_id=self.user.id, preferred_language="en", country_code="BD")
        self.patient = PatientProfile(user_id=self.user.id, patient_number="OHN-TEST-0001")
        self.db.add_all([self.profile, self.patient])
        self.db.commit()
        self.old_ml = route.get_ml_service
        self.old_explain = route.explain_for_request
        self.old_guidance = route.generate_evidence_guidance
        route.get_ml_service = lambda: FakeMLService()
        route.explain_for_request = fake_explanations
        route.generate_evidence_guidance = fake_guidance

    def tearDown(self):
        route.get_ml_service = self.old_ml
        route.explain_for_request = self.old_explain
        route.generate_evidence_guidance = self.old_guidance
        self.db.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def make_payload(self, **kwargs):
        data = {"age": 42, "sex": 1, "weight": 78, "height": 172, "bmi": 26.4, "systolic_bp": 124, "fasting_glucose": 96}
        data.update(kwargs)
        return AssessmentCreateRequest(health_data=HealthInput(**data), consent_accepted=True, consent_version="screening-data-v1")

    def test_saves_consent_answers_measurements_predictions_and_audit(self):
        response = route.create_assessment(self.make_payload(), None, self.db, self.user)
        assessment_id = response["assessment"]["id"]
        self.assertEqual(response["assessment"]["status"], "completed")
        self.assertEqual(len(response["results"]), 7)
        self.assertEqual(self.db.scalar(select(func.count()).select_from(ConsentRecord)), 1)
        self.assertEqual(self.db.scalar(select(func.count()).select_from(Assessment)), 1)
        self.assertGreater(self.db.scalar(select(func.count()).select_from(AssessmentAnswer)), 0)
        self.assertGreater(self.db.scalar(select(func.count()).select_from(PatientMeasurement)), 0)
        self.assertEqual(self.db.scalar(select(func.count()).select_from(Prediction)), 7)
        self.assertEqual(self.db.scalar(select(func.count()).select_from(RecommendationSet)), 1)
        self.assertEqual(self.db.scalar(select(func.count()).select_from(RecommendationItem)), 1)
        self.assertEqual(self.db.scalar(select(func.count()).select_from(AuditLog)), 1)
        self.assertEqual(self.db.scalar(select(ConsentRecord).limit(1)).status, "granted")
        self.assertEqual(self.db.scalar(select(PatientMeasurement).where(PatientMeasurement.code == "bmi")).verification_status, "unverified")
        detail = route.get_assessment(assessment_id, self.db, self.user)
        self.assertEqual(detail["id"], assessment_id)
        self.assertEqual(len(detail["results"]), 7)
        listed = route.list_assessments(20, self.db, self.user)
        self.assertEqual(listed["count"], 1)

    def test_consent_is_mandatory(self):
        payload = self.make_payload().model_copy(update={"consent_accepted": False})
        with self.assertRaises(HTTPException) as raised:
            route.create_assessment(payload, None, self.db, self.user)
        self.assertEqual(raised.exception.status_code, 400)
        self.assertEqual(self.db.scalar(select(func.count()).select_from(Assessment)), 0)

    def test_other_patient_cannot_read_assessment(self):
        response = route.create_assessment(self.make_payload(), None, self.db, self.user)
        other = User(email="other@example.test", password_hash="x", full_name="Other Patient", is_active=True, is_email_verified=True)
        self.db.add(other); self.db.flush()
        other_profile = PatientProfile(user_id=other.id, patient_number="OHN-TEST-0002")
        self.db.add(other_profile); self.db.commit()
        with self.assertRaises(HTTPException) as raised:
            route.get_assessment(response["assessment"]["id"], self.db, other)
        self.assertEqual(raised.exception.status_code, 404)

    def test_non_finite_values_are_rejected(self):
        payload = self.make_payload(bmi=float("inf"))
        with self.assertRaises(HTTPException) as raised:
            route.create_assessment(payload, None, self.db, self.user)
        self.assertEqual(raised.exception.status_code, 422)
        self.assertEqual(self.db.scalar(select(func.count()).select_from(Assessment)), 0)


if __name__ == "__main__":
    unittest.main()
