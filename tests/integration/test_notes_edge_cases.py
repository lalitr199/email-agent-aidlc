"""Additional end-to-end checks against real PostgreSQL: boundaries, persistence, ordering."""

import os
import subprocess
import sys
import uuid
from datetime import datetime

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import text

from notes_service.main import create_app
from notes_service.models import Base
from tests.integration.conftest import REPO_ROOT


def test_boundary_lengths_persist(client):
    title = "t" * 200
    body = "b" * 10_000
    created = client.post("/notes", json={"title": title, "body": body})
    assert created.status_code == 201
    fetched = client.get(f"/notes/{created.json()['id']}").json()
    assert fetched["title"] == title
    assert fetched["body"] == body


def test_multibyte_title_counts_characters(client):
    # 200 characters, but 800 bytes in UTF-8: must be accepted by API and DB.
    title = "\U0001f600" * 200
    created = client.post("/notes", json={"title": title, "body": "é" * 10_000})
    assert created.status_code == 201
    assert client.get(f"/notes/{created.json()['id']}").json()["title"] == title


def test_over_limit_inputs_return_422_and_store_nothing(client, engine):
    for payload in (
        {"title": "x" * 201},
        {"title": "   "},
        {"title": ""},
        {"title": "ok", "body": "b" * 10_001},
        {"body": "missing title"},
        {"title": "ok", "id": str(uuid.uuid4())},
        {"title": "ok", "created_at": "2020-01-01T00:00:00Z"},
    ):
        response = client.post("/notes", json=payload)
        assert response.status_code == 422, payload
        data = response.json()
        assert data["detail"] == "Validation failed"
        assert data["errors"] and all(e["field"] and e["message"] for e in data["errors"])

    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM notes")).scalar_one() == 0


def test_patch_invalid_leaves_row_unchanged(client):
    note = client.post("/notes", json={"title": "keep", "body": "b"}).json()
    for payload in ({}, {"title": None}, {"title": "x" * 201}, {"title": "  "}):
        assert client.patch(f"/notes/{note['id']}", json=payload).status_code == 422
    assert client.get(f"/notes/{note['id']}").json() == note


def test_patch_body_only_keeps_title_and_created_at(client):
    note = client.post("/notes", json={"title": "title", "body": "old"}).json()
    patched = client.patch(f"/notes/{note['id']}", json={"body": "new"})
    assert patched.status_code == 200
    data = patched.json()
    assert data["title"] == "title"
    assert data["body"] == "new"
    assert data["created_at"] == note["created_at"]
    assert datetime.fromisoformat(data["updated_at"]) >= datetime.fromisoformat(note["updated_at"])
    # Persisted, not just returned.
    assert client.get(f"/notes/{note['id']}").json() == data


def test_data_persists_across_app_instances(client):
    note = client.post("/notes", json={"title": "persist"}).json()
    other = TestClient(create_app())
    assert other.get(f"/notes/{note['id']}").json() == note


def test_list_limit_bounds_against_db(client, engine):
    # Bulk insert 105 rows directly for speed.
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO notes (id, title) VALUES (:id, :title)"),
            [{"id": uuid.uuid4(), "title": f"n{i}"} for i in range(105)],
        )

    assert len(client.get("/notes").json()["items"]) == 20
    assert len(client.get("/notes", params={"limit": 100}).json()["items"]) == 100
    assert client.get("/notes", params={"limit": 101}).status_code == 422
    assert client.get("/notes", params={"limit": 0}).status_code == 422
    assert client.get("/notes", params={"offset": -1}).status_code == 422
    assert len(client.get("/notes", params={"limit": 100, "offset": 100}).json()["items"]) == 5
    assert client.get("/notes", params={"offset": 1000}).json()["items"] == []


def test_list_ties_on_created_at_ordered_by_id_desc(client, engine):
    # Rows inserted in one transaction share the same now() timestamp.
    ids = [uuid.uuid4() for _ in range(4)]
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO notes (id, title) VALUES (:id, :title)"),
            [{"id": i, "title": "same"} for i in ids],
        )
    items = client.get("/notes").json()["items"]
    assert [n["id"] for n in items] == [str(i) for i in sorted(ids, reverse=True)]


def test_list_returns_timezone_aware_timestamps(client):
    client.post("/notes", json={"title": "tz"})
    item = client.get("/notes").json()["items"][0]
    assert datetime.fromisoformat(item["created_at"]).tzinfo is not None
    assert datetime.fromisoformat(item["updated_at"]).tzinfo is not None


def test_migrated_schema_matches_models(engine):
    with engine.connect() as conn:
        diffs = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    # Ignore alembic_version-only noise; anything about 'notes' is a real drift.
    assert [d for d in diffs if "notes" in repr(d)] == []


def test_alembic_cli_upgrade_head_is_idempotent():
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=REPO_ROOT,
        env=os.environ.copy(),
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    current = subprocess.run(
        [sys.executable, "-m", "alembic", "current"],
        cwd=REPO_ROOT,
        env=os.environ.copy(),
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert current.returncode == 0, current.stderr
    assert "0001" in current.stdout


def test_readyz_503_with_unreachable_database(monkeypatch):
    from notes_service import db

    # Port 1 on localhost: nothing listens, connection is refused quickly.
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@127.0.0.1:1/none")
    db.get_engine.cache_clear()
    db.get_sessionmaker.cache_clear()
    try:
        response = TestClient(create_app()).get("/readyz")
        assert response.status_code == 503
        assert response.json() == {"status": "unavailable"}
        assert TestClient(create_app()).get("/healthz").status_code == 200
    finally:
        db.get_engine.cache_clear()
        db.get_sessionmaker.cache_clear()
