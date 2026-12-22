"""Static checks on the container build files. Docker is not required."""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE = ROOT / "Dockerfile"
DOCKERIGNORE = ROOT / ".dockerignore"


def _instructions(text: str) -> list[str]:
    """Return Dockerfile instructions with line continuations joined and comments removed."""
    lines: list[str] = []
    current = ""
    for raw in text.splitlines():
        stripped = raw.strip()
        if not current and (not stripped or stripped.startswith("#")):
            continue
        if stripped.endswith("\\"):
            current += stripped[:-1] + " "
            continue
        current += stripped
        lines.append(current)
        current = ""
    if current:
        lines.append(current)
    return lines


def _ignore_patterns() -> list[str]:
    return [
        line.strip()
        for line in DOCKERIGNORE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


def _normalise(pattern: str) -> str:
    pattern = pattern.lstrip("!")
    if pattern.startswith("**/"):
        pattern = pattern[3:]
    return pattern.lstrip("/").rstrip("/")


@pytest.fixture(scope="module")
def instructions() -> list[str]:
    assert DOCKERFILE.is_file(), "Dockerfile must exist at the repository root"
    return _instructions(DOCKERFILE.read_text(encoding="utf-8"))


def test_dockerfile_runs_as_numeric_non_root_user(instructions):
    users = [i for i in instructions if i.upper().startswith("USER ")]
    assert users, "Dockerfile must contain a USER instruction"
    final_user = users[-1].split(None, 1)[1].strip()
    match = re.fullmatch(r"(\d+)(?::(\d+))?", final_user)
    assert match, f"USER must be numeric, got {final_user!r}"
    assert int(match.group(1)) != 0
    if match.group(2) is not None:
        assert int(match.group(2)) != 0


def test_dockerfile_installs_only_runtime_dependencies(instructions):
    assert any("uv sync --frozen --no-dev" in i for i in instructions if i.startswith("RUN"))


def test_dockerfile_exposes_port_8000(instructions):
    assert "EXPOSE 8000" in instructions


def test_dockerfile_cmd_is_exec_form_uvicorn_without_reload(instructions):
    cmds = [i for i in instructions if i.upper().startswith("CMD ")]
    assert cmds, "Dockerfile must contain a CMD instruction"
    cmd = json.loads(cmds[-1].split(None, 1)[1])
    assert isinstance(cmd, list), "CMD must be in exec (JSON array) form"
    assert cmd[0] == "uvicorn"
    assert "notes_service.main:app" in cmd
    assert "--reload" not in cmd


def test_dockerfile_has_no_healthcheck(instructions):
    assert not any(i.upper().startswith("HEALTHCHECK") for i in instructions)


def test_dockerignore_excludes_required_entries():
    assert DOCKERIGNORE.is_file(), ".dockerignore must exist at the repository root"
    patterns = {_normalise(p) for p in _ignore_patterns() if not p.startswith("!")}
    for entry in (".git", ".venv", "tests", ".env", ".aidlc"):
        assert entry in patterns, f".dockerignore must exclude {entry}"


@pytest.mark.parametrize(
    "path", ["pyproject.toml", "uv.lock", "alembic.ini", "notes_service", "migrations"]
)
def test_dockerignore_keeps_build_inputs(path):
    excluded = False
    for pattern in _ignore_patterns():
        negated = pattern.startswith("!")
        norm = _normalise(pattern)
        if Path(path).match(norm) or norm == path or path.startswith(norm + "/"):
            excluded = not negated
    assert not excluded, f".dockerignore must not exclude {path}"
    assert (ROOT / path).exists()
