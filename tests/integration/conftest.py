"""Fixtures for PostgreSQL integration tests.

These tests need DATABASE_URL pointing at a disposable database: the notes
table is truncated before every test and the migration test drops it.
"""

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from tests.conftest import ADMIN_AUTH_HEADERS

REPO_ROOT = Path(__file__).resolve().parents[2]

requires_db = pytest.mark.skipif(
    not os.environ.get("DATABASE_URL"),
    reason="DATABASE_URL not set; skipping PostgreSQL integration tests",
)


def pytest_collection_modifyitems(config, items):
    here = Path(__file__).parent
    for item in items:
        if here in Path(str(item.fspath)).parents:
            item.add_marker(pytest.mark.integration)
            item.add_marker(requires_db)


def alembic_config() -> Config:
    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "migrations"))
    cfg.attributes["configure_logger"] = False
    return cfg


@pytest.fixture(scope="session")
def migrated() -> Config:
    cfg = alembic_config()
    command.upgrade(cfg, "head")
    return cfg


@pytest.fixture
def engine(migrated) -> Engine:
    from notes_service.db import get_engine

    return get_engine()


@pytest.fixture
def clean_db(engine: Engine) -> Engine:
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE TABLE notes"))
    return engine


@pytest.fixture
def db_client(clean_db):
    from notes_service.main import create_app

    with TestClient(create_app(), headers=ADMIN_AUTH_HEADERS) as client:
        yield client
