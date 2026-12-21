from __future__ import annotations

import json

import pytest

from conftest import (
    LocalServer,
    assert_next_step,
    fixture_json,
    make_home,
    parse_single_json,
    run_cli,
    run_cli_tty,
    strip_ansi,
)


def routes(equity, etp, quote=None):
    def respond(rec):
        path = rec["path"]
        if path == "/v1/search/equity_search":
            return 200, "application/json", equity
        if path == "/v1/search/etp_search":
            return 200, "application/json", etp
        if path == "/v1/data/quote_box/single":
            return 200, "application/json", quote if quote is not None else {}
        if path == "/v1/data/performance":
            return 200, "application/json", fixture_json("ux/performance_sap.json")
        return None

    return LocalServer(respond)


def test_aktien_echte_leere_treffer_seite():
    with routes(
        fixture_json("acceptance/equity_empty.json"),
        fixture_json("acceptance/etp_empty.json"),
    ) as server:
        result = run_cli(
            ["aktien", "--index", "dax", "--limit", "5", "--json"], server.base_url
        )
    assert result.returncode == 0, result.output
    obj = parse_single_json(result)
    assert obj["anzahl"] == 0, obj
    assert obj["treffer"] == [], obj


def test_etf_echte_leere_treffer_seite():
    with routes(
        fixture_json("acceptance/equity_empty.json"),
        fixture_json("acceptance/etp_empty.json"),
    ) as server:
        result = run_cli(
            ["etf", "MSCI World", "--max-ter", "0.25", "--limit", "5", "--json"],
            server.base_url,
        )
    assert result.returncode == 0, result.output
    obj = parse_single_json(result)
    assert obj["anzahl"] == 0, obj
    assert obj["treffer"] == [], obj


def test_watch_leere_liste():
    with routes(
        fixture_json("acceptance/equity_empty.json"),
        fixture_json("acceptance/etp_empty.json"),
    ) as server:
        result = run_cli(["watch", "list", "--json"], server.base_url)
    assert result.returncode == 0, result.output
    obj = parse_single_json(result)
    assert obj["anzahl"] == 0, obj


def assert_hint_is_error(result, command: str) -> None:
    assert result.returncode != 0, f"{command}: Quellhinweis wurde als Erfolg gemeldet\n{result.output}"
    text = strip_ansi(result.output)
    assert "Traceback (most recent call last)" not in text
    assert_next_step(text)
    obj = parse_single_json(result)
    assert obj.get("anzahl") != 0, f"{command}: Quellhinweis als anzahl 0 gemeldet: {obj}"
    assert obj.get("fehler"), obj
    assert obj.get("naechster_schritt"), obj


def test_aktien_quellhinweis_im_200_body_ist_fehler():
    hint = fixture_json("acceptance/source_hint.json")
    with routes(hint, fixture_json("acceptance/etp_empty.json")) as server:
        result = run_cli(
            ["aktien", "--index", "dax", "--limit", "5", "--json"], server.base_url
        )
    assert_hint_is_error(result, "aktien")
    obj = parse_single_json(result)
    assert "anzahl" not in obj or obj["anzahl"] != 0


def test_etf_quellhinweis_im_200_body_ist_fehler():
    hint = fixture_json("acceptance/source_hint.json")
    with routes(fixture_json("acceptance/equity_empty.json"), hint) as server:
        result = run_cli(
            ["etf", "MSCI World", "--max-ter", "0.25", "--limit", "5", "--json"],
            server.base_url,
        )
    assert_hint_is_error(result, "etf")
    obj = parse_single_json(result)
    assert "anzahl" not in obj or obj["anzahl"] != 0


def test_watch_check_quellhinweis_meldet_nicht_keine_neuen():
    hint = fixture_json("acceptance/source_hint.json")
    home = make_home()
    with routes(fixture_json("acceptance/equity_empty.json"), fixture_json("acceptance/etp_empty.json"), quote=hint) as server:
        added = run_cli(["watch", "add", "DE0007164600"], server.base_url, home=home)
        assert added.returncode == 0, added.output
        result = run_cli(["watch", "check", "--json"], server.base_url, home=home)
    assert_hint_is_error(result, "watch check")
    lowered = result.output.lower()
    assert "keine neuen" not in lowered, result.output
    assert "keine änderungen" not in lowered, result.output


INVALID_FILTER_CASES = [
    (
        ["aktien", "--index", "nasdaq", "--limit", "5", "--json"],
        ["dax", "mdax", "sdax", "tecdax", "eurostoxx50"],
    ),
    (["aktien", "--limit", "0", "--json"], ["limit"]),
    (["etf", "--max-ter", "-0.1", "--json"], ["max-ter"]),
    (
        ["etf", "--ausschuettung", "quartalsweise", "--json"],
        ["ausschuettend", "thesaurierend"],
    ),
    (["kurs", "SAP", "--boerse", "NYSE", "--json"], ["xetr", "xfra"]),
]


@pytest.mark.parametrize("args,expected_tokens", INVALID_FILTER_CASES)
def test_ungueltiger_filterwert_ist_usage_fehler(args, expected_tokens):
    with routes(
        fixture_json("acceptance/equity_empty.json"),
        fixture_json("acceptance/etp_empty.json"),
    ) as server:
        result = run_cli_tty(args, server.base_url)
    assert result.returncode == 2, f"{' '.join(args)}: Exit {result.returncode}\n{result.output}"
    text = strip_ansi(result.output)
    assert "Traceback (most recent call last)" not in text
    obj = parse_single_json(result)
    assert obj.get("anzahl") != 0, obj
    assert obj.get("fehler"), obj
    assert obj.get("naechster_schritt"), obj
    lowered = text.lower()
    for token in expected_tokens:
        assert token in lowered, f"Erlaubter Wert {token!r} fehlt in Ausgabe:\n{text}"
