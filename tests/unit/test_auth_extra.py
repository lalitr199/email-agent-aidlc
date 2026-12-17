"""Extra edge cases for HTTP Basic authentication on the notes API."""

import base64

import pytest
from fastapi.testclient import TestClient

from notes_service.main import create_app
from notes_service.repository import get_repository
from notes_service.routes.health import get_db_check
from tests.conftest import basic_auth_header
from tests.fakes import InMemoryNoteRepository, StubDbCheck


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


MALFORMED = {
    "not_base64": "Basic !!!notbase64",
    "no_colon": "Basic " + base64.b64encode(b"admin").decode(),
    "scheme_only": "Basic",
    "digest": "Digest username=admin",
}


@pytest.mark.parametrize("value", MALFORMED.values(), ids=MALFORMED.keys())
def test_malformed_authorization_header_returns_401(anon_client, value):
    _assert_unauthorized(anon_client.get("/notes", headers={"Authorization": value}))


@pytest.mark.parametrize("value", MALFORMED.values(), ids=MALFORMED.keys())
def test_malformed_auth_with_invalid_body_returns_401_not_422(anon_client, repo, value):
    response = anon_client.post("/notes", json={"title": ""}, headers={"Authorization": value})
    _assert_unauthorized(response)
    assert repo.list(limit=100, offset=0) == []


def test_unauthenticated_patch_and_delete_do_not_change_note(anon_client, repo):
    admin = basic_auth_header("admin", "admin")
    note = anon_client.post("/notes", json={"title": "keep"}, headers=admin).json()

    _assert_unauthorized(anon_client.patch(f"/notes/{note['id']}", json={"title": "changed"}))
    _assert_unauthorized(anon_client.delete(f"/notes/{note['id']}"))

    current = anon_client.get(f"/notes/{note['id']}", headers=admin)
    assert current.status_code == 200
    assert current.json() == note


def test_unauthenticated_invalid_patch_returns_401(anon_client):
    _assert_unauthorized(anon_client.patch("/notes/not-a-uuid", json={}))


def test_authenticated_unknown_note_still_404_with_detail(anon_client):
    response = anon_client.get("/notes/not-a-uuid", headers=basic_auth_header("admin", "admin"))
    assert response.status_code == 404
    assert response.json() == {"detail": "Note not found"}
    assert "www-authenticate" not in response.headers


def test_password_containing_colon(anon_client, monkeypatch):
    monkeypatch.setenv("BASIC_AUTH_USERNAME", "zoe")
    monkeypatch.setenv("BASIC_AUTH_PASSWORD", "pa:ss:word")

    ok = anon_client.get("/notes", headers=basic_auth_header("zoe", "pa:ss:word"))
    assert ok.status_code == 200

    _assert_unauthorized(anon_client.get("/notes", headers=basic_auth_header("zoe", "pa:ss")))
    _assert_unauthorized(anon_client.get("/notes", headers=basic_auth_header("admin", "admin")))


@pytest.mark.xfail(
    reason="FastAPI HTTPBasic decodes credentials as ASCII, so non-ASCII credentials "
    "can never authenticate (reported as an app issue)",
    strict=False,
)
def test_non_ascii_credentials(anon_client, monkeypatch):
    monkeypatch.setenv("BASIC_AUTH_USERNAME", "zoë")
    monkeypatch.setenv("BASIC_AUTH_PASSWORD", "wörd")
    token = base64.b64encode("zoë:wörd".encode()).decode()
    ok = anon_client.get("/notes", headers={"Authorization": f"Basic {token}"})
    assert ok.status_code == 200


def test_non_ascii_credentials_never_crash(anon_client):
    token = base64.b64encode("zoë:wörd".encode()).decode()
    _assert_unauthorized(anon_client.get("/notes", headers={"Authorization": f"Basic {token}"}))


def test_only_username_set_keeps_defaults(anon_client, monkeypatch):
    monkeypatch.setenv("BASIC_AUTH_USERNAME", "alice")
    monkeypatch.delenv("BASIC_AUTH_PASSWORD", raising=False)
    assert anon_client.get("/notes", headers=basic_auth_header("admin", "admin")).status_code == 200


def test_env_change_takes_effect_without_new_app(anon_client, monkeypatch):
    admin = basic_auth_header("admin", "admin")
    assert anon_client.get("/notes", headers=admin).status_code == 200
    monkeypatch.setenv("BASIC_AUTH_USERNAME", "u")
    monkeypatch.setenv("BASIC_AUTH_PASSWORD", "p")
    _assert_unauthorized(anon_client.get("/notes", headers=admin))
    assert anon_client.get("/notes", headers=basic_auth_header("u", "p")).status_code == 200


@pytest.mark.parametrize("path", ["/healthz", "/readyz", "/openapi.json", "/docs"])
def test_public_endpoints_ignore_bad_credentials(anon_client, path):
    response = anon_client.get(path, headers=basic_auth_header("bad", "bad"))
    assert response.status_code == 200


def test_readyz_503_without_auth(repo):
    app = create_app()
    app.dependency_overrides[get_db_check] = lambda: StubDbCheck(healthy=False)
    with TestClient(app) as anon:
        response = anon.get("/readyz")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
