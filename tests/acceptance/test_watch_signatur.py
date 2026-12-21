from __future__ import annotations

import copy

from conftest import LocalServer, fixture_json, make_home, parse_single_json, run_cli


def quote_server(state):
    def respond(rec):
        if rec["path"] == "/v1/data/quote_box/single":
            return 200, "application/json", state["quote"]
        return None

    return LocalServer(respond)


def test_watch_signatur_ignoriert_zeitstempel_aber_erkennt_kursaenderung():
    base_quote = fixture_json("ux/quote_sap.json")
    state = {"quote": copy.deepcopy(base_quote)}
    home = make_home()
    with quote_server(state) as server:
        added = run_cli(["watch", "add", "DE0007164600"], server.base_url, home=home)
        assert added.returncode == 0, added.output

        first = run_cli(["watch", "check", "--json"], server.base_url, home=home)
        assert first.returncode == 0, first.output
        obj = parse_single_json(first)
        assert obj["anzahl"] == 0, obj

        state["quote"] = copy.deepcopy(base_quote)
        state["quote"]["timestamp"] = "2026-12-21T12:00:00Z"
        state["quote"]["timestampLastPrice"] = "2026-12-21T11:59:58Z"
        state["quote"]["timestampRetailBid"] = "2026-12-21T11:59:59Z"
        state["quote"]["timestampRetailAsk"] = "2026-12-21T12:00:01Z"
        second = run_cli(["watch", "check", "--json"], server.base_url, home=home)
        assert second.returncode == 0, second.output
        obj = parse_single_json(second)
        assert obj["anzahl"] == 0, obj
        assert obj.get("treffer") == [], obj

        state["quote"] = copy.deepcopy(base_quote)
        state["quote"]["lastPrice"] = 195.0
        state["quote"]["timestamp"] = "2026-12-21T13:00:00Z"
        third = run_cli(["watch", "check", "--json"], server.base_url, home=home)
        assert third.returncode == 0, third.output
        obj = parse_single_json(third)
        assert obj["anzahl"] == 1, obj
        assert len(obj["treffer"]) == 1, obj
        assert obj["treffer"][0]["isin"] == "DE0007164600", obj
