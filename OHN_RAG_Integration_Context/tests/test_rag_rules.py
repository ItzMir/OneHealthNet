import unittest
from types import SimpleNamespace

from app.services.recommendation_engine import (
    _validate_patient_conditions, _evaluate_patient_conditions, _match_attribution_rule,
    generate_evidence_guidance,
)


class PatientConditionTests(unittest.TestCase):
    def test_age_and_measurement_gate(self):
        rule={"all":[{"field":"age","op":"gte","value":30},
                     {"field":"hba1c","op":"missing"}]}
        self.assertTrue(_validate_patient_conditions(rule))
        self.assertTrue(_evaluate_patient_conditions(rule,{"age":41,"hba1c":None}))
        self.assertFalse(_evaluate_patient_conditions(rule,{"age":25,"hba1c":None}))
        self.assertFalse(_evaluate_patient_conditions(rule,{"age":41,"hba1c":6.1}))

    def test_unknown_field_and_operator_fail_closed(self):
        self.assertFalse(_validate_patient_conditions({"field":"email","op":"present"}))
        self.assertFalse(_validate_patient_conditions({"field":"age","op":"execute","value":1}))
        self.assertFalse(_evaluate_patient_conditions({"field":"age","op":"gte","value":30},{"age":None}))

    def test_any_condition(self):
        rule={"any":[{"field":"systolic_bp","op":"gte","value":140},
                     {"field":"diastolic_bp","op":"gte","value":90}]}
        self.assertTrue(_evaluate_patient_conditions(rule,{"systolic_bp":130,"diastolic_bp":94}))
        self.assertFalse(_evaluate_patient_conditions(rule,{"systolic_bp":120,"diastolic_bp":80}))

    def test_empty_knowledge_base_abstains(self):
        class EmptyResult:
            def all(self): return []
        class EmptyDB:
            def scalars(self, statement): return EmptyResult()
        result = generate_evidence_guidance(EmptyDB(), "diabetes", "High", {}, health_data={})
        self.assertEqual(result["status"], "no_approved_rules")
        self.assertEqual(result["items"], [])
        self.assertIn("No clinician-approved", result["message"])

    def test_attribution_rule_requires_feature_trigger(self):
        explanation={"attributions":[{"feature_code":"LBXGH","attribution":0.12,"direction":"increases","feature_name":"HbA1c"}]}
        base={"disease_keys":["diabetes"],"attribution_features_any":["LBXGH"],
              "attribution_direction":"positive","minimum_abs_attribution":0.01}
        self.assertTrue(_match_attribution_rule(base,"diabetes","High",explanation)[0])
        no_trigger={"disease_keys":["diabetes"]}
        self.assertFalse(_match_attribution_rule(no_trigger,"diabetes","High",explanation)[0])


if __name__=="__main__": unittest.main()
