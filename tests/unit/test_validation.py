import pytest
from pydantic import ValidationError

from notes_service.schemas import NoteCreate, NoteUpdate


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 201},
        {"title": None},
        {"title": "ok", "body": "x" * 10_001},
        {"title": "ok", "body": None},
        {"title": "ok", "extra": 1},
    ],
)
def test_note_create_rejects(payload):
    with pytest.raises(ValidationError):
        NoteCreate.model_validate(payload)


def test_note_create_accepts_boundaries():
    note = NoteCreate.model_validate({"title": "x" * 200, "body": "y" * 10_000})
    assert len(note.title) == 200
    assert len(note.body) == 10_000


def test_note_create_accepts_one_char_title_and_defaults_body():
    note = NoteCreate.model_validate({"title": "a"})
    assert note.title == "a"
    assert note.body == ""


def test_note_create_strips_title():
    assert NoteCreate.model_validate({"title": "  hello  "}).title == "hello"


def test_title_length_counts_characters_not_bytes():
    assert len(NoteCreate.model_validate({"title": "é" * 200}).title) == 200


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": None},
        {"body": None},
        {"title": ""},
        {"title": "x" * 201},
        {"body": "x" * 10_001},
        {"other": "x"},
    ],
)
def test_note_update_rejects(payload):
    with pytest.raises(ValidationError):
        NoteUpdate.model_validate(payload)


def test_note_update_accepts_empty_body():
    update = NoteUpdate.model_validate({"body": ""})
    assert update.model_dump(exclude_unset=True) == {"body": ""}


def test_note_update_partial_title():
    update = NoteUpdate.model_validate({"title": "  new "})
    assert update.model_dump(exclude_unset=True) == {"title": "new"}
