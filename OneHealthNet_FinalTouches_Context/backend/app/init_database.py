"""Local development bootstrap. Production databases must use Alembic migrations."""
from .core.config import get_settings
from .db import Base, models  # noqa: F401
from .db.bootstrap import ensure_system_roles
from .db.session import engine, SessionLocal


def main() -> None:
    settings = get_settings()
    if settings.is_production:
        raise SystemExit("Refusing create_all in production. Use Alembic migrations instead.")
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        ensure_system_roles(db)
    print("OneHealthNet development database initialized.")


if __name__ == "__main__":
    main()
