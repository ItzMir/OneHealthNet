import unittest
from app.routers.dev_rag_preview import _simulator_context

class SimulatorContextAdapterTests(unittest.TestCase):
    class SimulatorTypes:
        NUMERIC_FIELDS = {"age", "bmi", "fasting_glucose", "creatinine"}
        STRING_FIELDS = {"sex", "smoking_status", "alcohol_use", "physical_activity"}
        BOOLEAN_PREFIXES = (
            "known_", "family_history_", "symptom_",
            "has_verified_", "has_dated_verified_",
        )
        ALLOWED_CONTEXT_FIELDS = {
            "age", "sex", "smoking_status", "alcohol_use", "physical_activity",
            "family_history_diabetes", "latest_verified_creatinine",
            "days_since_latest_verified_creatinine", "has_verified_creatinine",
            "has_dated_verified_creatinine", "chief_concern",
            "medication_history_status", "current_medication_count",
        }

    def test_maps_app_categorical_codes(self):
        cleaned = _simulator_context({
            "age": 58, "sex": 1, "smoking_status": 1, "alcohol_use": 1,
            "physical_activity": 2, "family_history_diabetes": 1,
        }, self.SimulatorTypes)
        self.assertEqual(cleaned["sex"], "male")
        self.assertEqual(cleaned["smoking_status"], "never")
        self.assertEqual(cleaned["alcohol_use"], "none")
        self.assertEqual(cleaned["physical_activity"], "moderate")
        self.assertIs(cleaned["family_history_diabetes"], True)

    def test_unknown_verified_measurement_flags_stay_unknown(self):
        cleaned = _simulator_context({
            "age": 58,
            "has_verified_creatinine": False,
            "has_dated_verified_creatinine": False,
            "latest_verified_creatinine": None,
        }, self.SimulatorTypes)
        self.assertNotIn("has_verified_creatinine", cleaned)
        self.assertNotIn("has_dated_verified_creatinine", cleaned)

    def test_explicit_verified_measurement_is_preserved(self):
        cleaned = _simulator_context({
            "has_verified_creatinine": True,
            "has_dated_verified_creatinine": True,
            "latest_verified_creatinine": 1.0,
            "days_since_latest_verified_creatinine": 12,
        }, self.SimulatorTypes)
        self.assertIs(cleaned["has_verified_creatinine"], True)
        self.assertEqual(cleaned["latest_verified_creatinine"], 1.0)
        self.assertEqual(cleaned["days_since_latest_verified_creatinine"], 12)


    def test_verified_measurement_dates_are_forwarded_as_numeric_context(self):
        cleaned = _simulator_context({
            "has_verified_creatinine": True,
            "has_dated_verified_creatinine": True,
            "latest_verified_creatinine": 1.1,
            "days_since_latest_verified_creatinine": 45,
        }, self.SimulatorTypes)
        self.assertEqual(cleaned["latest_verified_creatinine"], 1.1)
        self.assertEqual(cleaned["days_since_latest_verified_creatinine"], 45)

    def test_unallowlisted_fields_are_not_forwarded(self):
        cleaned = _simulator_context({
            "age": 58,
            "chief_concern": "synthetic only",
            "current_medication_count": 4,
        }, self.SimulatorTypes)
        self.assertEqual(cleaned, {"age": 58})

    def test_free_text_and_medication_fields_are_not_forwarded(self):
        cleaned = _simulator_context({
            "age": 58,
            "chief_concern": "synthetic QA",
            "medication_history_status": "reported",
            "current_medication_count": 2,
        }, self.SimulatorTypes)
        self.assertEqual(cleaned, {"age": 58})

if __name__ == "__main__":
    unittest.main()
