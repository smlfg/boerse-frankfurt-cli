from __future__ import annotations

import pytest

from conftest import LocalServer, fixture_json, parse_single_json, run_cli_tty


def all_routes_server() -> LocalServer:
    equity = fixture_json("ux/equity_search_dax.json")
    etp = fixture_json("ux/etp_search_msci_world.json")
    quote = fixture_json("ux/quote_sap.json")
    keydata = fixture_json("ux/keydata_sap.json")
    performance = fixture_json("ux/performance_sap.json")

    def respond(rec):
        path = rec["path"]
        if rec["method"] == "POST" and path == "/v1/search/equity_search":
            return 200, "application/json", equity
        if rec["method"] == "POST" and path == "/v1/search/etp_search":
            return 200, "application/json", etp
        if path == "/v1/data/quote_box/single":
            return 200, "application/json", quote
        if path == "/v1/data/equity_key_data":
            return 200, "application/json", keydata
        if path == "/v1/data/performance":
            return 200, "application/json", performance
        return None

    return LocalServer(respond)


COMMANDS = [
    ["aktien", "--index", "dax", "--limit", "2"],
    ["etf", "MSCI World", "--max-ter", "0.25", "--limit", "2"],
    ["kurs", "SAP"],
    ["kennzahlen", "SAP"],
    ["watch", "list"],
    ["config", "show"],
]


@pytest.mark.parametrize("command", COMMANDS, ids=lambda c: c[0])
@pytest.mark.parametrize("position", ["before", "after"])
def test_json_in_beiden_stellungen_im_tty(command, position):
    args = ["--json", *command] if position == "before" else [*command, "--json"]
    with all_routes_server() as server:
        result = run_cli_tty(args, server.base_url)
    assert result.returncode == 0, f"{' '.join(args)}:\n{result.output}"
    obj = parse_single_json(result)
    assert isinstance(obj, dict)
    assert "Traceback (most recent call last)" not in result.output


@pytest.mark.parametrize("position", ["before", "after"])
def test_usage_fehler_mit_json_ist_genau_ein_objekt(position):
    args = (
        ["--json", "aktien", "--limit", "0"]
        if position == "before"
        else ["aktien", "--limit", "0", "--json"]
    )
    with all_routes_server() as server:
        result = run_cli_tty(args, server.base_url)
    assert result.returncode == 2, result.output
    obj = parse_single_json(result)
    assert "fehler" in obj, obj
    assert obj.get("naechster_schritt"), obj
