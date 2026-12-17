"""HTTP Basic authentication for the notes API."""

import secrets

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from notes_service.config import get_basic_auth_credentials

security = HTTPBasic(auto_error=False)

NOT_AUTHENTICATED_DETAIL = "Not authenticated"
PROTECTED_PREFIX = "/notes"


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=NOT_AUTHENTICATED_DETAIL,
        headers={"WWW-Authenticate": "Basic"},
    )


def require_basic_auth(
    credentials: HTTPBasicCredentials | None = Depends(security),
) -> str:
    """Accept only the configured username/password; return the username."""
    if credentials is None:
        raise _unauthorized()
    expected_username, expected_password = get_basic_auth_credentials()
    username_ok = secrets.compare_digest(
        credentials.username.encode("utf-8"), expected_username.encode("utf-8")
    )
    password_ok = secrets.compare_digest(
        credentials.password.encode("utf-8"), expected_password.encode("utf-8")
    )
    if not (username_ok and password_ok):
        raise _unauthorized()
    return credentials.username


def is_protected_path(path: str) -> bool:
    return path == PROTECTED_PREFIX or path.startswith(PROTECTED_PREFIX + "/")


async def authenticate_request(request: Request) -> HTTPException | None:
    """Run the Basic auth check outside dependency injection.

    FastAPI parses the JSON body before it resolves dependencies, so a malformed
    body would otherwise produce 422 before authentication runs. The validation
    error handler calls this so unauthenticated requests always get 401.
    Returns the 401 exception to send, or None when the caller is authenticated.
    """
    try:
        require_basic_auth(await security(request))
    except HTTPException as exc:
        return exc
    return None
