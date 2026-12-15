"""Grant a staff role from the trusted local server console.

Usage example:
  python -m app.grant_staff_role --admin-email platform-admin@example.com --target-email clinician@example.com --role clinician

Only an existing active platform administrator can perform this operation.
Public registration never grants staff roles.
"""
from __future__ import annotations

import argparse
from getpass import getpass

from sqlalchemy import select

from .core.dependencies import get_user_roles
from .core.security import verify_password
from .db.models import Role, User, UserRole
from .db.session import SessionLocal
from .services.audit import write_audit


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--admin-email", required=True)
    parser.add_argument("--target-email", required=True)
    parser.add_argument("--role", required=True, choices=["clinician", "chw", "organization_admin"])
    args = parser.parse_args()

    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.email == args.admin_email.strip().lower()))
        if not admin or not admin.is_active:
            raise SystemExit("Active administrator account not found.")
        password = getpass("Platform administrator password: ")
        if not verify_password(password, admin.password_hash) or "platform_admin" not in get_user_roles(db, admin.id):
            raise SystemExit("Administrator authentication failed.")

        target = db.scalar(select(User).where(User.email == args.target_email.strip().lower()))
        if not target or not target.is_active or not target.is_email_verified:
            raise SystemExit("Target account must exist, be active and have a verified email address.")
        role = db.scalar(select(Role).where(Role.name == args.role))
        if not role:
            raise SystemExit("Requested system role is not initialized. Start the API once and retry.")
        existing = db.scalar(select(UserRole).where(UserRole.user_id == target.id, UserRole.role_id == role.id))
        if existing:
            print(f"{args.role} role is already assigned to {target.email}.")
            return

        confirmation = input(f"Assign role '{args.role}' to {target.email}? Type YES to confirm: ")
        if confirmation != "YES":
            raise SystemExit("Cancelled.")
        db.add(UserRole(user_id=target.id, role_id=role.id, granted_by_user_id=admin.id))
        write_audit(db, action="access.staff_role_granted", resource_type="user_role", actor_user_id=admin.id,
                    resource_id=target.id, details={"role": args.role})
        db.commit()
        print(f"Granted {args.role} to {target.email}.")


if __name__ == "__main__":
    main()
