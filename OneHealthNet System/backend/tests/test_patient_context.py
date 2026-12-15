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


if __name__ == "__main__":
    unittest.main()
