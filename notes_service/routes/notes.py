"""Notes CRUD endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from notes_service.auth import require_basic_auth
from notes_service.models import Note
from notes_service.repository import NoteRepository, get_repository
from notes_service.schemas import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    NoteCreate,
    NoteOut,
    NoteUpdate,
)

router = APIRouter(prefix="/notes", tags=["notes"], dependencies=[Depends(require_basic_auth)])

NOT_FOUND_DETAIL = "Note not found"


def _parse_id(note_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(note_id)
    except ValueError:
        raise HTTPException(status_code=404, detail=NOT_FOUND_DETAIL) from None


def _found(note: Note | None) -> Note:
    if note is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND_DETAIL)
    return note


@router.post("", status_code=status.HTTP_201_CREATED, response_model=NoteOut)
def create_note(payload: NoteCreate, repo: NoteRepository = Depends(get_repository)) -> Note:
    return repo.create(title=payload.title, body=payload.body)


@router.get("", response_model=list[NoteOut])
def list_notes(
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    offset: int = Query(0, ge=0),
    repo: NoteRepository = Depends(get_repository),
) -> list[Note]:
    return repo.list(limit=limit, offset=offset)


@router.get("/{note_id}", response_model=NoteOut)
def get_note(note_id: str, repo: NoteRepository = Depends(get_repository)) -> Note:
    return _found(repo.get(_parse_id(note_id)))


@router.patch("/{note_id}", response_model=NoteOut)
def update_note(
    note_id: str, payload: NoteUpdate, repo: NoteRepository = Depends(get_repository)
) -> Note:
    fields = payload.model_dump(exclude_unset=True)
    return _found(repo.update(_parse_id(note_id), fields))


@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(note_id: str, repo: NoteRepository = Depends(get_repository)) -> Response:
    if not repo.delete(_parse_id(note_id)):
        raise HTTPException(status_code=404, detail=NOT_FOUND_DETAIL)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
