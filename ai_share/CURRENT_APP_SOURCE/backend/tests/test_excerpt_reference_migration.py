import runpy
import unittest
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, text


class ExcerptReferenceMigrationTests(unittest.TestCase):
    def test_upgrade_backfills_legacy_excerpt_references(self):
        engine = create_engine("sqlite:///:memory:")
        migration_path = (
            Path(__file__).resolve().parents[1]
            / "migrations"
            / "versions"
            / "c1638d9e2a10_add_guideline_excerpt_references.py"
        )
        migration = runpy.run_path(str(migration_path))
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TABLE guideline_excerpts ("
                "id VARCHAR(36) PRIMARY KEY, "
                "page_reference VARCHAR(80), "
                "section_title VARCHAR(300), "
                "language VARCHAR(8), "
                "created_at DATETIME)"
            )
            connection.execute(
                text(
                    "INSERT INTO guideline_excerpts "
                    "(id, page_reference, section_title, language, created_at) VALUES "
                    "('e1', 'https://example.org/a', 'Section A', 'en', CURRENT_TIMESTAMP), "
                    "('e2', 'https://example.org/b', 'Section B', 'en', CURRENT_TIMESTAMP), "
                    "('e3', NULL, NULL, 'en', CURRENT_TIMESTAMP)"
                )
            )
            with Operations.context(MigrationContext.configure(connection)):
                migration["upgrade"]()
            rows = connection.execute(
                text(
                    "SELECT excerpt_id, page_reference, section_title, language "
                    "FROM guideline_excerpt_references ORDER BY excerpt_id"
                )
            ).all()
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0][1], "https://example.org/a")
            self.assertEqual(rows[1][2], "Section B")
        engine.dispose()


if __name__ == "__main__":
    unittest.main()
