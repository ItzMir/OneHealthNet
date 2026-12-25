import runpy
import unittest
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect


class GuidelineReferenceLengthMigrationTests(unittest.TestCase):
    def test_upgrade_expands_legacy_reference_column(self):
        engine = create_engine("sqlite:///:memory:")
        migration_path = (
            Path(__file__).resolve().parents[1]
            / "migrations" / "versions"
            / "f65d9c2a1b70_expand_guideline_excerpt_page_reference.py"
        )
        migration = runpy.run_path(str(migration_path))
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TABLE guideline_excerpts ("
                "id VARCHAR(36) PRIMARY KEY, page_reference VARCHAR(80))"
            )
            with Operations.context(MigrationContext.configure(connection)):
                migration["upgrade"]()
            columns = {row["name"]: row for row in inspect(connection).get_columns("guideline_excerpts")}
            self.assertEqual(columns["page_reference"]["type"].length, 1000)
        engine.dispose()


if __name__ == "__main__":
    unittest.main()
