import uuid

import pytest
from fastapi.testclient import TestClient

from notes_service.config import get_basic_auth_credentials
from notes_service.main import create_app
from notes_service.repository import get_repository
from notes_service.routes.health import get_db_check
from tests.conftest import basic_auth_header
from tests.fakes import InMemoryNoteRepository, StubDbCheck

NOTE_ID = str(uuid.uuid4())

ROUTES = [
    ("GET", "/notes", None),
    ("POST", "/notes", {"title": "t"}),
    ("GET", f"/notes/{NOTE_ID}", None),
    ("PATCH", f"/notes/{NOTE_ID}", {"title": "t"}),
    ("DELETE", f"/notes/{NOTE_ID}", None),
]


def _basic(user: str, password: str) -> dict[str, str]:
    return basic_auth_header(user, password)


ADMIN = _basic("admin", "admin")

BAD_HEADERS = {
    "no_auth": {},
    "wrong_user": _basic("root", "admin"),
    "wrong_password": _basic("admin", "wrong"),
    "bearer": {"Authorization": "Bearer admin"},
    "empty_basic": _basic("", ""),
}


@pytest.fixture
def anon_client(repo: InMemoryNoteRepository):
    app = create_app()
    app.dependency_overrides[get_repository] = lambda: repo
    app.dependency_overrides[get_db_check] = lambda: StubDbCheck(healthy=True)
    with TestClient(app) as test_client:
        yield test_client


def _assert_unauthorized(response) -> None:
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Basic"
    assert response.json() == {"detail": "Not authenticated"}


@pytest.mark.parametrize("headers", BAD_HEADERS.values(), ids=BAD_HEADERS.keys())
@pytest.mark.parametrize(("method", "path", "body"), ROUTES)
def test_notes_routes_reject_bad_credentials(anon_client, method, path, body, headers):
    response = anon_client.request(method, path, json=body, headers=headers)
    _assert_unauthorized(response)


@pytest.mark.parametrize(("method", "path", "body"), ROUTES)
def test_notes_routes_accept_default_credentials(anon_client, method, path, body):
    response = anon_client.request(method, path, json=body, headers=ADMIN)
    assert response.status_code != 401


def test_crud_with_default_credentials(anon_client):
    created = anon_client.post("/notes", json={"title": "hello"}, headers=ADMIN)
    assert created.status_code == 201
    note_id = created.json()["id"]
    assert anon_client.get("/notes", headers=ADMIN).json()[0]["id"] == note_id
    assert anon_client.get(f"/notes/{note_id}", headers=ADMIN).status_code == 200
    assert (
        anon_client.patch(f"/notes/{note_id}", json={"body": "b"}, headers=ADMIN).status_code == 200
    )
    assert anon_client.delete(f"/notes/{note_id}", headers=ADMIN).status_code == 204
    assert anon_client.get(f"/notes/{note_id}", headers=ADMIN).status_code == 404


def test_authenticated_invalid_body_still_422(anon_client):
    response = anon_client.post("/notes", json={"title": ""}, headers=ADMIN)
    assert response.status_code == 422
    assert isinstance(response.json()["errors"], list)


def test_unauthenticated_invalid_post_returns_401_and_saves_nothing(anon_client, repo):
    response = anon_client.post("/notes", json={"title": "", "extra": 1})
    _assert_unauthorized(response)
    assert repo.list(limit=100, offset=0) == []


@pytest.mark.parametrize("headers", BAD_HEADERS.values(), ids=BAD_HEADERS.keys())
def test_unauthenticated_malformed_json_returns_401(anon_client, repo, headers):
    response = anon_client.post(
        "/notes", content=b"{not json", headers={**headers, "Content-Type": "application/json"}
    )
    _assert_unauthorized(response)
    assert repo.list(limit=100, offset=0) == []


def test_unauthenticated_bad_query_returns_401(anon_client):
    _assert_unauthorized(anon_client.get("/notes", params={"limit": 0}))


def test_authenticated_malformed_json_still_422(anon_client):
    response = anon_client.post(
        "/notes", content=b"{not json", headers={**ADMIN, "Content-Type": "application/json"}
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "Request body is not valid JSON"


def test_unauthenticated_valid_post_saves_nothing(anon_client, repo):
    _assert_unauthorized(anon_client.post("/notes", json={"title": "secret"}))
    assert repo.list(limit=100, offset=0) == []


def test_custom_credentials_from_environment(anon_client, monkeypatch):
    monkeypatch.setenv("BASIC_AUTH_USERNAME", "alice")
    monkeypatch.setenv("BASIC_AUTH_PASSWORD", "s3cret-pw")

    _assert_unauthorized(anon_client.get("/notes", headers=ADMIN))
    _assert_unauthorized(anon_client.get("/notes", headers=_basic("alice", "admin")))
    _assert_unauthorized(anon_client.get("/notes", headers=_basic("admin", "s3cret-pw")))
    assert anon_client.get("/notes", headers=_basic("alice", "s3cret-pw")).status_code == 200


@pytest.mark.parametrize("path", ["/healthz", "/readyz"])
def test_health_endpoints_need_no_auth(anon_client, path):
    response = anon_client.get(path)
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_credentials_default_to_admin():
    assert get_basic_auth_credentials() == ("admin", "admin")


@pytest.mark.parametrize(
    ("user", "password"), [("", ""), ("alice", ""), ("", "pw")], ids=["both", "pw", "user"]
)
def test_credentials_fall_back_to_defaults_when_empty(monkeypatch, user, password):
    monkeypatch.setenv("BASIC_AUTH_USERNAME", user)
    monkeypatch.setenv("BASIC_AUTH_PASSWORD", password)
    assert get_basic_auth_credentials() == ("admin", "admin")


def test_credentials_read_from_environment_each_call(monkeypatch):
    monkeypatch.setenv("BASIC_AUTH_USERNAME", "bob")
    monkeypatch.setenv("BASIC_AUTH_PASSWORD", "pw")
    assert get_basic_auth_credentials() == ("bob", "pw")
    monkeypatch.setenv("BASIC_AUTH_PASSWORD", "other")
    assert get_basic_auth_credentials() == ("bob", "other")
