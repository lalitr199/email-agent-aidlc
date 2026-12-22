from alembic import command
from sqlalchemy import inspect

from tests.integration.conftest import alembic_config


def test_upgrade_downgrade_upgrade_round_trip(engine):
    cfg = alembic_config()

    command.downgrade(cfg, "base")
    engine.dispose()
    assert "notes" not in inspect(engine).get_table_names()

    command.upgrade(cfg, "head")
    engine.dispose()
    insp = inspect(engine)
    assert "notes" in insp.get_table_names()

    columns = {c["name"] for c in insp.get_columns("notes")}
    assert columns == {"id", "title", "body", "created_at", "updated_at"}

    checks = {c["name"] for c in insp.get_check_constraints("notes")}
    assert {"ck_notes_title_length", "ck_notes_body_length"} <= checks

    indexes = {i["name"] for i in insp.get_indexes("notes")}
    assert "ix_notes_created_at_id" in indexes
