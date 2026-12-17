"""Liveness and readiness probes."""

from collections.abc import Callable

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from notes_service.db import check_database

router = APIRouter(tags=["health"])


def get_db_check() -> Callable[[], bool]:
    """Dependency returning the readiness check; overridable in tests."""
    return check_database


@router.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz")
def readyz(db_check: Callable[[], bool] = Depends(get_db_check)) -> JSONResponse:
    if db_check():
        return JSONResponse(status_code=200, content={"status": "ok"})
    return JSONResponse(status_code=503, content={"status": "unavailable"})
