import pytest

from notes_service import db
from notes_service.config import get_database_url, normalize_database_url


def test_normalizes_postgresql_scheme():
    assert normalize_database_url("postgresql://u:p@h/db") == "postgresql+psycopg://u:p@h/db"


def test_normalizes_postgres_scheme():
    assert normalize_database_url("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"


def test_already_normalized_url_unchanged():
    url = "postgresql+psycopg://u:p@h:5432/db"
    assert normalize_database_url(url) == url


def test_get_database_url_none_when_unset(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert get_database_url() is None


def test_get_database_url_normalizes_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@h/db")
    assert get_database_url() == "postgresql+psycopg://u:p@h/db"


@pytest.fixture
def fresh_engine_cache():
    db.get_engine.cache_clear()
    db.get_sessionmaker.cache_clear()
    yield
    db.get_engine.cache_clear()
    db.get_sessionmaker.cache_clear()


def test_get_engine_requires_database_url(monkeypatch: pytest.MonkeyPatch, fresh_engine_cache):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL is not set"):
        db.get_engine()


def test_check_database_false_when_unset(monkeypatch: pytest.MonkeyPatch, fresh_engine_cache):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert db.check_database() is False


def test_check_database_false_when_unreachable(monkeypatch: pytest.MonkeyPatch, fresh_engine_cache):
    # Port 1 on localhost is closed; the connection is refused immediately.
    monkeypatch.setenv("DATABASE_URL", "postgresql://nobody:nothing@127.0.0.1:1/none")
    assert db.check_database() is False
