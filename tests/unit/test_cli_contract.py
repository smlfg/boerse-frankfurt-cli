from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / "src"
TMP = REPO / "scratch" / "tmp"


def run(args, extra_env=None, input_text=None, timeout=20, home=None):
    TMP.mkdir(parents=True, exist_ok=True)
    if home is None:
        home = TMP / f"unit-{uuid.uuid4().hex[:12]}"
        home.mkdir()
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SRC)
    env["HOME"] = str(home)
    env["XDG_CONFIG_HOME"] = str(home / "xdg")
    env["TMPDIR"] = str(TMP)
    env.pop("BOERSE_FRANKFURT_BASE_URL", None)
    if extra_env:
        env.update(extra_env)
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
    return proc.returncode, proc.stdout, proc.stderr


def parse_stdout_json(stdout: str) -> dict:
    payload = json.loads(stdout.strip())
    assert isinstance(payload, dict)
    return payload


@pytest.mark.parametrize("args", [["--version"], ["--help"], ["aktien", "--help"], ["etf", "--help"], ["kurs", "--help"], ["kennzahlen", "--help"], ["watch", "--help"], ["config", "--help"]])
def test_hilfe_und_version_exit0(args):
    code, out, err = run(args)
    assert code == 0, (args, out, err)
    assert "Traceback (most recent call last)" not in out + err


def test_version_enthaelt_version():
    code, out, _ = run(["--version"])
    assert code == 0
    assert "boerse-frankfurt 0.1.0" in out


def test_usage_fehler_mit_json_genau_ein_objekt():
    for args in (
        ["--json", "aktien", "--index", "nasdaq"],
        ["aktien", "--limit", "0", "--json"],
        ["etf", "--max-ter", "-1", "--json"],
        ["etf", "--ausschuettung", "quartalsweise", "--json"],
        ["kurs", "SAP", "--boerse", "NYSE", "--json"],
        ["watch", "add", "keine-isin", "--json"],
        ["config", "set", "--json"],
        ["unbekannt", "--json"],
    ):
        code, out, err = run(args)
        assert code == 2, (args, code, out, err)
        obj = parse_stdout_json(out)
        assert obj["fehler"]
        assert obj["naechster_schritt"]
        assert "Traceback (most recent call last)" not in out + err


def test_fehlende_pflichtposition_mit_json_ist_usage():
    code, out, err = run(["kurs", "--json"])
    assert code == 2
    obj = parse_stdout_json(out)
    assert obj["fehler"]
    assert "Traceback (most recent call last)" not in out + err


def test_ungueltige_base_url_ist_fehler_ohne_traceback():
    code, out, err = run(
        ["aktien", "--limit", "1", "--json"],
        {"BOERSE_FRANKFURT_BASE_URL": "keine-url"},
    )
    assert code in (2, 3)
    obj = parse_stdout_json(out)
    assert obj["fehler"]
    assert obj["naechster_schritt"]
    assert "Traceback (most recent call last)" not in out + err


def test_netzfehler_exit3_ohne_traceback():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    code, out, err = run(
        ["aktien", "--limit", "1", "--json"],
        {"BOERSE_FRANKFURT_BASE_URL": f"http://127.0.0.1:{port}"},
        timeout=15,
    )
    assert code == 3, (code, out, err)
    obj = parse_stdout_json(out)
    assert obj["fehler"]
    assert obj["naechster_schritt"]
    assert "Traceback (most recent call last)" not in out + err


def test_config_und_watch_lokal_ohne_netz():
    TMP.mkdir(parents=True, exist_ok=True)
    home = TMP / f"unit-{uuid.uuid4().hex[:12]}"
    home.mkdir()
    code, out, _ = run(["config", "set", "--boerse", "XFRA", "--limit", "7", "--json"], home=home)
    assert code == 0
    code, out, _ = run(["config", "show", "--json"], home=home)
    assert code == 0
    obj = parse_stdout_json(out)
    assert obj["boerse"] == "XFRA"
    assert obj["limit"] == 7
    code, out, _ = run(["watch", "add", "DE0007164600", "--schwelle-prozent", "2", "--json"], home=home)
    assert code == 0
    obj = parse_stdout_json(out)
    assert obj["aktion"] == "add"
    assert obj["anzahl"] == 1
    code, out, _ = run(["watch", "list", "--json"], home=home)
    assert code == 0
    assert parse_stdout_json(out)["anzahl"] == 1
    code, out, _ = run(["watch", "remove", "DE0007164600", "--json"], home=home)
    assert code == 0
    assert parse_stdout_json(out)["entfernt"] is True
    code, out, _ = run(["watch", "remove", "DE0007164600", "--json"], home=home)
    assert code == 0
    obj = parse_stdout_json(out)
    assert obj["entfernt"] is False
    assert obj["anzahl"] == 0
