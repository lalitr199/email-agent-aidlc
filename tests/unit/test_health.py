from fastapi.testclient import TestClient

from notes_service.api.health import get_database_checker
from notes_service.db import get_engine, get_sessionmaker
from notes_service.main import create_app


def _ok() -> None:
    return None


def _fail() -> None:
    raise ConnectionError("database unreachable")


def test_healthz_without_database(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    client = TestClient(create_app())
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz_ok_when_database_reachable():
    app = create_app()
    app.dependency_overrides[get_database_checker] = lambda: _ok
    response = TestClient(app).get("/readyz")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_readyz_503_when_database_unreachable():
    app = create_app()
    app.dependency_overrides[get_database_checker] = lambda: _fail
    response = TestClient(app).get("/readyz")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


def test_readyz_503_when_database_url_missing(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    get_engine.cache_clear()
    get_sessionmaker.cache_clear()
    response = TestClient(create_app()).get("/readyz")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
