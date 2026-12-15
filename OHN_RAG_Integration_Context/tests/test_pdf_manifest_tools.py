from __future__ import annotations

import unittest
from pathlib import Path
import sys
import tempfile

APP_ROOT = Path(__file__).resolve().parents[1]
if str(APP_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from app.prepare_clinical_pdf_manifests import split_chunks, normalize_page, validate_document


class PdfManifestToolTests(unittest.TestCase):
    def test_normalize_joins_hyphenated_line_breaks(self):
        self.assertEqual(normalize_page("cardio-\nvascular risk"), "cardiovascular risk")

    def test_split_chunks_keeps_content_and_respects_limit(self):
        text = ("Clinical paragraph with important evidence. " * 100).strip()
        chunks = split_chunks(text, max_chars=500, overlap=50)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 500 for chunk in chunks))
        self.assertTrue(all(len(chunk) >= 80 for chunk in chunks))

    def test_unverified_rights_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            doc = {
                "file_name": "test.pdf", "source_code": "TEST-001", "title": "Test",
                "issuing_organization": "Publisher", "version": "1", "jurisdiction": "BD",
                "source_url": "https://example.org/test.pdf", "language": "en",
                "license_note": "Copyright notice checked", "reuse_permission_status": "pending_verification",
                "permission_reference": "", "permission_scope": ""
            }
            with self.assertRaises(ValueError):
                validate_document(doc, root)

    def test_authorized_registry_requires_specific_scope_and_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root / "test.pdf").write_bytes(b"test")
            doc = {
                "file_name": "test.pdf", "source_code": "TEST-001", "title": "Test",
                "issuing_organization": "Publisher", "version": "1", "jurisdiction": "BD",
                "source_url": "https://example.org/test.pdf", "language": "en",
                "license_note": "Written permission for reuse granted", "reuse_permission_status": "authorized",
                "permission_reference": "LETTER-2026-001",
                "permission_scope": "text extraction, storage, embedding, retrieval and B2G commercial deployment"
            }
            self.assertEqual(validate_document(doc, root), root / "test.pdf")


if __name__ == "__main__":
    unittest.main()
