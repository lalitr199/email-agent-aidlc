"""Additional end-to-end checks of the real app against PostgreSQL."""

import uuid
from datetime import datetime

from sqlalchemy import text


def _row(engine, note_id):
    with engine.connect() as conn:
        return conn.execute(
            text("SELECT title, body, created_at, updated_at FROM notes WHERE id = :id"),
            {"id": uuid.UUID(note_id)},
        ).one_or_none()


def test_create_persists_row_with_defaults(db_client, clean_db):
    note = db_client.post("/notes", json={"title": "  stored  "}).json()
    row = _row(clean_db, note["id"])
    assert row is not None
    assert row.title == "stored"
    assert row.body == ""
    assert row.created_at.tzinfo is not None
    # API timestamps are ISO 8601 with a UTC offset.
    for key in ("created_at", "updated_at"):
        parsed = datetime.fromisoformat(note[key])
        assert parsed.tzinfo is not None


def test_max_length_boundaries_accepted_by_db(db_client):
    resp = db_client.post("/notes", json={"title": "t" * 200, "body": "b" * 10_000})
    assert resp.status_code == 201
    note = db_client.get(f"/notes/{resp.json()['id']}").json()
    assert len(note["title"]) == 200
    assert len(note["body"]) == 10_000


def test_multibyte_lengths_counted_in_characters(db_client):
    # 200 emoji = 800 UTF-8 bytes; must be accepted by both Pydantic and the DB.
    title = "\U0001f600" * 200
    body = "é" * 10_000
    resp = db_client.post("/notes", json={"title": title, "body": body})
    assert resp.status_code == 201, resp.text
    fetched = db_client.get(f"/notes/{resp.json()['id']}").json()
    assert fetched["title"] == title
    assert fetched["body"] == body


def test_invalid_input_returns_422_and_writes_nothing(db_client, clean_db):
    for payload in ({"title": ""}, {"title": "t" * 201}, {"title": "x", "body": "b" * 10_001}):
        resp = db_client.post("/notes", json=payload)
        assert resp.status_code == 422
        data = resp.json()
        assert isinstance(data["detail"], str) and data["detail"]
        assert all({"field", "message"} <= set(e) for e in data["errors"])
    with clean_db.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM notes")).scalar_one() == 0


def test_patch_invalid_does_not_change_row(db_client):
    note = db_client.post("/notes", json={"title": "keep", "body": "b"}).json()
    assert db_client.patch(f"/notes/{note['id']}", json={"title": "  "}).status_code == 422
    assert db_client.patch(f"/notes/{note['id']}", json={}).status_code == 422
    assert db_client.get(f"/notes/{note['id']}").json() == note


def test_patch_strips_title_and_persists(db_client, clean_db):
    note = db_client.post("/notes", json={"title": "a", "body": "keep"}).json()
    resp = db_client.patch(f"/notes/{note['id']}", json={"title": "  new  "})
    assert resp.status_code == 200
    row = _row(clean_db, note["id"])
    assert row.title == "new"
    assert row.body == "keep"


def test_list_default_limit_and_max(db_client, clean_db):
    with clean_db.begin() as conn:
        for i in range(105):
            conn.execute(
                text(
                    "INSERT INTO notes (id, title, created_at, updated_at) "
                    "VALUES (:id, :t, now() - make_interval(secs => :i), now())"
                ),
                {"id": uuid.uuid4(), "t": f"n{i}", "i": i},
            )
    default = db_client.get("/notes").json()
    assert len(default) == 20
    assert [n["title"] for n in default] == [f"n{i}" for i in range(20)]
    assert len(db_client.get("/notes", params={"limit": 100}).json()) == 100
    assert db_client.get("/notes", params={"limit": 101}).status_code == 422
    tail = db_client.get("/notes", params={"limit": 100, "offset": 100}).json()
    assert [n["title"] for n in tail] == [f"n{i}" for i in range(100, 105)]
    assert db_client.get("/notes", params={"offset": 1000}).json() == []


def test_list_tie_breaks_on_id_desc(db_client, clean_db):
    ids = [uuid.uuid4() for _ in range(4)]
    with clean_db.begin() as conn:
        for note_id in ids:
            conn.execute(
                text(
                    "INSERT INTO notes (id, title, created_at, updated_at) "
                    "VALUES (:id, 't', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')"
                ),
                {"id": note_id},
            )
    listed = [n["id"] for n in db_client.get("/notes").json()]
    assert listed == [str(i) for i in sorted(ids, reverse=True)]


def test_delete_removes_row(db_client, clean_db):
    note = db_client.post("/notes", json={"title": "gone"}).json()
    resp = db_client.delete(f"/notes/{note['id']}")
    assert resp.status_code == 204
    assert resp.content == b""
    assert _row(clean_db, note["id"]) is None


def test_invalid_uuid_returns_404_with_db(db_client):
    for method in ("get", "delete"):
        resp = getattr(db_client, method)("/notes/not-a-uuid")
        assert resp.status_code == 404
        assert resp.json() == {"detail": "Note not found"}
    assert db_client.patch("/notes/not-a-uuid", json={"title": "x"}).status_code == 404


def test_patch_updates_updated_at_even_when_unchanged(db_client):
    note = db_client.post("/notes", json={"title": "same"}).json()
    updated = db_client.patch(f"/notes/{note['id']}", json={"title": "same"}).json()
    assert datetime.fromisoformat(updated["updated_at"]) > datetime.fromisoformat(
        note["updated_at"]
    )
    assert updated["created_at"] == note["created_at"]
