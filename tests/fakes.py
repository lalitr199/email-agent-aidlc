"""In-memory test doubles."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any


@dataclass
class FakeNote:
    id: uuid.UUID
    title: str
    body: str
    created_at: datetime
    updated_at: datetime


class InMemoryNoteRepository:
    """Implements the NoteRepository protocol with a dict and a strictly increasing clock."""

    def __init__(self) -> None:
        self.notes: dict[uuid.UUID, FakeNote] = {}
        self._last = datetime(2026, 1, 1, tzinfo=UTC)

    def _now(self) -> datetime:
        now = max(datetime.now(UTC), self._last + timedelta(microseconds=1))
        self._last = now
        return now

    def create(self, title: str, body: str) -> FakeNote:
        now = self._now()
        note = FakeNote(uuid.uuid4(), title, body, now, now)
        self.notes[note.id] = note
        return note

    def list(self, limit: int, offset: int) -> list[FakeNote]:
        ordered = sorted(self.notes.values(), key=lambda n: (n.created_at, n.id), reverse=True)
        return ordered[offset : offset + limit]

    def get(self, note_id: uuid.UUID) -> FakeNote | None:
        return self.notes.get(note_id)

    def update(self, note_id: uuid.UUID, fields: dict[str, Any]) -> FakeNote | None:
        note = self.notes.get(note_id)
        if note is None:
            return None
        for name in ("title", "body"):
            if name in fields:
                setattr(note, name, fields[name])
        note.updated_at = self._now()
        return note

    def delete(self, note_id: uuid.UUID) -> bool:
        return self.notes.pop(note_id, None) is not None


class StubDbCheck:
    def __init__(self, healthy: bool = True) -> None:
        self.healthy = healthy
        self.calls = 0

    def __call__(self) -> bool:
        self.calls += 1
        return self.healthy
