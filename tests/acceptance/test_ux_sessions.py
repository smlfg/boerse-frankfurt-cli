from __future__ import annotations

from conftest import load_ux_spec, run_cli_tty, strip_ansi, ux_fake_server


def test_session_installation_und_dax_aktien():
    spec = load_ux_spec()
    assert spec.meta["install"] == "pipx install git+https://github.com/smlfg/boerse-frankfurt-cli"
    with ux_fake_server() as server:
        result = run_cli_tty(
            ["aktien", "--index", "dax", "--limit", "5"], server.base_url
        )
    assert result.returncode == 0, result.output
    text = strip_ansi(result.output)
    expected = [
        "1) Siemens Energy AG (DE000ENER6Y0, WKN ENER6Y) | 132,64 EUR (+1,22 %)",
        "2) MTU Aero Engines AG (DE000A0D9PT0, WKN A0D9PT) | 319,60 EUR (+5,79 %)",
        "3) SAP SE (DE0007164600, WKN 716460) | 189,24 EUR (+1,09 %)",
        "4) Rheinmetall AG (DE0007030009, WKN 703000) | 791,80 EUR (+1,98 %)",
        "5) Infineon Technologies AG (DE0006231004, WKN 623100) | 51,10 EUR (+2,20 %)",
    ]
    for line in expected:
        assert line in text, f"Fehlt: {line}\nAusgabe:\n{text}"
    assert "Traceback (most recent call last)" not in text
    assert any(req["path"] == "/v1/search/equity_search" for req in server.requests)


def test_session_etf_msci_world_mit_max_ter():
    with ux_fake_server() as server:
        result = run_cli_tty(
            ["etf", "MSCI World", "--max-ter", "0.25", "--limit", "5"],
            server.base_url,
        )
    assert result.returncode == 0, result.output
    text = strip_ansi(result.output)
    expected = [
        "1) iShares Core MSCI World UCITS ETF (IE00B4L5Y983, WKN A0RPWH) | TER 0,20 % | thesaurierend | iShares",
        "2) Xtrackers MSCI World UCITS ETF 1C (IE00BJ0KDQ92, WKN A1XB5U) | TER 0,19 % | thesaurierend | Xtrackers",
        "3) Xtrackers MSCI World UCITS ETF 1D (IE00BK1PV551, WKN A1XEY2) | TER 0,12 % | ausschüttend | Xtrackers",
        "4) Xtrackers MSCI World ESG UCITS ETF 1C (IE00BZ02LR44, WKN A2AQST) | TER 0,20 % | thesaurierend | Xtrackers",
        "5) Xtrackers MSCI World Information Technology UCITS ETF 1C (IE00BM67HT60, WKN A113FM) | TER 0,25 % | thesaurierend | Xtrackers",
    ]
    for line in expected:
        assert line in text, f"Fehlt: {line}\nAusgabe:\n{text}"
    assert "Traceback (most recent call last)" not in text
    assert any(req["path"] == "/v1/search/etp_search" for req in server.requests)


def test_session_live_kurs_sap():
    with ux_fake_server() as server:
        result = run_cli_tty(["kurs", "SAP"], server.base_url)
    assert result.returncode == 0, result.output
    text = strip_ansi(result.output)
    expected = [
        "SAP SE (DE0007164600) | Börse XETR | Handelsstatus: Continuous Trading",
        "Letzter Kurs: 189,26 EUR (+1,10 % / +2,06 EUR)",
        "Geld 189,20 x 98 | Brief 189,26 x 206 | Spread 0,06 EUR (0,03 %)",
        "Performance 1M: +3,17 % | 1J: -9,24 %",
    ]
    for line in expected:
        assert line in text, f"Fehlt: {line}\nAusgabe:\n{text}"
    assert "Traceback (most recent call last)" not in text
    paths = [req["path"] for req in server.requests]
    assert "/v1/search/equity_search" in paths
    assert "/v1/data/quote_box/single" in paths
    assert "/v1/data/performance" in paths


def test_session_kennzahlen_sap():
    with ux_fake_server() as server:
        result = run_cli_tty(["kennzahlen", "SAP"], server.base_url)
    assert result.returncode == 0, result.output
    text = strip_ansi(result.output)
    expected = [
        "SAP SE (DE0007164600)",
        "Dividende: 2,50 EUR (2025) | Rendite: 1,33 %",
        "KGV: 32,13 | Marktkapitalisierung: 230,10 Mrd. EUR",
        "Beta (250 Tage): 0,98 | Volatilität (250 Tage): 42,39 %",
        "Performance: 1M +3,17 % | 3M +3,63 % | 6M +41,27 % | 1J -9,24 % | 2J -19,96 % | 3J +37,74 %",
    ]
    for line in expected:
        assert line in text, f"Fehlt: {line}\nAusgabe:\n{text}"
    assert "Traceback (most recent call last)" not in text
    paths = [req["path"] for req in server.requests]
    assert "/v1/data/equity_key_data" in paths
    assert "/v1/data/performance" in paths
