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


def test_kennzahlen_nicht_aktie_ist_fehler():
    etf_key_data = {
        "isin": "IE00B4L5Y983",
        "dividendPerShare": None,
        "dividendYield": None,
        "priceEarningsRatio": None,
        "marketCapitalization": None,
        "beta250": 0.57,
        "volatility250": 0.1311,
    }
    perf = {
        "months1": {"changeInPercent": 6.43},
        "months3": {"changeInPercent": 1.58},
        "months6": {"changeInPercent": 4.65},
        "years1": {"changeInPercent": 17.71},
        "years2": {"changeInPercent": 25.29},
        "years3": {"changeInPercent": 59.77},
    }

    def respond(rec):
        if rec["path"] == "/v1/data/equity_key_data":
            return 200, "application/json", etf_key_data
        if rec["path"] == "/v1/data/performance":
            return 200, "application/json", perf
        return None

    with LocalServer(respond) as server:
        result = run_cli_tty(
            ["kennzahlen", "IE00B4L5Y983", "--json"], server.base_url
        )
    assert result.returncode == 1, result.output
    obj = parse_single_json(result)
    assert "nicht gefunden" in str(obj.get("fehler", "")).lower(), obj
    assert "aktien" in str(obj.get("naechster_schritt", "")).lower(), obj
    assert obj.get("naechster_schritt"), obj


def test_kurs_einseitige_quote_ohne_negativen_spread():
    quote = {
        "isin": "DE0008430026",
        "lastPrice": 581.0,
        "bidLimit": 581.0,
        "bidSize": 591,
        "askLimit": 0.0,
        "askSize": 0,
        "spreadAbsolute": -581.0,
        "spreadRelative": 0.0,
        "changeToPrevDayAbsolute": 0.0,
        "changeToPrevDayInPercent": 0.0,
        "instrumentStatus": "Active",
        "tradingStatus": "Continuous Trading",
    }
    perf = {
        "months1": {"changeInPercent": 1.0},
        "years1": {"changeInPercent": 2.0},
    }

    def respond(rec):
        if rec["path"] == "/v1/data/quote_box/single":
            return 200, "application/json", quote
        if rec["path"] == "/v1/data/performance":
            return 200, "application/json", perf
        return None

    with LocalServer(respond) as server:
        result_json = run_cli_tty(
            ["kurs", "DE0008430026", "--json"], server.base_url
        )
        result_tty = run_cli_tty(
            ["kurs", "DE0008430026"], server.base_url
        )
    assert result_json.returncode == 0, result_json.output
    obj = parse_single_json(result_json)
    assert obj["spread"] is None, obj
    assert obj["spread_prozent"] is None, obj
    assert "Traceback (most recent call last)" not in result_tty.output
    assert result_tty.returncode == 0, result_tty.output
    text = strip_ansi(result_tty.output)
    assert "Spread -" in text, text
    assert "-581" not in text, text
