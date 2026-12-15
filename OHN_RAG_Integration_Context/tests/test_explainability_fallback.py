import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.services import explainability


class ExplainabilityFallbackTests(unittest.TestCase):
    def test_shap_failure_falls_back_to_integrated_gradients(self):
        settings = SimpleNamespace(EXPLAINABILITY_METHOD="shap")
        expected = {"diabetes": {"method": "Integrated Gradients", "attributions": []}}
        with patch.object(explainability, "get_settings", return_value=settings), \
             patch.object(explainability, "explain_ensemble_shap", side_effect=RuntimeError("no background")), \
             patch.object(explainability, "explain_ensemble_ig", return_value=expected):
            result, warning = explainability.explain_for_request(object(), {"age": 40})
        self.assertIn("SHAP unavailable", warning)
        self.assertIn("SHAP unavailable", result["diabetes"]["warning"])

    def test_ig_is_default_without_shap_attempt(self):
        settings = SimpleNamespace(EXPLAINABILITY_METHOD="integrated_gradients")
        expected = {"diabetes": {"method": "Integrated Gradients", "attributions": []}}
        with patch.object(explainability, "get_settings", return_value=settings), \
             patch.object(explainability, "explain_ensemble_ig", return_value=expected) as ig, \
             patch.object(explainability, "explain_ensemble_shap") as shap_method:
            result, warning = explainability.explain_for_request(object(), {"age": 40})
        self.assertEqual(result, expected)
        self.assertIsNone(warning)
        ig.assert_called_once()
        shap_method.assert_not_called()


if __name__ == "__main__":
    unittest.main()
