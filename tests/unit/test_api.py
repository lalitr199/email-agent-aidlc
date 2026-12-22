import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from notes_service.main import create_app
from notes_service.repository import get_repository


@dataclass
class FakeNote:
    id: uuid.UUID
    title: str
    body: str | None
    created_at: datetime
    updated_at: datetime


class FakeRepository:
    """In-memory stand-in for NoteRepository."""

    def __init__(self) -> None:
        self.notes: dict[uuid.UUID, FakeNote] = {}
        self._clock = datetime(2026, 1, 1, tzinfo=UTC)

    def _now(self) -> datetime:
        self._clock += timedelta(seconds=1)
        return self._clock

    def create(self, title: str, body: str | None) -> FakeNote:
        now = self._now()
        note = FakeNote(uuid.uuid4(), title, body, now, now)
        self.notes[note.id] = note
        return note

    def list(self, limit: int, offset: int) -> list[FakeNote]:
        ordered = sorted(self.notes.values(), key=lambda n: (n.created_at, n.id), reverse=True)
        return ordered[offset : offset + limit]

    def get(self, note_id: uuid.UUID) -> FakeNote | None:
        return self.notes.get(note_id)

    def update(self, note_id: uuid.UUID, changes: dict[str, Any]) -> FakeNote | None:
        note = self.notes.get(note_id)
        if note is None:
            return None
        for field, value in changes.items():
            setattr(note, field, value)
        note.updated_at = self._now()
        return note

    def delete(self, note_id: uuid.UUID) -> bool:
        return self.notes.pop(note_id, None) is not None


@pytest.fixture
def repo() -> FakeRepository:
    return FakeRepository()


@pytest.fixture
def client(repo: FakeRepository) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_repository] = lambda: repo
    return TestClient(app)


def _assert_validation_shape(response, field_fragment: str | None = None):
    assert response.status_code == 422
    data = response.json()
    assert data["detail"] == "Validation failed"
    assert isinstance(data["errors"], list) and data["errors"]
    for err in data["errors"]:
        assert set(err) == {"field", "message"}
        assert isinstance(err["message"], str) and err["message"]
    if field_fragment is not None:
        assert any(field_fragment in err["field"] for err in data["errors"])


def test_create_note_returns_201(client):
    response = client.post("/notes", json={"title": "  Hello ", "body": "World"})
    assert response.status_code == 201
    data = response.json()
    assert data["title"] == "Hello"
    assert data["body"] == "World"
    uuid.UUID(data["id"])
    assert data["created_at"] and data["updated_at"]


def test_create_without_body(client):
    response = client.post("/notes", json={"title": "t"})
    assert response.status_code == 201
    assert response.json()["body"] is None


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({}, "body.title"),
        ({"title": ""}, "body.title"),
        ({"title": "   "}, "body.title"),
        ({"title": "x" * 201}, "body.title"),
        ({"title": "t", "body": "b" * 10_001}, "body.body"),
        ({"title": "t", "id": str(uuid.uuid4())}, "body.id"),
    ],
)
def test_create_invalid_input_returns_422(client, payload, field):
    _assert_validation_shape(client.post("/notes", json=payload), field)


def test_create_malformed_json_returns_422(client):
    response = client.post(
        "/notes", content="{not json", headers={"Content-Type": "application/json"}
    )
    _assert_validation_shape(response)


def test_get_note(client):
    created = client.post("/notes", json={"title": "t"}).json()
    response = client.get(f"/notes/{created['id']}")
    assert response.status_code == 200
    assert response.json() == created


def test_get_unknown_note_returns_404(client):
    response = client.get(f"/notes/{uuid.uuid4()}")
    assert response.status_code == 404
    assert response.json() == {"detail": "Note not found"}


def test_malformed_uuid_returns_422(client):
    _assert_validation_shape(client.get("/notes/not-a-uuid"), "path.note_id")
    _assert_validation_shape(client.patch("/notes/not-a-uuid", json={"title": "x"}))
    _assert_validation_shape(client.delete("/notes/not-a-uuid"))


def test_list_newest_first_with_limit_offset(client):
    ids = [client.post("/notes", json={"title": f"n{i}"}).json()["id"] for i in range(5)]
    response = client.get("/notes")
    assert response.status_code == 200
    data = response.json()
    assert data["limit"] == 20 and data["offset"] == 0
    assert [n["id"] for n in data["items"]] == list(reversed(ids))

    page = client.get("/notes", params={"limit": 2, "offset": 1}).json()
    assert page["limit"] == 2 and page["offset"] == 1
    assert [n["id"] for n in page["items"]] == [ids[3], ids[2]]


def test_list_empty(client):
    assert client.get("/notes").json() == {"items": [], "limit": 20, "offset": 0}


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"limit": 0}, "query.limit"),
        ({"limit": 101}, "query.limit"),
        ({"limit": "abc"}, "query.limit"),
        ({"offset": -1}, "query.offset"),
        ({"offset": "x"}, "query.offset"),
    ],
)
def test_list_invalid_pagination_returns_422(client, params, field):
    _assert_validation_shape(client.get("/notes", params=params), field)


def test_list_limit_max_accepted(client):
    assert client.get("/notes", params={"limit": 100}).status_code == 200


def test_patch_updates_fields(client):
    created = client.post("/notes", json={"title": "t", "body": "b"}).json()
    response = client.patch(f"/notes/{created['id']}", json={"title": " new "})
    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "new"
    assert data["body"] == "b"
    assert data["created_at"] == created["created_at"]
    assert data["updated_at"] > created["updated_at"]

    cleared = client.patch(f"/notes/{created['id']}", json={"body": None}).json()
    assert cleared["body"] is None
    assert cleared["title"] == "new"


@pytest.mark.parametrize(
    "payload",
    [{}, {"title": None}, {"title": ""}, {"body": "b" * 10_001}, {"created_at": "x"}],
)
def test_patch_invalid_returns_422(client, payload):
    created = client.post("/notes", json={"title": "t"}).json()
    _assert_validation_shape(client.patch(f"/notes/{created['id']}", json=payload))


def test_patch_unknown_returns_404(client):
    response = client.patch(f"/notes/{uuid.uuid4()}", json={"title": "x"})
    assert response.status_code == 404
    assert response.json() == {"detail": "Note not found"}


def test_delete_returns_204_empty_body(client):
    created = client.post("/notes", json={"title": "t"}).json()
    response = client.delete(f"/notes/{created['id']}")
    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"/notes/{created['id']}").status_code == 404


def test_delete_unknown_returns_404(client):
    response = client.delete(f"/notes/{uuid.uuid4()}")
    assert response.status_code == 404
    assert response.json() == {"detail": "Note not found"}
