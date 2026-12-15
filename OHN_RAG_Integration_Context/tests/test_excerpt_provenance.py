import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import GuidelineExcerpt, GuidelineExcerptReference, GuidelineSource
from app.ingest_guidelines import _ensure_reference, _excerpt_checksum, _reference_values
from app.services.provenance import attach_reference_metadata


class ExcerptProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(
            self.engine,
            tables=[GuidelineSource.__table__, GuidelineExcerpt.__table__, GuidelineExcerptReference.__table__],
        )
        self.db = Session(self.engine)
        self.source = GuidelineSource(
            source_code="TEST-SOURCE",
            title="Test source",
            issuing_organization="Test organization",
            version="1",
            jurisdiction="GLOBAL",
            source_url="https://example.org/source",
            license_note="Test licence",
            reuse_permission_status="authorized",
            permission_reference="TEST-LICENCE-123",
            review_status="pending_review",
        )
        self.db.add(self.source)
        self.db.flush()
        self.excerpt = GuidelineExcerpt(
            guideline_source_id=self.source.id,
            section_title="Procedure A",
            page_reference="https://example.org/a",
            language="en",
            excerpt_text="Identical shared passage.",
            checksum_sha256=_excerpt_checksum("Identical shared passage."),
            review_status="pending_review",
        )
        self.db.add(self.excerpt)
        self.db.flush()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_reference_values_preserve_article_section_and_language(self):
        result = _reference_values(
            {
                "page_reference": "https://example.org/article",
                "section_title": "What happens during the test?",
                "language": "en",
            },
            {"source_url": "https://example.org/source"},
        )
        self.assertEqual(
            result,
            ("https://example.org/article", "What happens during the test?", "en"),
        )

    def test_reference_values_use_source_url_as_fallback(self):
        result = _reference_values({"section_title": "Intro"}, {"source_url": "https://example.org/source"})
        self.assertEqual(result[0], "https://example.org/source")

    def test_reference_values_reject_missing_url(self):
        with self.assertRaises(ValueError):
            _reference_values({"section_title": "Intro"}, {})

    def test_checksum_uses_normalized_trimmed_text(self):
        self.assertEqual(_excerpt_checksum(" passage "), _excerpt_checksum("passage"))

    def test_same_excerpt_keeps_multiple_article_references_and_is_idempotent(self):
        first = ("https://example.org/a", "Procedure A", "en")
        second = ("https://example.org/b", "Procedure B", "en")
        self.assertTrue(_ensure_reference(self.db, self.excerpt.id, first))
        self.assertTrue(_ensure_reference(self.db, self.excerpt.id, second))
        self.assertFalse(_ensure_reference(self.db, self.excerpt.id, first))
        self.db.commit()

        evidence = [{
            "excerpt_id": self.excerpt.id,
            "page_reference": self.excerpt.page_reference,
            "section_title": self.excerpt.section_title,
            "language": self.excerpt.language,
        }]
        enriched = attach_reference_metadata(self.db, evidence)
        self.assertEqual(enriched[0]["reference_count"], 2)
        self.assertEqual(
            {ref["page_reference"] for ref in enriched[0]["references"]},
            {"https://example.org/a", "https://example.org/b"},
        )

    def test_approved_source_cannot_gain_new_reference(self):
        with self.assertRaises(ValueError):
            _ensure_reference(
                self.db,
                self.excerpt.id,
                ("https://example.org/new", "New section", "en"),
                source_is_approved=True,
            )


if __name__ == "__main__":
    unittest.main()
