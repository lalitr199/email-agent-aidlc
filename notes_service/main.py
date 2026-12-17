"""Application factory and ASGI entry point."""

from fastapi import FastAPI

from notes_service.errors import register_error_handlers
from notes_service.routes import health, notes


def create_app() -> FastAPI:
    app = FastAPI(title="Notes service")
    app.include_router(notes.router)
    app.include_router(health.router)
    register_error_handlers(app)
    return app


app = create_app()
