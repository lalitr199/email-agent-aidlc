"""Fixtures for integration tests against a real PostgreSQL database.

All tests in this directory are marked ``integration`` and skipped when DATABASE_URL is unset.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from notes_service.db import get_engine, get_sessionmaker
from notes_service.main import create_app

SKIP_REASON = "DATABASE_URL not set; integration tests require PostgreSQL"
REPO_ROOT = Path(__file__).resolve().parents[2]
INTEGRATION_DIR = Path(__file__).resolve().parent


def pytest_collection_modifyitems(config, items):
    has_db = bool(os.environ.get("DATABASE_URL", "").strip())
    for item in items:
        if INTEGRATION_DIR not in Path(str(item.fspath)).resolve().parents:
            continue
        item.add_marker(pytest.mark.integration)
        if not has_db:
            item.add_marker(pytest.mark.skip(reason=SKIP_REASON))


def alembic_config() -> Config:
    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "migrations"))
    return cfg


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    get_engine.cache_clear()
    get_sessionmaker.cache_clear()
    command.upgrade(alembic_config(), "head")
    eng = get_engine()
    yield eng
    eng.dispose()


@pytest.fixture(autouse=True)
def clean_notes(engine: Engine) -> Iterator[None]:
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE TABLE notes"))
    yield


@pytest.fixture
def client(engine: Engine) -> TestClient:
    return TestClient(create_app())
