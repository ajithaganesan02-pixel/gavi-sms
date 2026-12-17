"""Shared pytest fixtures using an isolated SQLite database per test."""

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["DEFAULT_ADMIN_USERNAME"] = "admin"
os.environ["DEFAULT_ADMIN_PASSWORD"] = "test_admin_pass_2026"
os.environ["JWT_SECRET"] = "test_jwt_secret_key_for_gavisms_unit_tests_only_123456"

from app.core.config import get_settings  # noqa: E402

get_settings.cache_clear()

import app.main as app_main  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.init_db import init_db  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.services import queue_worker  # noqa: E402


@pytest.fixture()
def test_client(tmp_path):
    """Provide a fresh FastAPI TestClient and isolated SQLite database per test."""
    db_file = tmp_path / "test_gavisms.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    orig_worker_session = queue_worker.SessionLocal
    orig_main_session = app_main.SessionLocal
    orig_main_init = app_main.init_db

    queue_worker.SessionLocal = TestingSessionLocal
    app_main.SessionLocal = TestingSessionLocal
    app_main.init_db = lambda db: init_db(db, target_engine=engine)

    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        init_db(db, target_engine=engine)
        gw = queue_worker.get_or_create_gateway_config(db)
        gw.sandbox_latency_ms = 0
        gw.gateway_url = "http://192.0.2.10:8080"
        gw.password = "test_phone_pass"
        db.commit()
    finally:
        db.close()

    app = app_main.create_application()

    def _override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_get_db

    with TestClient(app) as client:
        yield client, TestingSessionLocal

    queue_worker.SessionLocal = orig_worker_session
    app_main.SessionLocal = orig_main_session
    app_main.init_db = orig_main_init
    engine.dispose()


@pytest.fixture()
def auth_headers(test_client):
    """Authenticate as seeded admin operator and return Authorization headers."""
    client, _ = test_client
    resp = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "test_admin_pass_2026"},
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
