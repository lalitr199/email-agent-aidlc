import base64

import pytest
from fastapi.testclient import TestClient

from notes_service.main import create_app
from notes_service.repository import get_repository
from notes_service.routes.health import get_db_check
from tests.fakes import InMemoryNoteRepository, StubDbCheck


def basic_auth_header(username: str, password: str) -> dict[str, str]:
    token = base64.b64encode(f"{username}:{password}".encode()).decode("ascii")
    return {"Authorization": f"Basic {token}"}


ADMIN_AUTH_HEADERS = basic_auth_header("admin", "admin")


@pytest.fixture(autouse=True)
def _default_basic_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every test start from the default admin/admin credentials."""
    monkeypatch.delenv("BASIC_AUTH_USERNAME", raising=False)
    monkeypatch.delenv("BASIC_AUTH_PASSWORD", raising=False)


@pytest.fixture
def repo() -> InMemoryNoteRepository:
    return InMemoryNoteRepository()


@pytest.fixture
def db_check() -> StubDbCheck:
    return StubDbCheck(healthy=True)


@pytest.fixture
def client(repo: InMemoryNoteRepository, db_check: StubDbCheck):
    app = create_app()
    app.dependency_overrides[get_repository] = lambda: repo
    app.dependency_overrides[get_db_check] = lambda: db_check
    with TestClient(app, headers=ADMIN_AUTH_HEADERS) as test_client:
        yield test_client
