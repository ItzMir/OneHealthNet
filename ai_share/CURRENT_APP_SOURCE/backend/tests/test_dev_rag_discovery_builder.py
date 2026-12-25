import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from app.dev_rag_discovery_builder import (
    INVESTIGATION_LEXICON,
    _extract_mentions,
    _make_passage_groups,
    build_catalogue,
)


class DiscoveryBuilderUnitTests(unittest.TestCase):
    def test_normalized_duplicate_passages_preserve_all_provenance(self):
        rows = [
            {
                "excerpt_id": "e1", "source_id": "s1", "source_code": "SRC1",
                "source_title": "Guideline A", "page_reference": "p1",
                "text": "HbA1c is used in diabetes screening.",
                "review_status": "pending_review", "source_review_status": "unreviewed_local_source",
                "rights_review_status": "pending_verification", "metadata_status": "inferred_filename_metadata_unverified",
            },
            {
                "excerpt_id": "e2", "source_id": None, "source_code": "SRC2",
                "source_title": "Local PDF", "page_reference": "p4",
                "text": "  HBA1C   is used in diabetes screening. ",
                "review_status": "pending_review", "source_review_status": "unreviewed_local_source",
                "rights_review_status": "pending_verification", "metadata_status": "unknown",
            },
        ]
        groups = _make_passage_groups(rows)
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0]["references"]), 2)
        self.assertEqual(groups[0]["source_codes"], ["SRC1", "SRC2"])
        self.assertIsNone(groups[0]["references"][1]["source_id"])

    def test_conflicting_text_under_same_excerpt_id_is_not_merged(self):
        rows = [
            {"excerpt_id": "same", "source_code": "A", "page_reference": "p1", "text": "HbA1c test."},
            {"excerpt_id": "same", "source_code": "B", "page_reference": "p2", "text": "Serum creatinine test."},
        ]
        groups = _make_passage_groups(rows)
        self.assertEqual(len(groups), 2)
        self.assertTrue(all(g["ambiguous_excerpt_id_present"] for g in groups))
        self.assertEqual(groups[0]["ambiguous_excerpt_ids"], ["same"])

    def test_lexicon_recognizes_expected_aliases_without_common_word_false_positive(self):
        mentions = _extract_mentions(
            "Measure fasting plasma glucose, HbA1c and eGFR; consider FIB-4. "
            "The word alternative should not trigger the short liver-enzyme alias."
        )
        self.assertIn("LAB_FASTING_PLASMA_GLUCOSE", mentions)
        self.assertIn("LAB_HBA1C", mentions)
        self.assertIn("CALC_EGFR", mentions)
        self.assertIn("CALC_FIB4", mentions)
        self.assertNotIn("LAB_ALT", mentions)

    def test_every_candidate_has_a_unique_stable_code(self):
        codes = [row["code"] for row in INVESTIGATION_LEXICON]
        self.assertEqual(len(codes), len(set(codes)))


