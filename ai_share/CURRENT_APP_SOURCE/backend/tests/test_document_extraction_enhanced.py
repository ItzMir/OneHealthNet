import unittest

from app.document_extraction import extract_date_mentions, parse_blood_pressure, parse_medical_values_detailed


class EnhancedDocumentExtractionTests(unittest.TestCase):
    def test_converts_common_document_units_to_assessment_units(self):
        text = "\n".join([
            "Fasting glucose: 6.1 mmol/L",
            "HbA1c: 43 mmol/mol",
            "Total cholesterol: 5.2 mmol/L",
            "Triglycerides: 1.7 mmol/L",
            "Serum creatinine: 88 umol/L",
        ])
        extracted, _lines, details = parse_medical_values_detailed(text)
        self.assertAlmostEqual(extracted["fasting_glucose"], 109.911, places=2)
        self.assertAlmostEqual(extracted["hba1c"], 6.0856, places=3)
        self.assertAlmostEqual(extracted["total_cholesterol"], 201.084, places=2)
        self.assertAlmostEqual(extracted["triglycerides"], 150.569, places=2)
        self.assertAlmostEqual(extracted["creatinine"], 0.9955, places=2)
        self.assertEqual(details["fasting_glucose"]["unit_status"], "converted")
        self.assertEqual(details["creatinine"]["expected_unit"], "mg/dL")

    def test_value_without_unit_requires_manual_review(self):
        extracted, _lines, details = parse_medical_values_detailed("Fasting glucose: 112")
        self.assertEqual(extracted["fasting_glucose"], 112.0)
        self.assertEqual(details["fasting_glucose"]["unit_status"], "not_detected")
        self.assertTrue(details["fasting_glucose"]["review_required"])

    def test_unsupported_units_are_not_returned_as_assessment_values(self):
        extracted, _lines, details = parse_medical_values_detailed("Fasting glucose: 6.1 g/L")
        self.assertNotIn("fasting_glucose", extracted)
        self.assertEqual(details["fasting_glucose"]["unit_status"], "unsupported")

    def test_reference_range_without_observed_result_is_not_imported(self):
        extracted, _lines, _details = parse_medical_values_detailed("Fasting glucose reference range: 70-100 mg/dL")
        self.assertNotIn("fasting_glucose", extracted)

    def test_random_glucose_is_not_mapped_to_the_fasting_field(self):
        extracted, _lines, _details = parse_medical_values_detailed("Random glucose: 145 mg/dL")
        self.assertNotIn("fasting_glucose", extracted)

    def test_blood_pressure_parser_does_not_treat_date_as_pressure(self):
        self.assertEqual(parse_blood_pressure("Report date: 12/08/2026"), {})
        self.assertEqual(parse_blood_pressure("BP: 128/82 mmHg"), {"systolic_bp": 128.0, "diastolic_bp": 82.0})

    def test_different_repeated_blood_pressure_readings_are_withheld(self):
        extracted, _lines, details = parse_medical_values_detailed(
            "[Document page 1]\nBP: 128/82 mmHg\n[Document page 2]\nBlood pressure: 142/90 mmHg"
        )
        self.assertNotIn("systolic_bp", extracted)
        self.assertNotIn("diastolic_bp", extracted)
        self.assertEqual(details["systolic_bp"]["unit_status"], "ambiguous")
        self.assertEqual(details["diastolic_bp"]["candidate_count"], 2)

    def test_page_source_is_retained_for_extracted_values(self):
        extracted, _lines, details = parse_medical_values_detailed(
            "[Document page 3]\nFasting glucose: 112 mg/dL"
        )
        self.assertEqual(extracted["fasting_glucose"], 112.0)
        self.assertEqual(details["fasting_glucose"]["page_reference"], "PDF page 3")

    def test_different_repeated_results_are_withheld_as_ambiguous(self):
        extracted, _lines, details = parse_medical_values_detailed(
            "[Document page 1]\nFasting glucose: 112 mg/dL\n[Document page 2]\nFasting glucose: 128 mg/dL"
        )
        self.assertNotIn("fasting_glucose", extracted)
        self.assertEqual(details["fasting_glucose"]["unit_status"], "ambiguous")
        self.assertEqual(details["fasting_glucose"]["candidate_count"], 2)

    def test_dates_are_reported_as_mentions_not_assigned_to_results(self):
        found = extract_date_mentions("Collected: 2026-12-12; Reported: 13/12/2026")
        self.assertIn("2026-12-12", found)
        self.assertIn("13/12/2026", found)


if __name__ == "__main__":
    unittest.main()
