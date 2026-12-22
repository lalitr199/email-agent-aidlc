# syntax=docker/dockerfile:1

# Notes service production image.
#
# Kubernetes deployment notes:
#   - Liveness probe:  HTTP GET /healthz on port 8000 (does not touch the database).
#   - Readiness probe: HTTP GET /readyz on port 8000 (503 while the database is unreachable).
#     No HEALTHCHECK instruction is defined because Kubernetes probes are used instead.
#   - DATABASE_URL is supplied at run time from a Kubernetes Secret; it is never baked in.
#   - Migrations run from this same image as a Job or init container with
#       command: ["alembic", "upgrade", "head"]
#     and NOT in the web container (the app does not migrate on startup).
#   - The container runs as the numeric non-root user 10001:10001, so
#     securityContext.runAsNonRoot can verify it. No writable paths are needed.

############################
# Builder stage
############################
FROM python:3.12-slim AS builder

# Pinned uv version (must understand the uv.lock format in this repository).
COPY --from=ghcr.io/astral-sh/uv:0.12.24 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# Install runtime dependencies only (no dev group, no project) in a cached layer.
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

############################
# Runtime stage
############################
FROM python:3.12-slim AS runtime

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin app

WORKDIR /app

# Files stay owned by root (read-only for the app user).
COPY --from=builder /app/.venv /app/.venv
COPY notes_service/ ./notes_service/
COPY migrations/ ./migrations/
COPY alembic.ini ./

USER 10001:10001

EXPOSE 8000

CMD ["uvicorn", "notes_service.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
