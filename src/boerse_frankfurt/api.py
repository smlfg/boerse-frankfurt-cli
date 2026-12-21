"""HTTP-Client und Parser fuer die Boerse-Frankfurt-API (read-only)."""

from __future__ import annotations

import json
import math
import os
import socket
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Iterable

from . import __version__

DEFAULT_BASE_URL = "https://api.boerse-frankfurt.de"
BASE_URL_ENV = "BOERSE_FRANKFURT_BASE_URL"

INDEX_ISINS = {
    "dax": "DE0008469008",
    "mdax": "DE0008467416",
    "sdax": "DE0009653386",
    "tecdax": "DE0007203275",
    "eurostoxx50": "EU0009658145",
}
INDEX_NAMES = list(INDEX_ISINS)
MARKETS = ["XETR", "XFRA"]

NEXT_HELP = "Pruefe die Eingabe mit `boerse-frankfurt --help`."
NEXT_LIST = (
    "Nutze `boerse-frankfurt aktien <Suchbegriff>` oder gib eine gueltige "
    "12-stellige ISIN an."
)
NEXT_QUOTE = (
    "Pruefe ISIN und Boerse (XETR/XFRA) oder suche mit "
    "`boerse-frankfurt aktien <Name>` / `boerse-frankfurt etf <Name>`."
)
NEXT_FUNDAMENTAL = (
    "Nutze `boerse-frankfurt aktien` fuer die Aktiensuche oder "
    "`boerse-frankfurt kurs <ISIN>` fuer den Kurs."
)
NEXT_NET = (
    "Pruefe die Verbindung und BOERSE_FRANKFURT_BASE_URL "
    "(Standard https://api.boerse-frankfurt.de)."
)


class CliError(Exception):
    def __init__(self, message: str, naechster_schritt: str, code: int = 1):
        super().__init__(message)
        self.message = message
        self.naechster_schritt = naechster_schritt
        self.code = code


class UsageError(CliError):
    def __init__(self, message: str, naechster_schritt: str = NEXT_HELP):
        super().__init__(message, naechster_schritt, code=2)


class NotFoundError(CliError):
    def __init__(self, message: str, naechster_schritt: str = NEXT_LIST):
        super().__init__(message, naechster_schritt, code=1)


class NetworkError(CliError):
    def __init__(self, message: str, naechster_schritt: str = NEXT_NET):
        super().__init__(message, naechster_schritt, code=3)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def fold_search(text: str) -> str:
    """Normalisiert Suchtext inkl. deutscher Umlaut-Tippvarianten (ae/oe/ue/ss)."""
    folded = str(text).casefold()
    for source, target in (
        ("ä", "ae"),
        ("ö", "oe"),
        ("ü", "ue"),
        ("ß", "ss"),
    ):
        folded = folded.replace(source, target)
    return folded


