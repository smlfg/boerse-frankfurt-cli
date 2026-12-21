from __future__ import annotations

import contextlib
import json
import os
import pty
import re
import select
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import pytest

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src"
HARNESS = REPO / "tests" / "harness"
FIXTURES = REPO / "tests" / "fixtures"

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


def scratch_tmp() -> Path:
    path = REPO / "scratch" / "tmp"
    path.mkdir(parents=True, exist_ok=True)
    return path


def make_home() -> Path:
    path = scratch_tmp() / f"accept-{uuid.uuid4().hex[:12]}"
    path.mkdir(parents=True)
    return path


@dataclass
class CliResult:
    returncode: int
    stdout: str
    stderr: str

    @property
    def output(self) -> str:
        return strip_ansi(self.stdout + self.stderr)


def make_env(home: Path, base_url: str, extra: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(SRC), str(HARNESS)])
    env["ACCEPTANCE_SANDBOX"] = "1"
    env["ACCEPTANCE_NET_LOG"] = str(home / "net.log")
    env["TMPDIR"] = str(scratch_tmp())
    env["HOME"] = str(home)
    env["XDG_CONFIG_HOME"] = str(home / "xdg-config")
    env["BOERSE_FRANKFURT_BASE_URL"] = base_url
    env["NO_COLOR"] = "1"
    env["PYTHONUTF8"] = "1"
    if extra:
        env.update(extra)
    return env


def run_cli(
    args: list[str],
    base_url: str,
    home: Path | None = None,
    extra_env: dict[str, str] | None = None,
    input_text: str | None = None,
    timeout: int = 30,
) -> CliResult:
    home = home or make_home()
    env = make_env(home, base_url, extra_env)
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "boerse_frankfurt", *args],
            cwd=str(REPO),
            env=env,
            input=input_text,
            stdin=subprocess.DEVNULL if input_text is None else None,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise AssertionError(f"CLI-Timeout: {' '.join(args)}\n{exc.stdout or ''}") from exc
    return CliResult(proc.returncode, proc.stdout or "", proc.stderr or "")


def run_cli_tty(
    args: list[str],
    base_url: str,
    home: Path | None = None,
    extra_env: dict[str, str] | None = None,
    timeout: int = 30,
) -> CliResult:
    home = home or make_home()
    env = make_env(home, base_url, extra_env)
    master_fd, slave_fd = pty.openpty()
    try:
        proc = subprocess.Popen(
            [sys.executable, "-m", "boerse_frankfurt", *args],
            cwd=str(REPO),
            env=env,
            stdin=slave_fd,
            stdout=slave_fd,
            stderr=slave_fd,
            close_fds=True,
        )
    except Exception:
        os.close(master_fd)
        os.close(slave_fd)
        raise
    os.close(slave_fd)
    chunks: list[bytes] = []
    deadline = time.monotonic() + timeout
    try:
        while True:
            ready, _, _ = select.select([master_fd], [], [], 0.1)
            if ready:
                try:
                    data = os.read(master_fd, 4096)
                except OSError:
                    data = b""
                if data:
                    chunks.append(data)
            if proc.poll() is not None:
                while True:
                    ready2, _, _ = select.select([master_fd], [], [], 0.05)
                    if not ready2:
                        break
                    try:
                        data = os.read(master_fd, 4096)
                    except OSError:
                        break
                    if not data:
                        break
                    chunks.append(data)
                break
            if time.monotonic() > deadline:
                proc.kill()
                proc.wait()
                raise AssertionError(f"CLI-Timeout im TTY: {' '.join(args)}")
    finally:
        os.close(master_fd)
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    text = b"".join(chunks).decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")
    return CliResult(proc.returncode, text, "")


def parse_single_json(result: CliResult) -> dict:
    text = strip_ansi(result.stdout).strip()
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as exc:
        raise AssertionError(
            f"stdout ist kein einzelnes JSON-Objekt (rc={result.returncode}):\n{result.stdout}\nstderr:\n{result.stderr}"
        ) from exc
    assert isinstance(obj, dict), f"JSON ist kein Objekt: {type(obj).__name__}"
    return obj


def assert_next_step(text: str) -> None:
    lowered = text.lower()
    markers = (
        "nächster schritt",
        "naechster schritt",
        "nächsten schritt",
        "naechsten schritt",
        "boerse-frankfurt",
        "prüfe",
        "pruefe",
        "versuche",
    )
    assert any(marker in lowered for marker in markers), f"Kein nächster Schritt in Ausgabe:\n{text}"


class LocalServer:
    def __init__(self, respond):
        self.respond = respond
        self.requests: list[dict] = []
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.base_url = ""

    def __enter__(self) -> "LocalServer":
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def _handle(self):
                parts = urlsplit(self.path)
                try:
                    length = int(self.headers.get("Content-Length", "0") or "0")
                except ValueError:
                    length = 0
                body = self.rfile.read(length) if length > 0 else b""
                rec = {
                    "method": self.command.upper(),
                    "path": parts.path,
                    "query": parts.query,
                    "headers": {k.lower(): v for k, v in self.headers.items()},
                    "body": body,
                }
                outer.requests.append(rec)
                result = outer.respond(rec)
                if result is None:
                    status, ctype, payload, extra = 404, "application/json", {"error": "not found"}, {}
                else:
                    status, ctype, payload = result[:3]
                    extra = result[3] if len(result) > 3 else {}
                if isinstance(payload, (dict, list)):
                    payload = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                elif isinstance(payload, str):
                    payload = payload.encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(payload)))
                for key, value in extra.items():
                    self.send_header(key, value)
                self.end_headers()
                if self.command != "HEAD":
                    try:
                        self.wfile.write(payload)
                    except BrokenPipeError:
                        pass

            do_GET = _handle
            do_POST = _handle
            do_HEAD = _handle
            do_PUT = _handle
            do_DELETE = _handle

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._httpd.daemon_threads = True
        self.base_url = f"http://127.0.0.1:{self._httpd.server_address[1]}"
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5)


def load_ux_spec():
    if str(HARNESS) not in sys.path:
        sys.path.insert(0, str(HARNESS))
    from ux_spec import parse

    return parse(REPO / "docs" / "UX.md")


@contextlib.contextmanager
def ux_fake_server():
    if str(HARNESS) not in sys.path:
        sys.path.insert(0, str(HARNESS))
    from fake_server import FakeServer

    spec = load_ux_spec()
    server = FakeServer(spec, REPO)
    with server:
        yield server


def fixture_json(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def isolated_home() -> Path:
    return make_home()
