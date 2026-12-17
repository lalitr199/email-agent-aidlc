# Notes service

A small HTTP service for storing short notes, built with FastAPI, SQLAlchemy 2 (psycopg 3)
and PostgreSQL. The schema is managed by Alembic migrations.

## Setup

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```sh
uv sync
```

### Configuration

| Variable              | Default | Description                                                   |
| --------------------- | ------- | ------------------------------------------------------------- |
| `DATABASE_URL`        | (none)  | PostgreSQL URL, e.g. `postgresql://notes:notes@localhost:5432/notes`. A `postgresql://` or `postgres://` scheme is rewritten to `postgresql+psycopg://` automatically. |
| `BASIC_AUTH_USERNAME` | `admin` | Username for HTTP Basic auth on the `/notes` endpoints.       |
| `BASIC_AUTH_PASSWORD` | `admin` | Password for HTTP Basic auth on the `/notes` endpoints.       |

If either `BASIC_AUTH_*` variable is unset or empty, both fall back to `admin` / `admin`.
The values are read on every request.

> **Warning:** the default `admin` / `admin` credentials are for local development only.
> Outside local use, set `BASIC_AUTH_USERNAME` and `BASIC_AUTH_PASSWORD` to strong values
> and serve the API over HTTPS. Basic auth sends the credentials with every request,
> encoded but not encrypted.

See `.env.example` for a local placeholder. Never commit real credentials.

### Start PostgreSQL locally

```sh
docker run --rm -d --name notes-db -p 5432:5432 \
  -e POSTGRES_USER=notes -e POSTGRES_PASSWORD=notes -e POSTGRES_DB=notes postgres:16
export DATABASE_URL=postgresql://notes:notes@localhost:5432/notes
```

### Run migrations

Migrations are a separate step; the app does not create tables on startup.

```sh
uv run alembic upgrade head
# roll back: uv run alembic downgrade base
```

## Run

```sh
uv run uvicorn notes_service.main:app --host 0.0.0.0 --port 8000
```

The app starts without `DATABASE_URL`; `/healthz` works, `/readyz` returns 503 and the note
endpoints fail until a database is configured.

## API

### Authentication

All `/notes` endpoints require HTTP Basic authentication with the configured username and
password. Missing or wrong credentials, or a scheme other than Basic (for example a Bearer
token), return `401 {"detail": "Not authenticated"}` with a `WWW-Authenticate: Basic` header.
Authentication is checked before input validation, so an unauthenticated request with an
invalid body gets 401, not 422. `/healthz`, `/readyz`, `/docs` and `/openapi.json` are public.

```sh
curl -u admin:admin -X POST http://localhost:8000/notes \
  -H 'Content-Type: application/json' -d '{"title": "Groceries", "body": "Milk, eggs"}'
curl -u admin:admin 'http://localhost:8000/notes?limit=10&offset=0'
curl -u admin:admin http://localhost:8000/notes/<id>
curl -u admin:admin -X PATCH http://localhost:8000/notes/<id> \
  -H 'Content-Type: application/json' -d '{"body": ""}'
curl -u admin:admin -X DELETE http://localhost:8000/notes/<id>
curl http://localhost:8000/healthz   # no credentials needed
```

### Notes

A note looks like:

```json
{
  "id": "6f1c2b9e-1d2a-4a51-9a54-8d0d3c3c9b10",
  "title": "Groceries",
  "body": "Milk, eggs",
  "created_at": "2026-12-17T10:00:00.123456Z",
  "updated_at": "2026-12-17T10:00:00.123456Z"
}
```

- `title`: required, 1–200 characters after trimming surrounding whitespace.
- `body`: optional, up to 10,000 characters, defaults to `""`. `null` is rejected; send `""` to clear it.

| Method   | Path           | Description                                                            | Success |
| -------- | -------------- | ---------------------------------------------------------------------- | ------- |
| `POST`   | `/notes`       | Create a note from `{"title", "body"?}`                                 | 201     |
| `GET`    | `/notes`       | List notes newest first. `limit` 1–100 (default 20), `offset` ≥ 0       | 200     |
| `GET`    | `/notes/{id}`  | Get one note                                                           | 200     |
| `PATCH`  | `/notes/{id}`  | Update `title` and/or `body` (at least one required)                   | 200     |
| `DELETE` | `/notes/{id}`  | Delete a note                                                          | 204     |
| `GET`    | `/healthz`     | Liveness: 200 while the process is up (no DB access)                   | 200     |
| `GET`    | `/readyz`      | Readiness: 200 if the DB answers `SELECT 1`, otherwise 503             | 200     |

Unknown ids (and ids that are not valid UUIDs) return `404 {"detail": "Note not found"}`.

### Validation errors

Invalid input (bad fields, unknown fields, malformed JSON, out-of-range `limit`/`offset`)
returns **422** with this shape:

```json
{
  "detail": "title: String should have at least 1 character",
  "errors": [{"field": "body.title", "message": "String should have at least 1 character"}]
}
```

## Tests

```sh
uv run pytest tests/unit          # no database needed
uv run pytest                     # integration tests run only when DATABASE_URL is set
```

Integration tests (`tests/integration`) apply migrations, **truncate the `notes` table** and
run a downgrade/upgrade round trip, so point `DATABASE_URL` at a disposable database. Without
`DATABASE_URL` they are skipped.

## Lint

```sh
uv run ruff check . && uv run ruff format --check .
```
