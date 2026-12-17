from fastapi.testclient import TestClient

from notes_service.main import app
from tests.fakes import StubDbCheck


def test_healthz_ok(client: TestClient, db_check: StubDbCheck):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert db_check.calls == 0


def test_readyz_ok(client: TestClient, db_check: StubDbCheck):
    response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert db_check.calls == 1


def test_readyz_unavailable(client: TestClient, db_check: StubDbCheck):
    db_check.healthy = False
    response = client.get("/readyz")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


def test_real_app_without_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    from notes_service import db

    db.get_engine.cache_clear()
    try:
        with TestClient(app) as real_client:
            assert real_client.get("/healthz").status_code == 200
            ready = real_client.get("/readyz")
            assert ready.status_code == 503
            assert ready.json() == {"status": "unavailable"}
    finally:
        db.get_engine.cache_clear()


def test_openapi_lists_paths(client: TestClient):
    paths = client.get("/openapi.json").json()["paths"]
    assert {"/notes", "/notes/{note_id}", "/healthz", "/readyz"} <= set(paths)
