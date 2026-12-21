from __future__ import annotations

import pytest

from conftest import (
    LocalServer,
    assert_next_step,
    make_home,
    parse_single_json,
    run_cli,
    run_cli_tty,
    strip_ansi,
)

ERROR_FORMS = ["404", "410", "302", "text/html"]


def make_responder(form: str):
    def respond(rec):
        path = rec["path"]
        if path == "/suche":
            return 200, "text/html; charset=utf-8", "<html><body><h1>Suche</h1></body></html>"
        if form == "404":
            return 404, "application/json", {"status": 404, "error": "Not Found", "path": path}
        if form == "410":
            return 410, "application/json", {"status": 410, "error": "Gone", "path": path}
        if form == "302":
            return 302, "text/html; charset=utf-8", "", {"Location": "/suche"}
        if form == "text/html":
            return (
                200,
                "text/html; charset=utf-8",
                "<html><body><h1>Startseite</h1><p>kein JSON</p></body></html>",
            )
        raise AssertionError(f"unbekannte Fehlerform: {form}")

    return respond


def build_command(name: str, home) -> list[str]:
    if name == "kurs":
        return ["kurs", "DE0000000000"]
    if name == "kennzahlen":
        return ["kennzahlen", "DE0000000000"]
    if name == "watch":
        return ["watch", "check"]
    raise AssertionError(name)


@pytest.mark.parametrize("form", ERROR_FORMS)
@pytest.mark.parametrize("command", ["kurs", "kennzahlen", "watch"])
def test_nicht_gefunden_viele_gesichter(command, form):
    home = make_home()
    with LocalServer(make_responder(form)) as server:
        if command == "watch":
            added = run_cli(["watch", "add", "DE0000000000"], server.base_url, home=home)
            assert added.returncode == 0, added.output
        result = run_cli_tty(build_command(command, home), server.base_url, home=home)
    text = strip_ansi(result.output)
    assert result.returncode == 1, f"{command}/{form}: Exit {result.returncode}\n{text}"
    assert "nicht gefunden" in text.lower(), f"{command}/{form}: Meldung ohne 'nicht gefunden'\n{text}"
    assert_next_step(text)
    assert "Traceback (most recent call last)" not in text
    assert server.requests, f"{command}/{form}: kein Request am Fake-Server"


@pytest.mark.parametrize("form", ERROR_FORMS)
def test_fehler_mit_json_auf_stdout(form):
    with LocalServer(make_responder(form)) as server:
        result = run_cli_tty(["--json", "kurs", "DE0000000000"], server.base_url)
    assert result.returncode == 1, result.output
    obj = parse_single_json(result)
    assert "nicht gefunden" in str(obj.get("fehler", "")).lower(), obj
    assert obj.get("naechster_schritt"), obj
    assert obj.get("anzahl") != 0, obj