class DiscoveryCatalogueIntegrationTests(unittest.TestCase):
    def _write_index(self, folder: Path):
        records = [
            {
                "excerpt_id": "dm-1", "source_id": "source-dm", "source_code": "DGHS-DM",
                "source_title": "Diabetes guideline", "issuing_organization": "Example issuer",
                "version": "2024", "jurisdiction": "BD", "source_url": "",
                "section_title": "Screening", "page_reference": "local://diabetes#page=4",
                "text": "Diabetes screening discussion mentions fasting plasma glucose (FPG), HbA1c and oral glucose tolerance test (OGTT).",
                "origin_type": "local_pdf", "origin_file": "diabetes.pdf",
                "review_status": "pending_review", "source_review_status": "unreviewed_local_source",
                "rights_review_status": "pending_verification", "metadata_status": "inferred_filename_metadata_unverified",
                "development_only": True,
            },
            {
                "excerpt_id": "ckd-1", "source_id": None, "source_code": "LOCAL-KDIGO",
                "source_title": "Unknown local kidney document", "issuing_organization": "Not recorded in local registry",
                "version": "Not recorded in local registry", "jurisdiction": "UNKNOWN", "source_url": "",
                "section_title": "Kidney assessment", "page_reference": "localfile://kidney.pdf#page=10",
                "text": "Chronic kidney disease assessment discusses estimated glomerular filtration rate (eGFR), serum creatinine and urine albumin creatinine ratio (UACR).",
                "origin_type": "local_pdf", "origin_file": "kidney.pdf",
                "review_status": "pending_review", "source_review_status": "unreviewed_local_source",
                "rights_review_status": "pending_verification", "metadata_status": "inferred_filename_metadata_unverified",
                "development_only": True,
            },
            {
                "excerpt_id": "lipid-1", "source_id": "source-lipid", "source_code": "LIPID-REF",
                "source_title": "Lipid guideline", "section_title": "Testing", "page_reference": "local://lipid#page=7",
                "text": "Dyslipidemia assessment can include a lipid profile, LDL cholesterol, HDL cholesterol and triglycerides.",
                "origin_type": "local_database_staging", "review_status": "pending_review",
                "source_review_status": "unreviewed_local_source", "rights_review_status": "pending_verification",
                "metadata_status": "registered_metadata", "development_only": True,
            },
            {
                "excerpt_id": "liver-1", "source_id": None, "source_code": "LOCAL-LIVER",
                "source_title": "Local steatotic liver document", "section_title": "Fibrosis evaluation",
                "page_reference": "localfile://liver.pdf#page=19",
                "text": "MASLD fibrosis assessment may mention ALT, AST, platelet count, FIB-4 and transient elastography (VCTE).",
                "origin_type": "local_pdf_candidate", "review_status": "pending_review",
                "source_review_status": "unreviewed_local_source", "rights_review_status": "pending_verification",
                "metadata_status": "inferred_filename_metadata_unverified", "development_only": True,
            },
            {
                "excerpt_id": "dm-duplicate", "source_id": "source-dm-copy", "source_code": "DGHS-DM-COPY",
                "source_title": "Copy of diabetes guideline", "section_title": "Screening",
                "page_reference": "local://diabetes-copy#page=4",
                "text": "  Diabetes screening discussion mentions fasting plasma glucose (FPG), HbA1c and oral glucose tolerance test (OGTT).  ",
                "origin_type": "local_pdf_candidate", "review_status": "pending_review",
                "source_review_status": "unreviewed_local_source", "rights_review_status": "pending_verification",
                "metadata_status": "inferred_filename_metadata_unverified", "development_only": True,
            },
        ]
        corpus_path = folder / "corpus.jsonl"
        raw = "".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n" for row in records).encode("utf-8")
        corpus_path.write_bytes(raw)
        np.save(folder / "embeddings.npy", np.ones((len(records), 384), dtype=np.float32), allow_pickle=False)
        meta = {
            "schema_version": 1, "development_only": True, "patient_visible": False,
            "document_count": len(records), "embedding_dimension": 384,
            "embedding_model": "intfloat/multilingual-e5-small",
            "corpus_sha256": hashlib.sha256(raw).hexdigest(),
            "database_summary": {"database_tables_written": False},
        }
        (folder / "index_metadata.json").write_text(json.dumps(meta), encoding="utf-8")

    def test_builds_all_seven_disease_catalogues_and_preserves_flags(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            index_dir = root / "index"
            output_dir = root / "output"
            index_dir.mkdir()
            self._write_index(index_dir)

            summary = build_catalogue(
                index_dir=index_dir,
                output_dir=output_dir,
                retrieval="tfidf",
                top_passages=100,
                max_evidence_per_candidate=3,
            )

            payload = json.loads((output_dir / "cide_discovery_catalogue.json").read_text(encoding="utf-8"))
            self.assertEqual(set(payload["diseases"]), {
                "diabetes", "hypertension", "ckd", "dyslipidemia", "cvd",
                "metabolic_syndrome", "liver_disease",
            })
            diabetes = {x["code"]: x for x in payload["diseases"]["diabetes"]["candidates"]}
            self.assertIn("LAB_HBA1C", diabetes)
            self.assertIn("LAB_FASTING_PLASMA_GLUCOSE", diabetes)
            self.assertIn("LAB_OGTT", diabetes)
            evidence_refs = diabetes["LAB_HBA1C"]["evidence"][0]["source_references"]
            self.assertGreaterEqual(len(evidence_refs), 2)
            self.assertTrue(any(x["source_code"] == "DGHS-DM-COPY" for x in evidence_refs))

            ckd = {x["code"]: x for x in payload["diseases"]["ckd"]["candidates"]}
            self.assertIn("CALC_EGFR", ckd)
            self.assertIn("LAB_UACR", ckd)
            ckd_refs = ckd["LAB_UACR"]["evidence"][0]["source_references"]
            self.assertTrue(any(x["source_id"] is None and x["jurisdiction"] == "UNKNOWN" for x in ckd_refs))

            liver = {x["code"]: x for x in payload["diseases"]["liver_disease"]["candidates"]}
            self.assertIn("CALC_FIB4", liver)
            self.assertEqual(liver["CALC_FIB4"]["kind"], "calculated_score")
            self.assertIn("not a laboratory assay", liver["CALC_FIB4"]["caution"])

            self.assertTrue(payload["development_only"])
            self.assertTrue(payload["synthetic_only"])
            self.assertFalse(payload["patient_visible"])
            self.assertTrue(payload["not_a_test_order"])
            self.assertFalse(payload["approval_or_rights_status_changed"])
            self.assertFalse(payload["database_written"])
            self.assertGreater(summary["exact_duplicate_text_groups"], 0)
            self.assertTrue((output_dir / "cide_investigation_candidates.csv").is_file())


if __name__ == "__main__":
    unittest.main()
