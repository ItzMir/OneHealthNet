import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.services.recommendation_engine import (
    _validate_patient_conditions,
    _evaluate_patient_conditions,
    _match_attribution_rule,
    _verified_measurement_blocks_duplicate,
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


    def test_duplicate_measurement_guard_validation_and_fail_closed(self):
        rule = self.base_rule(duplicate_measurements=[{"code": "hba1c", "freshness_days": 180}])
        self.assertTrue(validate_recommendation_rule(rule))
        self.assertFalse(validate_recommendation_rule(
            self.base_rule(duplicate_measurements=[{"code": "email", "freshness_days": 180}])
        ))
        self.assertFalse(validate_recommendation_rule(
            self.base_rule(duplicate_measurements=[{"code": "hba1c", "freshness_days": 0}])
        ))
        self.assertFalse(validate_recommendation_rule(
            self.base_rule(duplicate_measurements=[{"code": "hba1c", "freshness_days": True}])
        ))
        self.assertFalse(validate_recommendation_rule(
            self.base_rule(duplicate_measurements=[{"code": "hba1c", "freshness_days": 180, "extra": 1}])
        ))

    def test_duplicate_measurement_guard_uses_only_verified_dated_measurements(self):
        rule = self.base_rule(duplicate_measurements=[{"code": "hba1c", "freshness_days": 180}])
        self.assertTrue(_verified_measurement_blocks_duplicate(rule, {
            "has_verified_hba1c": True,
            "has_dated_verified_hba1c": True,
            "days_since_latest_verified_hba1c": 30,
        }))
        self.assertFalse(_verified_measurement_blocks_duplicate(rule, {
            "has_verified_hba1c": True,
            "has_dated_verified_hba1c": True,
            "days_since_latest_verified_hba1c": 400,
        }))
        self.assertFalse(_verified_measurement_blocks_duplicate(rule, {
            "has_verified_hba1c": False,
            "has_dated_verified_hba1c": False,
            "days_since_latest_verified_hba1c": None,
        }))
        self.assertTrue(_verified_measurement_blocks_duplicate(rule, {
            "has_verified_hba1c": True,
            "has_dated_verified_hba1c": False,
            "days_since_latest_verified_hba1c": None,
        }))
        # A future/invalid timestamp yields no days-since value and fails closed.
        self.assertTrue(_verified_measurement_blocks_duplicate(rule, {
            "has_verified_hba1c": True,
            "has_dated_verified_hba1c": True,
            "days_since_latest_verified_hba1c": None,
        }))

    def test_rule_without_duplicate_guard_is_unchanged(self):
        rule = self.base_rule()
        self.assertFalse(_verified_measurement_blocks_duplicate(rule, {}))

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
