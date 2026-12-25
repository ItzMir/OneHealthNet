"""Create the first OneHealthNet platform administrator from a trusted console."""
from getpass import getpass
from sqlalchemy import select

from app.core.security import hash_password
from app.db.bootstrap import ensure_system_roles
from app.db.models import Role, User, UserProfile, UserRole, UserSetting, utcnow
from app.db.session import SessionLocal


def main() -> None:
    full_name = input("Administrator full name: ").strip()
    email = input("Administrator email: ").strip().lower()
    password = getpass("Password (minimum 12 characters): ")
    confirmation = getpass("Confirm password: ")

    if len(full_name) < 2 or len(password) < 12 or password != confirmation:
        raise SystemExit("Invalid name/password or password confirmation mismatch.")

    with SessionLocal() as db:
        ensure_system_roles(db)
        if db.scalar(select(User).where(User.email == email)):
            raise SystemExit("An account with this email already exists.")
        role = db.scalar(select(Role).where(Role.name == "platform_admin"))
        user = User(
            email=email,
            password_hash=hash_password(password),
            full_name=full_name,
            is_active=True,
            is_email_verified=True,
            password_changed_at=utcnow(),
        )
        db.add(user)
        db.flush()
        db.add(UserRole(user_id=user.id, role_id=role.id))
        db.add(UserProfile(user_id=user.id, preferred_language="en"))
        db.add(UserSetting(user_id=user.id, language="en"))
        db.commit()
        print(f"Platform administrator created: {email}")


if __name__ == "__main__":
    main()
