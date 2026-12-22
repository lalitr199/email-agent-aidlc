"""FastAPI application factory."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from notes_service.api import health, notes


def _format_location(loc: tuple | list) -> str:
    return ".".join(str(part) for part in loc)


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    errors = [
        {"field": _format_location(err.get("loc", ())), "message": err.get("msg", "Invalid value")}
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={"detail": "Validation failed", "errors": errors},
    )


def create_app() -> FastAPI:
    app = FastAPI(title="Notes service", version="0.1.0")
    app.include_router(health.router)
    app.include_router(notes.router)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    return app


app = create_app()
