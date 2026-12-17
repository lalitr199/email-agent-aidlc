"""Persistence layer for notes."""

import uuid
from collections.abc import Iterator
from typing import Any, Protocol

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from notes_service.db import get_session
from notes_service.models import Note


class NoteRepository(Protocol):
    def create(self, title: str, body: str) -> Note: ...

    def list(self, limit: int, offset: int) -> list[Note]: ...

    def get(self, note_id: uuid.UUID) -> Note | None: ...

    def update(self, note_id: uuid.UUID, fields: dict[str, Any]) -> Note | None: ...

    def delete(self, note_id: uuid.UUID) -> bool: ...


class SqlNoteRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(self, title: str, body: str) -> Note:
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

    def update(self, note_id: uuid.UUID, fields: dict[str, Any]) -> Note | None:
        note = self.session.get(Note, note_id)
        if note is None:
            return None
        for name in ("title", "body"):
            if name in fields:
                setattr(note, name, fields[name])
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


def get_repository(session: Session = Depends(get_session)) -> Iterator[NoteRepository]:
    yield SqlNoteRepository(session)
