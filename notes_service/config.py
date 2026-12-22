"""Configuration read from environment variables."""

import os

DATABASE_URL_ENV = "DATABASE_URL"

_DRIVER_SCHEME = "postgresql+psycopg://"
_PLAIN_SCHEMES = ("postgresql://", "postgres://")


def normalize_database_url(url: str) -> str:
    """Rewrite a plain postgres URL so SQLAlchemy uses the psycopg 3 driver."""
    for scheme in _PLAIN_SCHEMES:
        if url.startswith(scheme):
            return _DRIVER_SCHEME + url[len(scheme) :]
    return url


def get_database_url() -> str:
    """Return the SQLAlchemy database URL from DATABASE_URL."""
    url = os.environ.get(DATABASE_URL_ENV, "").strip()
    if not url:
        raise RuntimeError(
            f"{DATABASE_URL_ENV} environment variable is not set; "
            "set it to a PostgreSQL URL such as postgresql://user:pass@host:5432/dbname"
        )
    return normalize_database_url(url)
