"""Настройка тестов: SQLite вместо PostgreSQL, переменные окружения до импорта приложения."""
import os
import sys
import tempfile

_db_file = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["DATABASE_URL"] = f"sqlite:///{_db_file}"
os.environ["SEED_DATA"] = "true"
os.environ["ENV_NAME"] = "pytest"
os.environ["JWT_SECRET"] = "test-secret"
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:  # запускает lifespan: создание схемы и seed
        yield c


@pytest.fixture()
def auth(client):
    r = client.post("/api/auth/login", json={"username": "demo", "password": "demo12345"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
