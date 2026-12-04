"""The documented start command works (README, TechnicalEnvironment.md; U1-SEC-4).

Runs `fastapi dev app/main.py` in a subprocess, as `uv run fastapi dev app/main.py` does, from
a temporary working directory, so a developer's own `.env` is never read.
"""

import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from app.config import SECRET_HELP
from tests.helpers import TEST_SECRET

ROOT = Path(__file__).resolve().parents[2]
ENTRY = ROOT / "app" / "main.py"
FASTAPI = shutil.which("fastapi", path=str(Path(sys.executable).parent))

pytestmark = pytest.mark.skipif(FASTAPI is None, reason="FastAPI CLI not installed")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def clean_env(tmp_path: Path, **extra: str) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items()
           if k not in {"SESSION_SECRET", "DATABASE_URL", "GEMINI_API_KEY", "BCRYPT_ROUNDS"}}
    env.update(DATABASE_URL=f"sqlite:///{tmp_path / 'start.db'}", BCRYPT_ROUNDS="4", **extra)
    return env


def stop(process: subprocess.Popen) -> str:
    """Stop the server and its reloader child; return everything it printed."""
    if process.poll() is None:
        os.killpg(process.pid, signal.SIGTERM)
    try:
        output, _ = process.communicate(timeout=10)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        output, _ = process.communicate()
    return output


def test_documented_start_command_serves_the_login_page(tmp_path):
    port = free_port()
    process = subprocess.Popen(
        [FASTAPI, "dev", str(ENTRY), "--host", "127.0.0.1", "--port", str(port)],
        cwd=tmp_path, env=clean_env(tmp_path, SESSION_SECRET=TEST_SECRET),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True,
    )
    status = None
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and process.poll() is None:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/login", timeout=2) as r:
                    status, body = r.status, r.read().decode()
                break
            except (urllib.error.URLError, ConnectionError):
                time.sleep(0.2)
    finally:
        output = stop(process)
    assert status == 200, output
    assert 'data-testid="login-form"' in body
    assert "Margins started" in output and TEST_SECRET not in output
    assert (tmp_path / "start.db").exists()


def test_start_command_without_a_session_secret_stops_with_help(tmp_path):
    process = subprocess.Popen(
        [FASTAPI, "dev", str(ENTRY), "--port", str(free_port())],
        cwd=tmp_path, env=clean_env(tmp_path),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True,
    )
    try:
        process.wait(timeout=30)
    finally:
        output = stop(process)
    assert process.returncode != 0
    assert SECRET_HELP.split(".")[0] in output
