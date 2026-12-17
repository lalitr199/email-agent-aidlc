import uuid
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from tests.fakes import InMemoryNoteRepository


def assert_422(response) -> dict:
    assert response.status_code == 422, response.text
    data = response.json()
    assert isinstance(data["detail"], str) and data["detail"]
    assert isinstance(data["errors"], list) and data["errors"]
    for item in data["errors"]:
        assert isinstance(item["field"], str)
        assert isinstance(item["message"], str)
    return data


def create(client: TestClient, title: str = "Title", body: str | None = None) -> dict:
    payload: dict = {"title": title}
    if body is not None:
        payload["body"] = body
    response = client.post("/notes", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


# --- create ---------------------------------------------------------------


def test_create_returns_201_and_note(client: TestClient):
    response = client.post("/notes", json={"title": "  Hello  ", "body": "World"})
    assert response.status_code == 201
    note = response.json()
    assert set(note) == {"id", "title", "body", "created_at", "updated_at"}
    uuid.UUID(note["id"])
    assert note["title"] == "Hello"
    assert note["body"] == "World"
    assert datetime.fromisoformat(note["created_at"]).tzinfo is not None
    assert datetime.fromisoformat(note["updated_at"]).tzinfo is not None


def test_create_body_defaults_to_empty(client: TestClient):
    assert create(client)["body"] == ""


def test_create_accepts_max_lengths(client: TestClient):
    note = create(client, title="t" * 200, body="b" * 10_000)
    assert len(note["title"]) == 200
    assert len(note["body"]) == 10_000


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({}, "body.title"),
        ({"title": ""}, "body.title"),
        ({"title": "   "}, "body.title"),
        ({"title": "x" * 201}, "body.title"),
        ({"title": None}, "body.title"),
        ({"title": "ok", "body": "x" * 10_001}, "body.body"),
        ({"title": "ok", "body": None}, "body.body"),
        ({"title": "ok", "colour": "red"}, "body.colour"),
        ({"title": 123}, "body.title"),
    ],
)
def test_create_invalid_returns_422(client: TestClient, payload: dict, field: str):
    data = assert_422(client.post("/notes", json=payload))
    assert field in [e["field"] for e in data["errors"]]


def test_create_error_message_is_readable(client: TestClient):
    data = assert_422(client.post("/notes", json={"title": ""}))
    assert data["detail"] == "title: String should have at least 1 character"


def test_create_malformed_json_returns_422(client: TestClient):
    response = client.post(
        "/notes", content=b"{not json", headers={"Content-Type": "application/json"}
    )
    data = assert_422(response)
    assert data["detail"] == "Request body is not valid JSON"


def test_create_missing_body_returns_422(client: TestClient):
    data = assert_422(client.post("/notes"))
    assert data["detail"] == "Request body is required"


def test_create_non_object_body_returns_422(client: TestClient):
    assert_422(client.post("/notes", json=["a"]))


# --- list -----------------------------------------------------------------


def test_list_empty(client: TestClient):
    response = client.get("/notes")
    assert response.status_code == 200
    assert response.json() == []


def test_list_newest_first(client: TestClient):
    ids = [create(client, title=f"n{i}")["id"] for i in range(3)]
    listed = [n["id"] for n in client.get("/notes").json()]
    assert listed == list(reversed(ids))


def test_list_default_limit_is_20(client: TestClient, repo: InMemoryNoteRepository):
    for i in range(25):
        repo.create(f"n{i}", "")
    assert len(client.get("/notes").json()) == 20


def test_list_limit_and_offset(client: TestClient):
    ids = [create(client, title=f"n{i}")["id"] for i in range(5)]
    newest_first = list(reversed(ids))
    response = client.get("/notes", params={"limit": 2, "offset": 1})
    assert response.status_code == 200
    assert [n["id"] for n in response.json()] == newest_first[1:3]