def normalize_base_url(raw: str | None) -> str:
    if raw is None:
        env_value = os.environ.get(BASE_URL_ENV)
        raw = DEFAULT_BASE_URL if env_value is None else env_value
    value = raw.strip()
    parsed = urllib.parse.urlsplit(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise UsageError(
            f"Ungueltige Basis-URL {value!r}. Erwartet wird http(s)://host.",
            f"Setze {BASE_URL_ENV} auf eine gueltige URL (Standard {DEFAULT_BASE_URL}).",
        )
    return value.rstrip("/")


class ApiClient:
    def __init__(self, base_url: str | None = None, timeout: float = 20.0):
        self.base_url = normalize_base_url(base_url)
        self.timeout = timeout
        self._opener = urllib.request.build_opener(_NoRedirect())

    def _request(
        self,
        method: str,
        path: str,
        params: dict[str, str] | None = None,
        body: dict[str, Any] | None = None,
        next_step: str = NEXT_LIST,
    ) -> dict[str, Any]:
        url = self.base_url + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers = {
            "User-Agent": f"boerse-frankfurt-cli/{__version__}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
        try:
            with self._opener.open(req, timeout=self.timeout) as resp:
                status = getattr(resp, "status", 200)
                ctype = resp.headers.get("Content-Type", "") or ""
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            code = int(exc.code)
            if 300 <= code < 400:
                raise NotFoundError(
                    f"nicht gefunden: Die Quelle leitet weiter (HTTP {code}).",
                    next_step,
                ) from exc
            if code in (401, 403):
                raise NotFoundError(
                    f"nicht gefunden: Zugriff von der Quelle abgelehnt (HTTP {code}).",
                    next_step,
                ) from exc
            if code == 404 or code == 410:
                raise NotFoundError(
                    f"nicht gefunden: Die Quelle antwortet mit HTTP {code}.", next_step
                ) from exc
            if 400 <= code < 500:
                raise NotFoundError(
                    f"nicht gefunden oder ungueltige Anfrage (HTTP {code}).", next_step
                ) from exc
            if 500 <= code < 600:
                raise NotFoundError(
                    f"nicht gefunden: Die Quelle meldet einen Fehler (HTTP {code}).",
                    next_step,
                ) from exc
            raise NotFoundError(
                f"nicht gefunden: unerwarteter HTTP-Status {code}.", next_step
            ) from exc
        except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            raise NetworkError(f"Netzwerk-/Verbindungsfehler: {reason}") from exc

        if status != 200:
            if 300 <= status < 400:
                raise NotFoundError(
                    f"nicht gefunden: Die Quelle leitet weiter (HTTP {status}).",
                    next_step,
                )
            raise NotFoundError(
                f"nicht gefunden: unerwarteter HTTP-Status {status}.", next_step
            )
        if "html" in ctype.lower():
            raise NotFoundError(
                "nicht gefunden: Die Quelle liefert HTML statt JSON.", next_step
            )
        if not raw or not raw.strip():
            raise NotFoundError("nicht gefunden: leere Antwort der Quelle.", next_step)
        charset = "utf-8"
        try:
            text = raw.decode(charset)
        except UnicodeDecodeError:
            text = raw.decode("utf-8", "replace")
        try:
            payload = json.loads(text)
        except (json.JSONDecodeError, ValueError) as exc:
            raise NotFoundError(
                "nicht gefunden: Die Antwort der Quelle ist kein gueltiges JSON.",
                next_step,
            ) from exc
        if not isinstance(payload, dict) or not payload:
            raise NotFoundError(
                "nicht gefunden: leere oder unbrauchbare JSON-Antwort.", next_step
            )
        messages = payload.get("messages")
        if isinstance(messages, list) and messages and not payload.get("data"):
            text_msg = "; ".join(str(part) for part in messages)
            raise NotFoundError(
                f"Quellhinweis der Boerse: {text_msg}. Die Anfrage wurde nicht als "
                "leere Trefferliste gewertet (nicht gefunden).",
                next_step,
            )
        return payload

    def search_equity(self, body: dict[str, Any]) -> dict[str, Any]:
        return self._request(
            "POST", "/v1/search/equity_search", body=body, next_step=NEXT_LIST
        )

    def search_etp(self, body: dict[str, Any]) -> dict[str, Any]:
        return self._request(
            "POST", "/v1/search/etp_search", body=body, next_step=NEXT_LIST
        )

    def quote(self, isin: str, mic: str) -> dict[str, Any]:
        payload = self._request(
            "GET",
            "/v1/data/quote_box/single",
            params={"isin": isin, "mic": mic},
            next_step=NEXT_QUOTE,
        )
        if "isin" not in payload and "lastPrice" not in payload:
            raise NotFoundError(
                "nicht gefunden: Die Quelle liefert keine Kursdaten.", NEXT_QUOTE
            )
        return payload

    def key_data(self, isin: str) -> dict[str, Any]:
        payload = self._request(
            "GET",
            "/v1/data/equity_key_data",
            params={"isin": isin},
            next_step=NEXT_FUNDAMENTAL,
        )
        fields = (
            payload.get("dividendPerShare"),
            payload.get("dividendYield"),
            payload.get("priceEarningsRatio"),
            payload.get("marketCapitalization"),
            payload.get("beta250"),
        )
        if all(value is None for value in fields):
            raise NotFoundError(
                f"nicht gefunden: Fuer {isin} liegen keine Fundamentaldaten vor "
                "(vermutlich kein Aktienwert).",
                NEXT_FUNDAMENTAL,
            )
        return payload

    def performance(self, isin: str, mic: str) -> dict[str, Any]:
        payload = self._request(
            "GET",
            "/v1/data/performance",
            params={"isin": isin, "mic": mic},
            next_step=NEXT_QUOTE,
        )
        keys = ("months1", "months3", "months6", "years1", "years2", "years3")
        if not any(isinstance(payload.get(key), dict) for key in keys):
            raise NotFoundError(
                f"nicht gefunden: Keine Performance-Daten fuer {isin}.", NEXT_QUOTE
            )
        return payload

    def _paginate(
        self,
        fetch: Callable[[dict[str, Any]], dict[str, Any]],
        base_body: dict[str, Any],
        predicate: Callable[[dict[str, Any]], bool],
        limit: int,
        page_size: int,
    ) -> list[dict[str, Any]]:
        collected: list[dict[str, Any]] = []
        seen: set[str] = set()
        offset = 0
        for _ in range(1000):
            body = dict(base_body)
            body["offset"] = offset
            body["limit"] = page_size
            payload = fetch(body)
            data = payload.get("data")
            if not isinstance(data, list):
                raise NotFoundError(
                    "nicht gefunden: Die Quelle liefert keine Trefferliste.",
                    NEXT_LIST,
                )
            if not data:
                break
            for item in data:
                if not isinstance(item, dict):
                    continue
                key = str(item.get("isin") or item.get("slug") or id(item))
                if key in seen:
                    continue
                seen.add(key)
                collected.append(item)
            matches = [item for item in collected if predicate(item)]
            if len(matches) >= limit:
                break
            offset += len(data)
            total = payload.get("recordsTotal")
            if isinstance(total, int) and total >= 0 and offset >= total:
                break
        return [item for item in collected if predicate(item)]

    def search_equity_pages(
        self,
        base_body: dict[str, Any],
        predicate: Callable[[dict[str, Any]], bool],
        limit: int,
        page_size: int = 300,
    ) -> list[dict[str, Any]]:
        return self._paginate(
            self.search_equity, base_body, predicate, limit, page_size
        )

    def search_etp_pages(
        self,
        base_body: dict[str, Any],
        predicate: Callable[[dict[str, Any]], bool],
        limit: int,
        page_size: int = 500,
    ) -> list[dict[str, Any]]:
        return self._paginate(self.search_etp, base_body, predicate, limit, page_size)

    def resolve_candidates(self, query: str) -> list[dict[str, Any]]:
        errors: list[CliError] = []
        candidates: list[dict[str, Any]] = []
        equity_body = {
            "lang": "de",
            "offset": 0,
            "limit": 300,
            "sorting": "TURNOVER",
            "sortOrder": "DESC",
        }
        try:
            payload = self.search_equity(equity_body)
            data = payload.get("data")
            if isinstance(data, list):
                for item in data:
                    if isinstance(item, dict):
                        candidates.append(_candidate(item, "aktie"))
        except CliError as exc:
            errors.append(exc)
        etp_body = {
            "lang": "de",
            "offset": 0,
            "limit": 300,
            "sorting": "TURNOVER",
            "sortOrder": "DESC",
        }
        try:
            payload = self.search_etp(etp_body)
            data = payload.get("data")
            if isinstance(data, list):
                for item in data:
                    if isinstance(item, dict):
                        candidates.append(_candidate(item, "etf"))
        except CliError as exc:
            errors.append(exc)
        if not candidates and errors:
            network_errors = [exc for exc in errors if exc.code == 3]
            raise (network_errors[0] if network_errors else errors[0])

        q = fold_search(query.strip())
        unique: dict[str, dict[str, Any]] = {}
        for cand in candidates:
            key = cand["isin"] or cand["name"]
            unique.setdefault(key, cand)
        values = list(unique.values())
        exact = [
            cand
            for cand in values
            if fold_search(cand["name"]) == q
            or cand["isin"].casefold() == q
            or cand["wkn"].casefold() == q
        ]
        if len(exact) == 1:
            return exact
        if len(exact) > 1:
            return exact
        if not q:
            return []
        matches = [
            cand
            for cand in values
            if q in fold_search(cand["name"])
            or q in cand["isin"].casefold()
            or q in cand["wkn"].casefold()
        ]

        def rank(cand: dict[str, Any]) -> tuple[int, int, str]:
            name = fold_search(cand["name"])
            if name.startswith(q):
                prio = 0
            elif any(word.startswith(q) for word in name.replace("-", " ").split()):
                prio = 1
            elif q in name:
                prio = 2
            elif q in cand["isin"].casefold() or q in cand["wkn"].casefold():
                prio = 1
            else:
                prio = 3
            return (prio, len(name), name)

        matches.sort(key=rank)
        return matches

    def lookup_isin(self, isin: str) -> dict[str, Any] | None:
        body = {
            "lang": "de",
            "offset": 0,
            "limit": 5,
            "sorting": "TURNOVER",
            "sortOrder": "DESC",
            "isins": [isin],
        }
        try:
            payload = self.search_equity(body)
        except CliError:
            return None
        data = payload.get("data")
        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict) and str(item.get("isin", "")).upper() == isin:
                    return _candidate(item, "aktie")
        return None


def _name_of(item: dict[str, Any]) -> str:
    name = item.get("name")
    if isinstance(name, dict):
        original = name.get("originalValue")
        if original:
            return str(original)
        translations = name.get("translations")
        if isinstance(translations, dict):
            for value in translations.values():
                if value:
                    return str(value)
    elif isinstance(name, str):
        return name
    return ""


def _candidate(item: dict[str, Any], typ: str) -> dict[str, Any]:
    return {
        "isin": str(item.get("isin") or ""),
        "wkn": str(item.get("wkn") or ""),
        "name": _name_of(item),
        "typ": typ,
    }


def normalize_use_of_profits(item: dict[str, Any]) -> str | None:
    key_data = item.get("keyData")
    if not isinstance(key_data, dict):
        return None
    value = key_data.get("useOfProfits")
    parts: list[str] = []
    if isinstance(value, dict):
        original = value.get("originalValue")
        if original:
            parts.append(str(original))
        translations = value.get("translations")
        if isinstance(translations, dict):
            for translated in translations.values():
                if translated:
                    parts.append(str(translated))
    elif isinstance(value, str):
        parts.append(value)
    text = " ".join(parts).casefold()
    if not text:
        return None
    if "accum" in text or "thesaur" in text:
        return "thesaurierend"
    if "distrib" in text or "aussch" in text:
        return "ausschuettend"
    return None


def equity_record(item: dict[str, Any]) -> dict[str, Any]:
    key_data = item.get("keyData") if isinstance(item.get("keyData"), dict) else {}
    overview = item.get("overview") if isinstance(item.get("overview"), dict) else {}
    return {
        "isin": item.get("isin"),
        "wkn": item.get("wkn"),
        "name": _name_of(item),
        "kurs": overview.get("lastPrice"),
        "waehrung": _equity_currency(overview),
        "aenderung_prozent": overview.get("changeToPrevDay"),
        "dividende": key_data.get("dividendPerShare"),
        "dividendenrendite": key_data.get("dividendYield"),
        "kgv": key_data.get("priceEarningsRatio"),
        "marktkapitalisierung": key_data.get("marketCapitalisation"),
    }


def _equity_currency(overview: dict[str, Any]) -> str:
    for key in ("currency", "tradingCurrency"):
        value = overview.get(key)
        if isinstance(value, dict):
            original = value.get("originalValue")
            if original:
                return str(original)
        elif isinstance(value, str) and value:
            return value
    return "EUR"


def etp_record(item: dict[str, Any]) -> dict[str, Any]:
    key_data = item.get("keyData") if isinstance(item.get("keyData"), dict) else {}
    overview = item.get("overview") if isinstance(item.get("overview"), dict) else {}
    ter = overview.get("totalExpenseRatio")
    ter_percent = ter * 100.0 if _is_number(ter) else None
    benchmark = key_data.get("benchmark")
    if isinstance(benchmark, dict):
        benchmark_name = benchmark.get("originalValue")
    else:
        benchmark_name = benchmark
    currency = overview.get("tradingCurrency")
    if not currency:
        currency = _equity_currency(overview)
    return {
        "isin": item.get("isin"),
        "wkn": item.get("wkn"),
        "name": _name_of(item),
        "typ": item.get("instrumentType"),
        "anbieter": key_data.get("issuer"),
        "ausschuettung": normalize_use_of_profits(item),
        "ter_prozent": ter_percent,
        "kurs": overview.get("lastPrice"),
        "waehrung": currency,
        "aenderung_prozent": overview.get("changeToPrevDay"),
        "benchmark": benchmark_name,
    }


def performance_values(
    payload: dict[str, Any], mapping: Iterable[tuple[str, str]]
) -> dict[str, float | None]:
    result: dict[str, float | None] = {}
    for label, key in mapping:
        entry = payload.get(key)
        value = entry.get("changeInPercent") if isinstance(entry, dict) else None
        result[label] = round(float(value), 2) if _is_number(value) else None
    return result


def nearest_number(value: Any, digits: int = 2) -> float | None:
    if not _is_number(value):
        return None
    return round(float(value), digits)
