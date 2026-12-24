"""Create the first administrator and optional demonstration accounts from environment variables.

Runs only from the command line (there is no public endpoint) and has no default credentials:
an account whose password variable is empty is skipped. Existing accounts are never modified.

    docker compose exec -e INITIAL_ADMIN_USERNAME -e INITIAL_ADMIN_EMAIL -e INITIAL_ADMIN_PASSWORD \
        api python -m scripts.bootstrap_accounts
"""

import os

from app.core.database import SessionLocal
from app.core.enums import UserRole
from app.repositories.user_repo import UserRepository
from app.schemas.admin import UserCreate
from app.services.admin_service import AdminService
from app.services.auth_service import AuthService

MIN_PASSWORD_LENGTH = 12
REJECTED_PASSWORDS = {"changeme123!", "strongpass123!"}  # published examples


def _password(variable: str) -> str | None:
    value = os.getenv(variable, "")
    if not value:
        print(f"{variable} is not set: account skipped.")
        return None
    if len(value) < MIN_PASSWORD_LENGTH or value.lower() in REJECTED_PASSWORDS:
        raise SystemExit(f"{variable} must be a unique value of at least {MIN_PASSWORD_LENGTH} characters.")
    return value


def main() -> None:
    db = SessionLocal()
    try:
        admin = None
        username = os.getenv("INITIAL_ADMIN_USERNAME", "").strip()
        email = os.getenv("INITIAL_ADMIN_EMAIL", "").strip()
        if username and email:
            admin = UserRepository.get_by_username(db, username)
            if admin is not None:
                print(f"'{username}' already exists: left unchanged.")
            elif password := _password("INITIAL_ADMIN_PASSWORD"):
                admin = AuthService.create_initial_admin(db, username=username, email=email, password=password)
                print(f"Administrator '{username}' created.")
        else:
            print("INITIAL_ADMIN_USERNAME / INITIAL_ADMIN_EMAIL are not set: administrator skipped.")

        for role, variable in (
            (UserRole.OPERATOR, "DEMO_OPERATOR_PASSWORD"),
            (UserRole.VIEWER, "DEMO_VIEWER_PASSWORD"),
        ):
            name = f"demo-{role.value}"
            password = _password(variable)
            if password is None:
                continue
            if UserRepository.get_by_username(db, name) is not None:
                print(f"'{name}' already exists: left unchanged.")
                continue
            if admin is None or admin.role != UserRole.ADMIN.value:
                raise SystemExit("Demonstration accounts need INITIAL_ADMIN_USERNAME of an existing administrator.")
            payload = UserCreate(
                username=name, email=f"{name}@example.test", full_name=f"Demo {role.value}",
                password=password, role=role,
            )
            AdminService.create_user(db, payload, admin)
            print(f"Demonstration account '{name}' created.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
