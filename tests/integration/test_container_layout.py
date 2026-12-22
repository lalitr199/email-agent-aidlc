"""Simulate the runtime image layout without Docker.

Only the paths the Dockerfile copies (notes_service/, migrations/, alembic.ini) are placed in a
fresh directory; `alembic upgrade head` and the Dockerfile CMD (uvicorn) are then run from there
against real PostgreSQL, mirroring the acceptance criteria for the container.
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def image_dir(tmp_path: Path) -> Path:
    app = tmp_path / "app"
    app.mkdir()
    shutil.copytree(ROOT / "notes_service", app / "notes_service")
    shutil.copytree(ROOT / "migrations", app / "migrations")
    shutil.copy2(ROOT / "alembic.ini", app / "alembic.ini")
    return app


def _env(database_url: str | None) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "DATABASE_URL")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    if database_url is not None:
        env["DATABASE_URL"] = database_url
    return env


def _cmd_args(port: int) -> list[str]:
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    line = [ln for ln in text.splitlines() if ln.startswith("CMD ")][-1]
    cmd = json.loads(line[4:])
    cmd[cmd.index("--port") + 1] = str(port)
    cmd[cmd.index("--host") + 1] = "127.0.0.1"
    assert cmd[0] == "uvicorn"
    # Arguments are passed via an env var because on Windows the interpreter can glob-expand a
    # bare "*" argv entry (e.g. for --forwarded-allow-ips), which Docker's exec form never does.
    return cmd[1:]


_LAUNCHER = (
    "import json, os\n"
    "from uvicorn.main import main\n"
    "main.main(args=json.loads(os.environ['_UVICORN_ARGS']), prog_name='uvicorn',\n"
    "          windows_expand_args=False)\n"
)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _get(url: str) -> tuple[int, dict]:
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def _serve(cwd: Path, database_url: str | None):
    port = _free_port()
    env = _env(database_url)
    env["_UVICORN_ARGS"] = json.dumps(_cmd_args(port))
    # Log to a file, not a pipe: an unread pipe fills up and blocks the server.
    log_path = cwd.parent / f"uvicorn-{port}.log"
    log = open(log_path, "wb")  # noqa: SIM115
    proc = subprocess.Popen(
        [sys.executable, "-c", _LAUNCHER],
        cwd=cwd,
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    log.close()
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            output = log_path.read_text(errors="replace")
            raise AssertionError(f"uvicorn exited: {output}")
        try:
            _get(base + "/healthz")
            return proc, base
        except (urllib.error.URLError, ConnectionError, OSError):
            time.sleep(0.3)
    proc.kill()
    raise AssertionError("uvicorn did not start in time")


def _stop(proc: subprocess.Popen) -> None:
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def test_alembic_upgrade_head_from_image_layout(image_dir: Path, engine):
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=image_dir,
        env=_env(os.environ["DATABASE_URL"]),
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    current = subprocess.run(
        [sys.executable, "-m", "alembic", "current"],
        cwd=image_dir,
        env=_env(os.environ["DATABASE_URL"]),
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert current.returncode == 0, current.stderr
    assert "0001" in current.stdout + current.stderr


def test_cmd_serves_health_and_ready_with_database(image_dir: Path, engine):
    proc, base = _serve(image_dir, os.environ["DATABASE_URL"])
    try:
        assert _get(base + "/healthz") == (200, {"status": "ok"})
        assert _get(base + "/readyz") == (200, {"status": "ready"})
        # Full stack sanity: the notes API works from the image layout.
        req = urllib.request.Request(
            base + "/notes",
            data=json.dumps({"title": "from container"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            assert resp.status == 201
            assert json.loads(resp.read())["title"] == "from container"
    finally:
        _stop(proc)


def test_cmd_without_reachable_database(image_dir: Path):
    # Port 1 (tcpmux) is reserved and never served here, so the connection is refused quickly.
    unreachable = "postgresql://nobody:nothing@127.0.0.1:1/nodb"
    proc, base = _serve(image_dir, unreachable)
    try:
        assert _get(base + "/healthz") == (200, {"status": "ok"})
        assert _get(base + "/readyz") == (503, {"status": "unavailable"})
    finally:
        _stop(proc)


def test_cmd_without_database_url_still_live(image_dir: Path):
    proc, base = _serve(image_dir, None)
    try:
        assert _get(base + "/healthz") == (200, {"status": "ok"})
        status, _ = _get(base + "/readyz")
        assert status == 503
    finally:
        _stop(proc)
