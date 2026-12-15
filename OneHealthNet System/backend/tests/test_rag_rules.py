import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.services.recommendation_engine import (
    _validate_patient_conditions,
    _evaluate_patient_conditions,
    _match_attribution_rule,
    validate_recommendation_rule,
    generate_evidence_guidance,
)


class PatientConditionTests(unittest.TestCase):
    def base_rule(self, **updates):
        rule = {
            "disease_keys": ["diabetes"],
            "patient_conditions": {
                "all": [
                    {"field": "age", "op": "gte", "value": 18},
                    {"field": "has_verified_hba1c", "op": "eq", "value": False},
                ]
            },
        }
        rule.update(updates)
        return rule

    def test_age_and_verified_measurement_gate(self):
        rule = self.base_rule()
        self.assertTrue(validate_recommendation_rule(rule))
        self.assertTrue(_evaluate_patient_conditions(rule["patient_conditions"], {
            "age": 41, "has_verified_hba1c": False,
        }))
        self.assertFalse(_evaluate_patient_conditions(rule["patient_conditions"], {
            "age": 17, "has_verified_hba1c": False,
        }))
        self.assertFalse(_evaluate_patient_conditions(rule["patient_conditions"], {
            "age": 41, "has_verified_hba1c": True,
        }))

    def test_attribution_is_optional_for_clinical_rule(self):
        rule = self.base_rule()
        self.assertTrue(validate_recommendation_rule(rule))
        self.assertEqual(_match_attribution_rule(rule, "diabetes", "High", {}) , (True, []))

    def test_attribution_can_be_an_additional_filter(self):
        rule = self.base_rule(
            attribution_features_any=["BMXBMI"],
            attribution_direction="positive",
            minimum_abs_attribution=0.01,
        )
        explanation = {"attributions": [{
            "feature_code": "BMXBMI", "attribution": 0.12, "direction": "increases",
            "feature_name": "BMI",
        }]}
        self.assertTrue(validate_recommendation_rule(rule))
        self.assertTrue(_match_attribution_rule(rule, "diabetes", "High", explanation)[0])
        self.assertFalse(_match_attribution_rule(rule, "diabetes", "High", {})[0])

    def test_any_branch_validation_fails_closed(self):
        rule = {"any": [
            {"field": "age", "op": "gte", "value": 30},
            {"field": "email", "op": "present"},
        ]}
        self.assertFalse(_validate_patient_conditions(rule))

    def test_unknown_field_and_operator_fail_closed(self):
        self.assertFalse(_validate_patient_conditions({"field": "email", "op": "present"}))
        self.assertFalse(_validate_patient_conditions({"field": "age", "op": "execute", "value": 1}))
        self.assertFalse(_validate_patient_conditions({"field": "age", "op": ["gte"], "value": 1}))
        self.assertFalse(_validate_patient_conditions({"field": "age", "op": "gte", "value": {"x": 1}}))
        self.assertFalse(_evaluate_patient_conditions({"field": "age", "op": "gte", "value": 30}, {"age": None}))

    def test_empty_patient_conditions_are_not_approvable(self):
        self.assertFalse(validate_recommendation_rule({
            "disease_keys": ["diabetes"], "patient_conditions": {},
        }))

    def test_risk_level_filter(self):
        rule = self.base_rule(risk_levels_any=["High", "Very High"])
        self.assertTrue(_match_attribution_rule(rule, "diabetes", "High", {})[0])
        self.assertFalse(_match_attribution_rule(rule, "diabetes", "Moderate", {})[0])
        self.assertFalse(validate_recommendation_rule(self.base_rule(risk_levels_any=[["High"]])))

    def test_empty_knowledge_base_abstains(self):
        class EmptyResult:
            def all(self):
                return []
        class EmptyDB:
            def scalars(self, statement):
                return EmptyResult()
        result = generate_evidence_guidance(EmptyDB(), "diabetes", "High", {}, health_data={})
        self.assertEqual(result["status"], "no_approved_rules")
        self.assertEqual(result["items"], [])
        self.assertIn("No clinician-approved", result["message"])


if __name__ == "__main__":
    unittest.main()
