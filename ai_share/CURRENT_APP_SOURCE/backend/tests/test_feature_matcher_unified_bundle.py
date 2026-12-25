import unittest
from app.dev_rag_feature_investigation_matcher import build_feature_investigation_suggestions


class UnifiedFeatureMatcherTests(unittest.TestCase):
    def test_reads_feature_rules_from_unified_bundle(self):
        bundle = {
            "schema_version": 2,
            "executable_rules": [],
            "feature_investigation_rules": [
                {
                    "id": "TEST-HTN-01",
                    "disease_key": "hypertension",
                    "candidate_code": "bp_record_review",
                    "display_name": "Review recorded blood pressure values",
                    "kind": "discussion_topic",
                    "trigger": {"field": "systolic_bp", "op": "gte", "value": 140},
                    "reason": "The synthetic systolic value crosses the test threshold.",
                    "input_fields": ["systolic_bp"],
                    "field_labels": {"systolic_bp": "Systolic blood pressure"},
                    "mode": "optional_clarification",
                    "priority": 1,
                    "explain_fields": ["systolic_bp"],
                }
            ],
        }
        result = build_feature_investigation_suggestions(
            bundle,
            context={"systolic_bp": 146},
            catalogue={"items": []},
        )
        self.assertEqual(result["matched_rule_count"], 1)
        self.assertEqual(len(result["already_in_assessment"]["hypertension"]), 1)
        self.assertEqual(result["already_in_assessment"]["hypertension"][0]["code"], "bp_record_review")


if __name__ == "__main__":
    unittest.main()
