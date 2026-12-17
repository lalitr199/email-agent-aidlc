import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError


def test_crud_round_trip(db_client):
    created = db_client.post("/notes", json={"title": " First ", "body": "hello"})
    assert created.status_code == 201
    note = created.json()
    assert note["title"] == "First"

    fetched = db_client.get(f"/notes/{note['id']}")
    assert fetched.status_code == 200
    assert fetched.json() == note

    patched = db_client.patch(f"/notes/{note['id']}", json={"body": ""})
    assert patched.status_code == 200
    assert patched.json()["body"] == ""
    assert patched.json()["title"] == "First"

    assert db_client.delete(f"/notes/{note['id']}").status_code == 204
    assert db_client.get(f"/notes/{note['id']}").status_code == 404
    assert db_client.delete(f"/notes/{note['id']}").status_code == 404


def test_list_newest_first_with_limit_offset(db_client):
    ids = [db_client.post("/notes", json={"title": f"n{i}"}).json()["id"] for i in range(5)]
    newest_first = list(reversed(ids))

    assert [n["id"] for n in db_client.get("/notes").json()] == newest_first
    page = db_client.get("/notes", params={"limit": 2, "offset": 2}).json()
    assert [n["id"] for n in page] == newest_first[2:4]


def test_patch_advances_updated_at_only(db_client):
    note = db_client.post("/notes", json={"title": "t"}).json()
    updated = db_client.patch(f"/notes/{note['id']}", json={"title": "u"}).json()
    assert updated["created_at"] == note["created_at"]
    assert updated["updated_at"] > note["updated_at"]


def test_unknown_ids_return_404(db_client):
    assert db_client.get(f"/notes/{uuid.uuid4()}").status_code == 404
    assert db_client.patch(f"/notes/{uuid.uuid4()}", json={"title": "x"}).status_code == 404


def test_db_rejects_overlong_title(clean_db):
    # VARCHAR(200) rejects this (DataError) before the CHECK constraint is evaluated.
    with pytest.raises(DBAPIError):
        with clean_db.begin() as conn:
            conn.execute(
                text("INSERT INTO notes (id, title) VALUES (:id, :title)"),
                {"id": uuid.uuid4(), "title": "x" * 201},
            )


def test_db_rejects_empty_title(clean_db):
    with pytest.raises(IntegrityError, match="ck_notes_title_length"):
        with clean_db.begin() as conn:
            conn.execute(
                text("INSERT INTO notes (id, title) VALUES (:id, '')"),
                {"id": uuid.uuid4()},
            )


def test_db_rejects_overlong_body(clean_db):
    with pytest.raises(IntegrityError, match="ck_notes_body_length"):
        with clean_db.begin() as conn:
            conn.execute(
                text("INSERT INTO notes (id, title, body) VALUES (:id, 't', :body)"),
                {"id": uuid.uuid4(), "body": "x" * 10_001},
            )
