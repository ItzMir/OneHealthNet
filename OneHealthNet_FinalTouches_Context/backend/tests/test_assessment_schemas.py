import unittest
from pydantic import ValidationError

from app.assessment_schemas import AssessmentCreateRequest


class AssessmentSchemaTests(unittest.TestCase):
    def base_payload(self, **updates):
        payload = {
            "health_data": {"age": 42, "sex": 1},
            "consent_accepted": True,
            "consent_version": "screening-data-v1",
        }
        payload.update(updates)
        return payload

    def test_supported_tristate_history_flags_are_accepted(self):
        payload = AssessmentCreateRequest(**self.base_payload(
            symptoms={"fatigue": True, "headache": None},
            medical_history={"diabetes": False, "ckd": True},
            family_history={"heart_disease": True},
        ))
        self.assertIs(payload.symptoms["fatigue"], True)
        self.assertIs(payload.symptoms["headache"], None)
        self.assertIs(payload.medical_history["diabetes"], False)

    def test_unknown_structured_history_field_is_rejected(self):
        with self.assertRaises(ValidationError):
            AssessmentCreateRequest(**self.base_payload(symptoms={"free_text_symptom": True}))

    def test_reported_medication_status_requires_an_entry(self):
        with self.assertRaises(ValidationError):
            AssessmentCreateRequest(**self.base_payload(medication_history_status="reported"))

    def test_medication_entry_status_and_dates_are_validated(self):
        with self.assertRaises(ValidationError):
            AssessmentCreateRequest(**self.base_payload(
                medication_history_status="reported",
                medication_history=[{
                    "medication_name": "Example",
                    "status": "current",
                    "ended_on": "2026-01-01",
                }],
            ))

    def test_medication_end_date_cannot_precede_start_date(self):
        with self.assertRaises(ValidationError):
            AssessmentCreateRequest(**self.base_payload(
                medication_history_status="reported",
                medication_history=[{
                    "medication_name": "Example",
                    "status": "discontinued",
                    "started_on": "2026-02-01",
                    "ended_on": "2026-01-01",
                }],
            ))

    def test_not_reported_medication_status_cannot_carry_entries(self):
        with self.assertRaises(ValidationError):
            AssessmentCreateRequest(**self.base_payload(
                medication_history_status="none_reported",
                medication_history=[{"medication_name": "Example", "status": "historical"}],
            ))


if __name__ == "__main__":
    unittest.main()
