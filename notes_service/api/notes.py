"""Notes CRUD endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from notes_service.repository import NoteRepository, get_repository
from notes_service.schemas import NoteCreate, NoteList, NoteOut, NoteUpdate

router = APIRouter(prefix="/notes", tags=["notes"])

NOT_FOUND = "Note not found"


def _not_found() -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND)


@router.post("", status_code=status.HTTP_201_CREATED, response_model=NoteOut)
def create_note(payload: NoteCreate, repo: NoteRepository = Depends(get_repository)) -> NoteOut:
    note = repo.create(title=payload.title, body=payload.body)
    return NoteOut.model_validate(note)


@router.get("", response_model=NoteList)
def list_notes(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    repo: NoteRepository = Depends(get_repository),
) -> NoteList:
    notes = repo.list(limit=limit, offset=offset)
    return NoteList(items=[NoteOut.model_validate(n) for n in notes], limit=limit, offset=offset)


@router.get("/{note_id}", response_model=NoteOut)
def get_note(note_id: uuid.UUID, repo: NoteRepository = Depends(get_repository)) -> NoteOut:
    note = repo.get(note_id)
    if note is None:
        raise _not_found()
    return NoteOut.model_validate(note)


@router.patch("/{note_id}", response_model=NoteOut)
def update_note(
    note_id: uuid.UUID,
    payload: NoteUpdate,
    repo: NoteRepository = Depends(get_repository),
) -> NoteOut:
    note = repo.update(note_id, payload.model_dump(exclude_unset=True))
    if note is None:
        raise _not_found()
    return NoteOut.model_validate(note)


@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(note_id: uuid.UUID, repo: NoteRepository = Depends(get_repository)) -> Response:
    if not repo.delete(note_id):
        raise _not_found()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
