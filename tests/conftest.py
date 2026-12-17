
"""Pytest fixtures providing isolated database sessions and FastAPI TestClient."""

import os
from collections.abc import Generator
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine.url import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base, build_engine, get_db
from app.core.enums import UserRole, UserStatus
from app.core.security import create_access_token
from app.main import create_app
from app.models.user import User


@pytest.fixture()
def db_session(tmp_path: Path) -> Generator[Session, None, None]:
    test_db_url = os.getenv("TEST_DATABASE_URL")

    if test_db_url:
        engine = build_engine(test_db_url)
    else:
        db_file = tmp_path / "test_iot_delivery.db"
        engine = build_engine(f"sqlite:///{db_file.as_posix()}")

    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
        class_=Session,
    )

    session = TestingSessionLocal()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    app = create_app()

    def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db

    admin = User(
        username="test_client_admin",
        email="test_client_admin@example.test",
        full_name="Test Client Admin",
        hashed_password="test-hash-not-used-for-bearer-tests",
        role=UserRole.ADMIN.value,
        status=UserStatus.ACTIVE.value,
    )

    db_session.add(admin)
    db_session.commit()
    db_session.refresh(admin)

    token, _ = create_access_token(
        user_id=admin.id,
        username=admin.username,
        role=admin.role,
        expires_delta=timedelta(minutes=30),
    )

    with TestClient(app) as test_client:
        test_client.headers.update(
            {"Authorization": f"Bearer {token}"}
        )
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture()
def postgres_session_factory():
    """Provide independent SQLAlchemy sessions for PostgreSQL concurrency tests."""

    test_db_url = os.getenv("TEST_DATABASE_URL")

    if not test_db_url:
        pytest.skip(
            "Concurrency tests require TEST_DATABASE_URL."
        )

    url = make_url(test_db_url)

    if url.get_backend_name() != "postgresql":
        pytest.skip(
            "Concurrency tests require PostgreSQL."
        )

    database_name = (url.database or "").lower()

    if "test" not in database_name:
        pytest.fail(
            "TEST_DATABASE_URL must point to a dedicated test database."
        )

    engine = build_engine(test_db_url)

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
        class_=Session,
    )

    try:
        yield TestingSessionLocal
    finally:
        engine.dispose()
