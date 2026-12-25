import unittest
from app.dev_rag_feature_simulator import _filter_investigation_candidates


class DynamicRuleCandidateTests(unittest.TestCase):
    def test_generated_rule_candidate_is_consumed_without_manual_code_map(self):
        candidates = [{
            "code": "hba1c",
            "canonical_code": "LAB_HBA1C",
            "name": "HbA1c",
            "kind": "laboratory_test",
            "selection_note": "Extracted source quote.",
        }]
        selected, withheld, suppressed = _filter_investigation_candidates(
            "CIDE_DIABETES_LAB_HBA1C_TEST",
            candidates,
            {},
        )
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0]["code"], "hba1c")
        self.assertEqual(selected[0]["completion_status"], "unknown_requires_record_check")
        self.assertEqual(withheld, [])
        self.assertEqual(suppressed, [])

    def test_generated_rule_candidate_respects_existing_verified_measurement(self):
        candidates = [{"code": "hba1c", "name": "HbA1c", "kind": "laboratory_test"}]
        selected, withheld, suppressed = _filter_investigation_candidates(
            "CIDE_DIABETES_LAB_HBA1C_TEST",
            candidates,
            {"has_verified_hba1c": True},
        )
        self.assertEqual(selected, [])
        self.assertEqual(withheld, [])
        self.assertEqual(len(suppressed), 1)
        self.assertEqual(suppressed[0]["suppression_reason"], "already_verified_in_record")


if __name__ == "__main__":
    unittest.main()
