"""Create the first administrator interactively (never exposed as a public API)."""

from getpass import getpass

from app.core.database import SessionLocal
from app.core.exceptions import ConflictError
from app.services.auth_service import AuthService


def main() -> None:
    username = input("Administrator username: ").strip()
    email = input("Administrator email: ").strip()
    full_name = input("Full name (optional): ").strip() or None
    password = getpass("Password (minimum 8 characters): ")
    confirmation = getpass("Confirm password: ")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")
    if len(password) < 8:
        raise SystemExit("Password must contain at least 8 characters.")

    db = SessionLocal()
    try:
        admin = AuthService.create_initial_admin(
            db,
            username=username,
            email=email,
            password=password,
            full_name=full_name,
        )
        print(f"Administrator '{admin.username}' created successfully (id={admin.id}).")
    except ConflictError as exc:
        raise SystemExit(str(exc)) from exc
    finally:
        db.close()


if __name__ == "__main__":
    main()
