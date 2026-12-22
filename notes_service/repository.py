"""Data access for notes."""

import uuid
from typing import Any

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from notes_service.db import get_session
from notes_service.models import Note

UPDATABLE_FIELDS = frozenset({"title", "body"})


class NoteRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, title: str, body: str | None) -> Note:
        note = Note(id=uuid.uuid4(), title=title, body=body)
        self.session.add(note)
        self.session.commit()
        self.session.refresh(note)
        return note

    def list(self, limit: int, offset: int) -> list[Note]:
        stmt = (
            select(Note)
            .order_by(Note.created_at.desc(), Note.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self.session.scalars(stmt))

    def get(self, note_id: uuid.UUID) -> Note | None:
        return self.session.get(Note, note_id)

    def update(self, note_id: uuid.UUID, changes: dict[str, Any]) -> Note | None:
        note = self.session.get(Note, note_id)
        if note is None:
            return None
        for field, value in changes.items():
            if field in UPDATABLE_FIELDS:
                setattr(note, field, value)
        note.updated_at = func.now()
        self.session.commit()
        self.session.refresh(note)
        return note

    def delete(self, note_id: uuid.UUID) -> bool:
        note = self.session.get(Note, note_id)
        if note is None:
            return False
        self.session.delete(note)
        self.session.commit()
        return True


def get_repository(session: Session = Depends(get_session)) -> NoteRepository:
    return NoteRepository(session)
