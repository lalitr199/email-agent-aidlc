import uuid
from datetime import datetime

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DataError, IntegrityError


def test_crud_round_trip(client):
    created = client.post("/notes", json={"title": " First ", "body": "hello"})
    assert created.status_code == 201
    note = created.json()
    assert note["title"] == "First"
    note_id = note["id"]

    fetched = client.get(f"/notes/{note_id}")
    assert fetched.status_code == 200
    assert fetched.json() == note

    patched = client.patch(f"/notes/{note_id}", json={"body": None})
    assert patched.status_code == 200
    assert patched.json()["body"] is None
    assert patched.json()["title"] == "First"

    deleted = client.delete(f"/notes/{note_id}")
    assert deleted.status_code == 204
    assert deleted.content == b""

    assert client.get(f"/notes/{note_id}").status_code == 404
    assert client.delete(f"/notes/{note_id}").status_code == 404
    assert client.patch(f"/notes/{note_id}", json={"title": "x"}).status_code == 404


def test_patch_bumps_updated_at_only(client):
    note = client.post("/notes", json={"title": "t"}).json()
    patched = client.patch(f"/notes/{note['id']}", json={"title": "changed"}).json()

    assert patched["title"] == "changed"
    assert patched["created_at"] == note["created_at"]
    assert datetime.fromisoformat(patched["updated_at"]) > datetime.fromisoformat(
        note["updated_at"]
    )
    assert datetime.fromisoformat(patched["created_at"]).tzinfo is not None


def test_list_ordering_limit_offset(client):
    ids = [client.post("/notes", json={"title": f"n{i}"}).json()["id"] for i in range(5)]

    listing = client.get("/notes").json()
    assert [n["id"] for n in listing["items"]] == list(reversed(ids))
    assert listing["limit"] == 20 and listing["offset"] == 0

    page = client.get("/notes", params={"limit": 2, "offset": 2}).json()
    assert [n["id"] for n in page["items"]] == [ids[2], ids[1]]


def test_unknown_id_returns_404(client):
    response = client.get(f"/notes/{uuid.uuid4()}")
    assert response.status_code == 404
    assert response.json() == {"detail": "Note not found"}


@pytest.mark.parametrize(
    ("title", "body"),
    [("x" * 201, None), ("   ", None), ("ok", "b" * 10_001)],
)
def test_database_rejects_invalid_rows(engine, title, body):
    # Over-long titles are rejected by VARCHAR(200) (DataError) before the CHECK constraint;
    # whitespace-only titles and over-long bodies are rejected by CHECK constraints.
    with pytest.raises((IntegrityError, DataError)), engine.begin() as conn:
        conn.execute(
            text("INSERT INTO notes (id, title, body) VALUES (:id, :title, :body)"),
            {"id": uuid.uuid4(), "title": title, "body": body},
        )
