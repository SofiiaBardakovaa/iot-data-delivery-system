"""Create .env with random secrets, or add only the missing required ones to an existing .env.

Existing values are never changed and secret values are never printed.
Usage: python scripts/init_env.py [path-to-env]
"""

import re
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_value(text: str, key: str) -> str | None:
    match = re.search(rf"^{key}=(.*)$", text, flags=re.MULTILINE)
    return match.group(1).strip().strip("\"'") if match else None


def set_value(text: str, key: str, value: str) -> str:
    if read_value(text, key) is None:
        return text.rstrip("\n") + f"\n{key}={value}\n"
    return re.sub(rf"^{key}=.*$", lambda _m: f"{key}={value}", text, flags=re.MULTILINE)


def main() -> None:
    env_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".env"
    created = not env_path.exists()
    source = ROOT / ".env.example" if created else env_path
    text = source.read_text(encoding="utf-8")
    added = []

    if created:
        password = secrets.token_hex(24)  # hex needs no escaping inside DATABASE_URL
        text = set_value(text, "POSTGRES_PASSWORD", password)
        text = text.replace("<password>", password)
        added.append("POSTGRES_PASSWORD")
    elif not read_value(text, "POSTGRES_PASSWORD"):
        raise SystemExit(
            "POSTGRES_PASSWORD is empty in the existing .env. Enter the password the database "
            "volume was created with; a new random value would not match it."
        )
    secret = read_value(text, "JWT_SECRET_KEY")
    if not secret or len(secret) < 32 or secret.startswith(("replace-with", "dev-only")):
        text = set_value(text, "JWT_SECRET_KEY", secrets.token_hex(32))
        added.append("JWT_SECRET_KEY")

    if added:
        env_path.write_text(text, encoding="utf-8")
    print(f"{'Created' if created else 'Checked'} {env_path}; generated: {', '.join(added) or 'nothing'}")


if __name__ == "__main__":
    main()
