"""Configuration read from environment variables."""

import os

_PSYCOPG_SCHEME = "postgresql+psycopg://"
_PLAIN_SCHEMES = ("postgresql://", "postgres://")


def normalize_database_url(url: str) -> str:
    """Rewrite plain PostgreSQL URLs so SQLAlchemy uses the psycopg 3 driver."""
    for scheme in _PLAIN_SCHEMES:
        if url.startswith(scheme):
            return _PSYCOPG_SCHEME + url[len(scheme) :]
    return url


def get_database_url() -> str | None:
    """Return the normalized DATABASE_URL, or None when it is unset or empty."""
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        return None
    return normalize_database_url(url)


DEFAULT_BASIC_AUTH_USERNAME = "admin"
DEFAULT_BASIC_AUTH_PASSWORD = "admin"


def get_basic_auth_credentials() -> tuple[str, str]:
    """Return the (username, password) pair required by the notes API.

    Read on every call so changes to the environment take effect immediately.
    Defaults to admin/admin when either variable is unset or empty.
    """
    username = os.environ.get("BASIC_AUTH_USERNAME", "")
    password = os.environ.get("BASIC_AUTH_PASSWORD", "")
    if not username or not password:
        return DEFAULT_BASIC_AUTH_USERNAME, DEFAULT_BASIC_AUTH_PASSWORD
    return username, password
