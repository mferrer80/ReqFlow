from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

for key, value in {
    "DATABASE_URL": "sqlite://",
    "PASSWORD_MIN_LENGTH": "12",
    "SESSION_IDLE_MINUTES": "30",
    "SESSION_ABSOLUTE_HOURS": "8",
    "LOGIN_IP_LIMIT_PER_MIN": "10",
    "LOGIN_FALLOS_VENTANA_MIN": "15",
    "PASSWORD_TEMPORAL_TTL_HORAS": "1",
    "ALLOWED_ORIGINS": "http://localhost:5173",
    "TRUSTED_PROXIES": "",
    "SESSION_COOKIE_SECURE": "false",
}.items():
    os.environ.setdefault(key, value)

from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.auth.limiter import AddressRateLimiter  # noqa: E402


@pytest.fixture
def db_session() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = test_session()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


@pytest.fixture
def client(db_session: Session) -> Iterator[TestClient]:
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    app.state.login_limiter = AddressRateLimiter(limit=100)
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
