"""Liveness and readiness probes."""

import logging
from collections.abc import Callable

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from notes_service.db import check_database

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


def get_database_checker() -> Callable[[], None]:
    """Dependency returning the readiness check; overridable in tests."""
    return check_database


@router.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz")
def readyz(checker: Callable[[], None] = Depends(get_database_checker)) -> JSONResponse:
    try:
        checker()
    except Exception:
        logger.warning("Readiness check failed", exc_info=True)
        return JSONResponse(status_code=503, content={"status": "unavailable"})
    return JSONResponse(status_code=200, content={"status": "ready"})