def test_list_limit_max_100(client: TestClient, repo: InMemoryNoteRepository):
    for i in range(105):
        repo.create(f"n{i}", "")
    assert len(client.get("/notes", params={"limit": 100}).json()) == 100


def test_list_offset_past_end(client: TestClient):
    create(client)
    assert client.get("/notes", params={"offset": 10}).json() == []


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
def test_list_invalid_params_return_422(client: TestClient, params: dict, field: str):
    data = assert_422(client.get("/notes", params=params))
    assert data["errors"][0]["field"] == field


# --- get ------------------------------------------------------------------


def test_get_existing(client: TestClient):
    note = create(client, body="text")
    response = client.get(f"/notes/{note['id']}")
    assert response.status_code == 200
    assert response.json() == note


def test_get_unknown_returns_404(client: TestClient):
    response = client.get(f"/notes/{uuid.uuid4()}")
    assert response.status_code == 404
    assert response.json() == {"detail": "Note not found"}


def test_get_invalid_id_returns_404(client: TestClient):
    response = client.get("/notes/not-a-uuid")
    assert response.status_code == 404
    assert response.json() == {"detail": "Note not found"}


# --- patch ----------------------------------------------------------------


def test_patch_title_only(client: TestClient):
    note = create(client, title="old", body="keep")
    response = client.patch(f"/notes/{note['id']}", json={"title": " new "})
    assert response.status_code == 200
    updated = response.json()
    assert updated["title"] == "new"
    assert updated["body"] == "keep"
    assert updated["created_at"] == note["created_at"]
    assert updated["updated_at"] > note["updated_at"]


def test_patch_body_only_and_clear(client: TestClient):
    note = create(client, title="t", body="something")
    response = client.patch(f"/notes/{note['id']}", json={"body": ""})
    assert response.status_code == 200
    assert response.json()["body"] == ""
    assert response.json()["title"] == "t"


def test_patch_both_fields(client: TestClient):
    note = create(client)
    response = client.patch(f"/notes/{note['id']}", json={"title": "a", "body": "b"})
    assert response.status_code == 200
    assert (response.json()["title"], response.json()["body"]) == ("a", "b")
    assert client.get(f"/notes/{note['id']}").json()["title"] == "a"


def test_patch_unknown_returns_404(client: TestClient):
    response = client.patch(f"/notes/{uuid.uuid4()}", json={"title": "x"})
    assert response.status_code == 404


def test_patch_invalid_id_returns_404(client: TestClient):
    assert client.patch("/notes/123", json={"title": "x"}).status_code == 404


def test_patch_empty_object_returns_422(client: TestClient):
    note = create(client)
    data = assert_422(client.patch(f"/notes/{note['id']}", json={}))
    assert "at least one of title or body must be provided" in data["detail"]


@pytest.mark.parametrize(
    "payload",
    [
        {"title": None},
        {"body": None},
        {"title": ""},
        {"title": "x" * 201},
        {"body": "x" * 10_001},
        {"unknown": 1},
    ],
)
def test_patch_invalid_returns_422(client: TestClient, payload: dict):
    note = create(client)
    assert_422(client.patch(f"/notes/{note['id']}", json=payload))
    # The note is unchanged after a rejected update.
    assert client.get(f"/notes/{note['id']}").json() == note


def test_patch_null_title_message(client: TestClient):
    note = create(client)
    data = assert_422(client.patch(f"/notes/{note['id']}", json={"title": None}))
    assert data["detail"] == "title: must not be null"


# --- delete ---------------------------------------------------------------


def test_delete_then_get_404(client: TestClient):
    note = create(client)
    response = client.delete(f"/notes/{note['id']}")
    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"/notes/{note['id']}").status_code == 404
    assert client.delete(f"/notes/{note['id']}").status_code == 404


def test_delete_unknown_returns_404(client: TestClient):
    assert client.delete(f"/notes/{uuid.uuid4()}").status_code == 404


def test_delete_invalid_id_returns_404(client: TestClient):
    assert client.delete("/notes/nope").status_code == 404
