"""Read-only database/schema inspector. Prints metadata and row counts only."""
from __future__ import annotations

from pathlib import Path

from sqlalchemy import inspect, text

from .db.session import engine


def main() -> None:
    inspector = inspect(engine)
    tables = sorted(inspector.get_table_names())
    print("\nOneHealthNet database inspection (read-only)\n" + "=" * 52)
    print(f"Database URL: {engine.url.render_as_string(hide_password=True)}")
    if engine.dialect.name == "sqlite" and engine.url.database:
        db_path = Path(engine.url.database)
        if not db_path.is_absolute():
            db_path = (Path.cwd() / db_path).resolve()
        print(f"SQLite file:  {db_path}")
        print(f"File exists:  {db_path.exists()}")
    print(f"Dialect:      {engine.dialect.name}")
    print(f"Tables:       {len(tables)}")

    with engine.connect() as connection:
        try:
            version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()
        except Exception:
            version = None
        print(f"Alembic head: {version or 'not found'}")
        print("\nTABLES (row counts; no patient data is displayed)\n" + "-" * 52)
        for table in tables:
            quoted = engine.dialect.identifier_preparer.quote(table)
            try:
                count = connection.execute(text(f"SELECT COUNT(*) FROM {quoted}")).scalar_one()
            except Exception as exc:  # noqa: BLE001
                count = f"ERROR: {exc}"
            columns = inspector.get_columns(table)
            print(f"\n{table}  [{count} rows]")
            for column in columns:
                nullable = "NULL" if column.get("nullable", True) else "NOT NULL"
                pk = " PRIMARY KEY" if column.get("primary_key") else ""
                print(f"  - {column['name']}: {column['type']} {nullable}{pk}")
            for fk in inspector.get_foreign_keys(table):
                local = ", ".join(fk.get("constrained_columns") or [])
                target = ", ".join(fk.get("referred_columns") or [])
                print(f"    FK ({local}) -> {fk.get('referred_table')}({target})")
    print("\nInspection complete. No rows or personal information were read.\n")


if __name__ == "__main__":
    main()
