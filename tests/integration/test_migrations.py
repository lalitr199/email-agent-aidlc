from alembic import command
from sqlalchemy import inspect


def test_migration_round_trip(migrated, engine):
    try:
        command.downgrade(migrated, "base")
        assert not inspect(engine).has_table("notes")
    finally:
        command.upgrade(migrated, "head")

    inspector = inspect(engine)
    assert inspector.has_table("notes")
    assert "ix_notes_created_at_id" in {ix["name"] for ix in inspector.get_indexes("notes")}
    checks = {c["name"] for c in inspector.get_check_constraints("notes")}
    assert {"ck_notes_title_length", "ck_notes_body_length"} <= checks
