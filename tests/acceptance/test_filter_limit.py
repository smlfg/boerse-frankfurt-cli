from __future__ import annotations

import json

import pytest

from conftest import FIXTURES, LocalServer, fixture_json, parse_single_json, run_cli


def paged_server(prefix: str) -> LocalServer:
    page1 = fixture_json(f"acceptance/{prefix}_page1.json")["data"]
    page2 = fixture_json(f"acceptance/{prefix}_page2.json")["data"]
    combined = page1 + page2
    page_size = len(page1)
    expected_path = "/v1/search/equity_search" if prefix == "equity" else "/v1/search/etp_search"

    def respond(rec):
        if rec["method"] == "POST" and rec["path"] == expected_path:
            try:
                payload = json.loads(rec["body"].decode("utf-8") or "{}")
            except (UnicodeDecodeError, json.JSONDecodeError):
                payload = {}
            offset = int(payload.get("offset") or 0)
            chunk = combined[offset : offset + page_size]
            body = {"data": chunk, "recordsTotal": len(combined)}
            if prefix == "etp":
                body["recordsFiltered"] = len(combined)
            return 200, "application/json", body
        return None

    return LocalServer(respond)


def request_offsets(server: LocalServer) -> list[int]:
    offsets = []
    for rec in server.requests:
        if rec["method"] != "POST":
            continue
        try:
            payload = json.loads(rec["body"].decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        offsets.append(int(payload.get("offset") or 0))
    return offsets


def assert_page2_loaded(server: LocalServer) -> None:
    assert any(offset > 0 for offset in request_offsets(server)), "Seite 2 wurde nicht nachgeladen"


def test_aktien_suche_filter_vor_limit_ueber_seiten():
    with paged_server("equity") as server:
        result = run_cli(
            ["aktien", "Siemens", "--index", "dax", "--limit", "2", "--json"],
            server.base_url,
        )
        assert result.returncode == 0, result.output
        obj = parse_single_json(result)
        assert obj["anzahl"] == 2, obj
        assert len(obj["treffer"]) == 2, obj
        assert all("siemens" in item["name"].lower() for item in obj["treffer"])
        isins = {item["isin"] for item in obj["treffer"]}
        assert isins == {"DE000ENER6Y0", "DE0007236101"}
        assert_page2_loaded(server)


def test_aktien_min_dividende_filter_vor_limit_ueber_seiten():
    with paged_server("equity") as server:
        result = run_cli(
            ["aktien", "--index", "dax", "--min-dividende", "2.0", "--limit", "2", "--json"],
            server.base_url,
        )
        assert result.returncode == 0, result.output
        obj = parse_single_json(result)
        assert obj["anzahl"] == 2, obj
        assert len(obj["treffer"]) == 2, obj
        for item in obj["treffer"]:
            assert item["dividendenrendite"] is not None
            assert item["dividendenrendite"] >= 2.0, item
            assert "dividende" in item
        assert_page2_loaded(server)


def test_aktien_transliteration_findet_umlaut_titel():
    with paged_server("equity") as server:
        result = run_cli(
            ["aktien", "Muenchener Rueck", "--index", "dax", "--limit", "5", "--json"],
            server.base_url,
        )
    assert result.returncode == 0, result.output
    obj = parse_single_json(result)
    assert obj["anzahl"] == 1, obj
    assert obj["treffer"][0]["isin"] == "DE0008430026"
    assert obj["treffer"][0]["name"] == "Münchener Rück AG"


def test_aktien_ohne_filter_limit_groesser_als_seite():
    with paged_server("equity") as server:
        result = run_cli(
            ["aktien", "--index", "dax", "--limit", "8", "--json"], server.base_url
        )
        assert result.returncode == 0, result.output
        obj = parse_single_json(result)
        assert obj["anzahl"] == 8, obj
        isins = [item["isin"] for item in obj["treffer"]]
        assert len(isins) == 8
        assert len(set(isins)) == 8
        assert_page2_loaded(server)


ETF_FILTER_CASES = [
    (["etf", "MSCI", "--limit", "3", "--json"], "suche", "msci"),
    (["etf", "--anbieter", "iShares", "--limit", "3", "--json"], "anbieter", "ishares"),
    (["etf", "--anbieter", "Xtrackers", "--limit", "3", "--json"], "anbieter", "xtrackers"),
    (["etf", "--anbieter", "Vanguard", "--limit", "2", "--json"], "anbieter", "vanguard"),
    (["etf", "--typ", "ETC", "--limit", "1", "--json"], "typ", "ETC"),
    (["etf", "--typ", "ETN", "--limit", "1", "--json"], "typ", "ETN"),
    (
        ["etf", "--ausschuettung", "ausschuettend", "--limit", "2", "--json"],
        "ausschuettung",
        "ausschuettend",
    ),
    (
        ["etf", "--ausschuettung", "thesaurierend", "--limit", "5", "--json"],
        "ausschuettung",
        "thesaurierend",
    ),
    (["etf", "--max-ter", "0.15", "--limit", "4", "--json"], "max-ter", "0.15"),
]


@pytest.mark.parametrize("args,filter_name,expected", ETF_FILTER_CASES)
def test_etf_filter_vor_limit_ueber_seiten(args, filter_name, expected):
    expected_count = int(args[args.index("--limit") + 1])
    with paged_server("etp") as server:
        result = run_cli(args, server.base_url)
        assert result.returncode == 0, result.output
        obj = parse_single_json(result)
        assert obj["anzahl"] == expected_count, obj
        assert len(obj["treffer"]) == expected_count, obj
        for item in obj["treffer"]:
            if filter_name == "suche":
                assert expected in item["name"].lower(), item
            elif filter_name == "anbieter":
                assert expected in item["anbieter"].lower(), item
            elif filter_name == "typ":
                assert item["typ"] == expected, item
            elif filter_name == "ausschuettung":
                assert item["ausschuettung"] == expected, item
            elif filter_name == "max-ter":
                assert item["ter_prozent"] is not None
                assert item["ter_prozent"] <= float(expected) + 1e-9, item
        assert_page2_loaded(server)


def test_etf_ohne_filter_limit_groesser_als_seite():
    with paged_server("etp") as server:
        result = run_cli(["etf", "--limit", "8", "--json"], server.base_url)
        assert result.returncode == 0, result.output
        obj = parse_single_json(result)
        assert obj["anzahl"] == 8, obj
        isins = [item["isin"] for item in obj["treffer"]]
        assert len(isins) == 8
        assert len(set(isins)) == 8
        assert_page2_loaded(server)


def test_fixtures_sind_echte_seiten():
    for name in ("equity_page1.json", "equity_page2.json", "etp_page1.json", "etp_page2.json"):
        path = FIXTURES / "acceptance" / name
        assert path.is_file(), name
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["data"], name
