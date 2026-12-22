import pytest
from pydantic import ValidationError

from notes_service.schemas import NoteCreate, NoteUpdate


@pytest.mark.parametrize("title", ["", "   ", "x" * 201])
def test_invalid_titles_rejected(title):
    with pytest.raises(ValidationError):
        NoteCreate(title=title)


@pytest.mark.parametrize("title", ["x", "x" * 200])
def test_boundary_titles_accepted(title):
    assert NoteCreate(title=title).title == title


def test_title_is_trimmed():
    assert NoteCreate(title="  hello  ").title == "hello"


def test_title_required():
    with pytest.raises(ValidationError):
        NoteCreate.model_validate({"body": "b"})


def test_body_limits():
    assert NoteCreate(title="t", body="b" * 10_000).body == "b" * 10_000
    with pytest.raises(ValidationError):
        NoteCreate(title="t", body="b" * 10_001)


def test_body_optional_and_empty_allowed():
    assert NoteCreate(title="t").body is None
    assert NoteCreate(title="t", body="").body == ""


@pytest.mark.parametrize("field", ["id", "created_at", "updated_at", "unknown"])
def test_extra_fields_rejected(field):
    with pytest.raises(ValidationError):
        NoteCreate.model_validate({"title": "t", field: "x"})
    with pytest.raises(ValidationError):
        NoteUpdate.model_validate({"title": "t", field: "x"})


def test_update_rejects_empty_payload():
    with pytest.raises(ValidationError):
        NoteUpdate.model_validate({})


def test_update_rejects_null_title():
    with pytest.raises(ValidationError):
        NoteUpdate.model_validate({"title": None})


def test_update_accepts_null_body():
    update = NoteUpdate.model_validate({"body": None})
    assert update.model_dump(exclude_unset=True) == {"body": None}


def test_update_validates_title_length():
    with pytest.raises(ValidationError):
        NoteUpdate.model_validate({"title": "  "})
    with pytest.raises(ValidationError):
        NoteUpdate.model_validate({"title": "x" * 201})
    assert NoteUpdate.model_validate({"title": " ok "}).title == "ok"
