"""Authentication behaviour against the real PostgreSQL database."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from tests.conftest import basic_auth_header


@pytest.fixture
def anon(clean_db):
    from notes_service.main import create_app

    with TestClient(create_app()) as client:
        yield client


def _count(engine) -> int:
    with engine.connect() as conn:
        return conn.execute(text("SELECT count(*) FROM notes")).scalar_one()


def _assert_unauthorized(response) -> None:
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Basic"
    assert response.json() == {"detail": "Not authenticated"}


def test_unauthenticated_invalid_post_returns_401_and_adds_no_row(anon, clean_db):
    _assert_unauthorized(anon.post("/notes", json={"title": "", "body": None}))
    _assert_unauthorized(anon.post("/notes", headers={"Authorization": "Bearer x"}, json={}))
    assert _count(clean_db) == 0


def test_unauthenticated_patch_and_delete_leave_row_unchanged(anon, clean_db):
    admin = basic_auth_header("admin", "admin")
    note = anon.post("/notes", json={"title": "orig", "body": "b"}, headers=admin).json()

    _assert_unauthorized(anon.patch(f"/notes/{note['id']}", json={"title": "hacked"}))
    _assert_unauthorized(
        anon.delete(f"/notes/{note['id']}", headers=basic_auth_header("admin", "x"))
    )

    with clean_db.connect() as conn:
        row = conn.execute(
            text("SELECT title, body FROM notes WHERE id = :id"), {"id": note["id"]}
        ).one()
    assert tuple(row) == ("orig", "b")
    assert anon.get(f"/notes/{note['id']}", headers=admin).json() == note


def test_custom_credentials_against_db(anon, clean_db, monkeypatch):
    monkeypatch.setenv("BASIC_AUTH_USERNAME", "alice")
    monkeypatch.setenv("BASIC_AUTH_PASSWORD", "s3cret")

    _assert_unauthorized(
        anon.post("/notes", json={"title": "x"}, headers=basic_auth_header("admin", "admin"))
    )
    assert _count(clean_db) == 0

    created = anon.post("/notes", json={"title": "x"}, headers=basic_auth_header("alice", "s3cret"))
    assert created.status_code == 201
    assert _count(clean_db) == 1


def test_health_endpoints_public_with_db(anon):
    assert anon.get("/healthz").json() == {"status": "ok"}
    ready = anon.get("/readyz")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ok"}
