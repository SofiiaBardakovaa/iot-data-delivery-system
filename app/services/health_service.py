"""Readiness checks: database availability and schema revision."""

from functools import lru_cache
from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

_ALEMBIC_DIR = Path(__file__).resolve().parents[2] / "alembic"


@lru_cache
def expected_revision() -> str | None:
    """Return the newest migration revision shipped with this application build."""
    config = Config()
    config.set_main_option("script_location", str(_ALEMBIC_DIR))
    return ScriptDirectory.from_config(config).get_current_head()


def check_readiness(db: Session) -> dict[str, str | bool | None]:
    """Report whether the API can serve requests: database reachable and schema up to date."""
    result: dict[str, str | bool | None] = {
        "ready": False,
        "database": "unavailable",
        "schema_revision": None,
        "expected_revision": expected_revision(),
    }
    try:
        db.execute(text("SELECT 1"))
        result["database"] = "connected"
        result["schema_revision"] = MigrationContext.configure(db.connection()).get_current_revision()
    except SQLAlchemyError:
        return result
    result["ready"] = result["schema_revision"] == result["expected_revision"]
    return result
