import json
import tempfile
import unittest
from pathlib import Path

from app.dev_rag_stage1_evaluator import DevRagError, load_rules


class UnifiedRulesBundleTests(unittest.TestCase):
    def test_load_legacy_rule_array(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rules.json"
            path.write_text(json.dumps([{"code": "R1"}]), encoding="utf-8")
            self.assertEqual(load_rules(path), [{"code": "R1"}])

    def test_load_v2_bundle_returns_only_executable_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rules.json"
            bundle = {
                "schema_version": 2,
                "executable_rules": [{"code": "R1"}],
                "feature_investigation_rules": [{"id": "F1"}],
            }
            path.write_text(json.dumps(bundle), encoding="utf-8")
            self.assertEqual(load_rules(path), [{"code": "R1"}])

    def test_rejects_invalid_or_duplicate_bundle_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rules.json"
            path.write_text(json.dumps({"schema_version": 2, "executable_rules": [{"code": "R1"}, {"code": "R1"}]}), encoding="utf-8")
            with self.assertRaises(DevRagError):
                load_rules(path)


if __name__ == "__main__":
    unittest.main()
