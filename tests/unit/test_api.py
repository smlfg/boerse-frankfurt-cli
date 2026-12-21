from __future__ import annotations

import json
from pathlib import Path

import pytest

from boerse_frankfurt.api import (
    BASE_URL_ENV,
    DEFAULT_BASE_URL,
    ApiClient,
    _is_number,
    equity_record,
    etp_record,
    fold_search,
    normalize_base_url,
    normalize_use_of_profits,
    performance_values,
)

REPO = Path(__file__).resolve().parents[2]
UX = REPO / "tests" / "fixtures" / "ux"


def fixture(name: str):
    return json.loads((UX / name).read_text(encoding="utf-8"))


def test_normalize_base_url_default_and_override(monkeypatch):
    monkeypatch.delenv(BASE_URL_ENV, raising=False)
    assert normalize_base_url(None) == DEFAULT_BASE_URL
    assert normalize_base_url("https://example.invalid/api/") == "https://example.invalid/api"


def test_normalize_base_url_rejects_invalid(monkeypatch):
    from boerse_frankfurt.api import UsageError

    monkeypatch.delenv(BASE_URL_ENV, raising=False)
    for bad in ("", "ftp://example.invalid", "example.invalid", "http://"):
        with pytest.raises(UsageError):
            normalize_base_url(bad)


def test_equity_record_from_fixture():
    item = fixture("equity_search_dax.json")["data"][2]
    record = equity_record(item)
    assert record == {
        "isin": "DE0007164600",
        "wkn": "716460",
        "name": "SAP SE",
        "kurs": 189.24,
        "waehrung": "EUR",
        "aenderung_prozent": 1.09,
        "dividende": 2.5,
        "dividendenrendite": 1.33,
        "kgv": 32.13,
        "marktkapitalisierung": 230098050000.0,
    }


def test_etp_record_from_fixture():
    item = fixture("etp_search_msci_world.json")["data"][0]
    record = etp_record(item)
    assert record["isin"] == "IE00B4L5Y983"
    assert record["wkn"] == "A0RPWH"
    assert record["typ"] == "ETF"
    assert record["anbieter"] == "iShares"
    assert record["ausschuettung"] == "thesaurierend"
    assert record["ter_prozent"] == pytest.approx(0.2)
    assert record["benchmark"] == "MSCI World Index"
    assert record["waehrung"] == "EUR"


def test_normalize_use_of_profits_variants():
    assert normalize_use_of_profits(
        {"keyData": {"useOfProfits": {"originalValue": "Accumulating", "translations": {}}}}
    ) == "thesaurierend"
    assert normalize_use_of_profits(
        {"keyData": {"useOfProfits": {"originalValue": "Distributing", "translations": {"de": "Ausschüttend"}}}}
    ) == "ausschuettend"
    assert normalize_use_of_profits(
        {"keyData": {"useOfProfits": {"originalValue": "Unbekannt", "translations": {"de": "Thesaurierend"}}}}
    ) == "thesaurierend"
    assert normalize_use_of_profits({"keyData": {"useOfProfits": None}}) is None
    assert normalize_use_of_profits({"keyData": {}}) is None


def test_performance_values_rounding():
    payload = fixture("performance_sap.json")
    values = performance_values(
        payload,
        [
            ("1M", "months1"),
            ("3M", "months3"),
            ("6M", "months6"),
            ("1J", "years1"),
            ("2J", "years2"),
            ("3J", "years3"),
        ],
    )
    assert values == {
        "1M": 3.17,
        "3M": 3.63,
        "6M": 41.27,
        "1J": -9.24,
        "2J": -19.96,
        "3J": 37.74,
    }


def test_performance_values_missing_entries():
    assert performance_values({}, [("1M", "months1")]) == {"1M": None}
    assert performance_values({"months1": {}}, [("1M", "months1")]) == {"1M": None}


def test_is_number_rejects_bool_nan_inf():
    assert _is_number(1)
    assert _is_number(1.5)
    assert not _is_number(True)
    assert not _is_number(float("nan"))
    assert not _is_number(float("inf"))
    assert not _is_number("1")
    assert not _is_number(None)


def test_client_uses_env_base_url(monkeypatch):
    monkeypatch.setenv(BASE_URL_ENV, "http://127.0.0.1:9/base/")
    client = ApiClient()
    assert client.base_url == "http://127.0.0.1:9/base"


def test_fold_search_transliterates_german_umlauts():
    assert fold_search("Münchener Rück") == "muenchener rueck"
    assert fold_search("Muenchener Rueck") == "muenchener rueck"
    assert fold_search("Deutsche Börse") == "deutsche boerse"
    assert fold_search("Deutsche Boerse") == "deutsche boerse"
    assert fold_search("Straße") == "strasse"
