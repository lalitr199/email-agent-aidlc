"""Migration/model consistency and Alembic CLI behaviour."""

import os
import subprocess
import sys

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect

from notes_service.models import Base

from .conftest import REPO_ROOT


def test_model_matches_migrated_schema(migrated, engine):
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn)
        diff = compare_metadata(ctx, Base.metadata)
    # Ignore the alembic_version bookkeeping table.
    diff = [d for d in diff if not (d[0] == "remove_table" and d[1].name == "alembic_version")]
    assert diff == [], diff


def test_migrated_column_types(migrated, engine):
    cols = {c["name"]: c for c in inspect(engine).get_columns("notes")}
    assert set(cols) == {"id", "title", "body", "created_at", "updated_at"}
    assert all(not c["nullable"] for c in cols.values())
    assert cols["created_at"]["type"].timezone is True
    assert cols["updated_at"]["type"].timezone is True
    assert inspect(engine).get_pk_constraint("notes")["constrained_columns"] == ["id"]


def test_alembic_without_database_url_names_the_variable():
    env = {k: v for k, v in os.environ.items() if k != "DATABASE_URL"}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "current"],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode != 0
    assert "DATABASE_URL" in result.stderr + result.stdout
