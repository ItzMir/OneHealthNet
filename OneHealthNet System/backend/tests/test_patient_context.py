import unittest
from datetime import datetime, timezone, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db import models  # noqa: F401
from app.db.models import User, PatientProfile, PatientMeasurement
from app.services.patient_context import build_patient_rule_context


class PatientContextTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        user = User(email="context@example.test", password_hash="x", full_name="Synthetic", is_active=True)
        self.db.add(user)
        self.db.flush()
        self.patient = PatientProfile(user_id=user.id, patient_number="OHN-CONTEXT-1")
        self.db.add(self.patient)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_only_explicit_structured_history_is_exposed(self):
        context = build_patient_rule_context(
            self.db, self.patient.id,
            {"age": 44, "email": "must-not-pass@example.test"},
            medical_history={"diagnosed_conditions": ["type 2 diabetes"]},
            symptoms={"polyuria": True, "arbitrary_free_text": "private note"},
        )
        self.assertEqual(context["known_diabetes"], True)
        self.assertIsNone(context["known_hypertension"])
        self.assertTrue(context["symptom_polyuria"])
        self.assertNotIn("email", context)
        self.assertNotIn("arbitrary_free_text", context)

    def test_only_verified_measurements_populate_longitudinal_context(self):
        now = datetime.now(timezone.utc)
        self.db.add_all([
            PatientMeasurement(
                patient_id=self.patient.id, entered_by_user_id=self.patient.user_id,
                code="hba1c", value=6.1, unit="%", source="patient",
                verification_status="unverified", measured_at=now - timedelta(days=7),
            ),
            PatientMeasurement(
                patient_id=self.patient.id, entered_by_user_id=self.patient.user_id,
                code="hba1c", value=5.8, unit="%", source="clinician",
                verification_status="verified", measured_at=now - timedelta(days=45),
            ),
        ])
        self.db.commit()
        context = build_patient_rule_context(self.db, self.patient.id, {}, now=now)
        self.assertTrue(context["has_verified_hba1c"])
        self.assertEqual(context["latest_verified_hba1c"], 5.8)
        self.assertEqual(context["days_since_latest_verified_hba1c"], 45)


    def test_medication_context_is_aggregate_only_and_preserves_reported_status(self):
        context = build_patient_rule_context(
            self.db, self.patient.id, {},
            family_history={"heart_disease": True, "kidney_disease": False},
            medication_history_status="reported",
            medication_history=[
                {"medication_name": "Private medicine A", "status": "current", "dose": "private"},
                {"medication_name": "Private medicine B", "status": "discontinued"},
                {"medication_name": "Private medicine C", "status": "historical"},
            ],
        )
        self.assertEqual(context["medication_history_status"], "reported")
        self.assertEqual(context["current_medication_count"], 1)
        self.assertEqual(context["discontinued_medication_count"], 1)
        self.assertEqual(context["historical_medication_count"], 1)
        self.assertTrue(context["has_current_medications"])
        self.assertTrue(context["family_history_heart_disease"])
        self.assertFalse(context["family_history_kidney_disease"])

    def test_structured_family_history_diabetes_maps_to_allowlisted_context(self):
        context = build_patient_rule_context(
            self.db, self.patient.id, {},
            family_history={"diabetes": True},
        )
        self.assertTrue(context["family_history_diabetes"])

        self.assertNotIn("medication_history", context)
        self.assertNotIn("medication_name", context)
        self.assertNotIn("Private medicine A", str(context))

    def test_none_reported_medications_is_not_the_same_as_not_provided(self):
        none_reported = build_patient_rule_context(
            self.db, self.patient.id, {},
            medication_history_status="none_reported",
            medication_history=[],
        )
        not_provided = build_patient_rule_context(
            self.db, self.patient.id, {},
            medication_history_status="not_provided",
            medication_history=[],
        )
        self.assertEqual(none_reported["medication_history_status"], "none_reported")
        self.assertEqual(not_provided["medication_history_status"], "not_provided")
        self.assertFalse(none_reported["has_current_medications"])
        self.assertEqual(none_reported["current_medication_count"], 0)
        self.assertIsNone(not_provided["has_current_medications"])
        self.assertIsNone(not_provided["current_medication_count"])



if __name__ == "__main__":
    unittest.main()
