"""Detailed static checks of Dockerfile, .dockerignore and README (no Docker needed)."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.unit.test_container_files import _instructions, _normalise

ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE_TEXT = (ROOT / "Dockerfile").read_text(encoding="utf-8")
INSTRUCTIONS = _instructions(DOCKERFILE_TEXT)


def _stages() -> list[list[str]]:
    stages: list[list[str]] = []
    for instr in INSTRUCTIONS:
        if instr.upper().startswith("FROM "):
            stages.append([instr])
        elif stages:
            stages[-1].append(instr)
    return stages


def test_syntax_directive_is_first_line():
    assert DOCKERFILE_TEXT.splitlines()[0].strip() == "# syntax=docker/dockerfile:1"


def test_multi_stage_on_python_312_slim():
    stages = _stages()
    assert len(stages) >= 2
    for stage in stages:
        assert stage[0].split()[1] == "python:3.12-slim"


def test_uv_copied_from_pinned_tag_in_builder_only():
    builder, runtime = _stages()[0], _stages()[-1]
    uv_copies = [i for i in builder if "ghcr.io/astral-sh/uv" in i]
    assert uv_copies, "builder must copy uv from ghcr.io/astral-sh/uv"
    tag = re.search(r"ghcr\.io/astral-sh/uv:([^\s]+)", uv_copies[0])
    assert tag, "uv image must be pinned to a tag"
    assert tag.group(1) != "latest"
    assert re.fullmatch(r"\d+(\.\d+)*", tag.group(1)), tag.group(1)
    assert not any("uv" in i.split() or "astral-sh" in i for i in runtime if i.startswith("COPY"))


def test_builder_env_and_cached_sync():
    builder = " ".join(_stages()[0])
    for env in ("UV_COMPILE_BYTECODE=1", "UV_LINK_MODE=copy", "UV_PYTHON_DOWNLOADS=never"):
        assert env in builder
    stage = _stages()[0]
    copy_idx = next(i for i, s in enumerate(stage) if s.startswith("COPY pyproject.toml uv.lock"))
    sync_idx = next(i for i, s in enumerate(stage) if "uv sync" in s)
    assert copy_idx < sync_idx
    sync = stage[sync_idx]
    assert "--mount=type=cache,target=/root/.cache/uv" in sync
    assert "--frozen --no-dev --no-install-project" in sync


def test_runtime_copies_only_allowed_paths():
    runtime = _stages()[-1]
    copies = [i for i in runtime if i.startswith("COPY")]
    sources = set()
    for c in copies:
        parts = [p for p in c.split()[1:] if not p.startswith("--")]
        sources.update(p.rstrip("/") for p in parts[:-1])
    assert sources == {"/app/.venv", "notes_service", "migrations", "alembic.ini"}
    assert not any("--chown" in c for c in copies), "files should stay root-owned"


def test_runtime_env_workdir_user_expose():
    runtime = _stages()[-1]
    joined = " ".join(runtime)
    assert 'PATH="/app/.venv/bin:$PATH"' in joined
    assert "PYTHONDONTWRITEBYTECODE=1" in joined
    assert "PYTHONUNBUFFERED=1" in joined
    assert "WORKDIR /app" in runtime
    assert re.search(r"groupadd .*--gid 10001", joined)
    assert re.search(r"useradd .*--uid 10001", joined)
    users = [i for i in runtime if i.startswith("USER ")]
    assert users[-1] == "USER 10001:10001"
    assert "EXPOSE 8000" in runtime


def test_cmd_exact_and_no_shell_wrapper():
    cmd = json.loads([i for i in INSTRUCTIONS if i.startswith("CMD ")][-1][4:])
    assert cmd == [
        "uvicorn",
        "notes_service.main:app",
        "--host",
        "0.0.0.0",
        "--port",
        "8000",
        "--proxy-headers",
        "--forwarded-allow-ips",
        "*",
    ]
    assert not any(i.startswith("ENTRYPOINT") for i in INSTRUCTIONS)
    assert "alembic" not in " ".join(cmd)


def test_no_secrets_or_database_url_baked_in():
    for instr in INSTRUCTIONS:
        if instr.startswith(("ENV", "ARG")):
            assert "DATABASE_URL" not in instr


def test_comment_block_documents_kubernetes_usage():
    comments = "\n".join(
        line for line in DOCKERFILE_TEXT.splitlines() if line.strip().startswith("#")
    )
    for needle in (
        "/healthz",
        "/readyz",
        "DATABASE_URL",
        "Secret",
        '["alembic", "upgrade", "head"]',
    ):
        assert needle in comments, needle
    assert re.search(r"liveness", comments, re.I)
    assert re.search(r"readiness", comments, re.I)


@pytest.mark.parametrize(
    "entry",
    [
        ".git",
        ".github",
        ".aidlc",
        ".venv",
        "venv",
        "__pycache__",
        "*.pyc",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        "tests",
        ".env",
        ".env.*",
        "*.md",
        "Dockerfile",
        ".dockerignore",
        ".vscode",
        ".idea",
        "*.log",
    ],
)
def test_dockerignore_full_list(entry):
    text = (ROOT / ".dockerignore").read_text(encoding="utf-8")
    patterns = {
        _normalise(line.strip())
        for line in text.splitlines()
        if line.strip() and not line.strip().startswith(("#", "!"))
    }
    assert entry in patterns


def test_readme_container_section():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Container / Kubernetes" in readme
    assert "docker build -t notes-service ." in readme
    assert re.search(r"docker run -e DATABASE_URL=\S+ -p 8000:8000 notes-service", readme)
    assert re.search(r"docker run -e DATABASE_URL=\S+ notes-service alembic upgrade head", readme)
    for needle in ("/healthz", "/readyz", "10001"):
        assert needle in readme


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv binary not available")
def test_locked_runtime_dependencies_exclude_dev_tools():
    """What `uv sync --frozen --no-dev` installs must not include pytest, ruff or httpx."""
    out = subprocess.run(
        ["uv", "export", "--frozen", "--no-dev", "--no-hashes", "--no-header"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    ).stdout
    names = {
        re.split(r"[=<>\[; ]", line.strip(), maxsplit=1)[0].lower()
        for line in out.splitlines()
        if line.strip() and not line.startswith(("#", " ", "-"))
    }
    for pkg in ("fastapi", "uvicorn", "sqlalchemy", "psycopg", "alembic", "pydantic"):
        assert pkg in names, pkg
    for dev in ("pytest", "ruff", "httpx"):
        assert dev not in names, dev
