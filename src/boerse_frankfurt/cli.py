"""Kommandozeile fuer boerse-frankfurt (read-only, kein Login)."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from typing import Any

from . import __version__
from .api import (
    INDEX_ISINS,
    INDEX_NAMES,
    MARKETS,
    ApiClient,
    CliError,
    NetworkError,
    NotFoundError,
    UsageError,
    _is_number,
    _name_of,
    equity_record,
    etp_record,
    fold_search,
    normalize_use_of_profits,
    performance_values,
)
from .store import (
    DEFAULT_SETTINGS,
    delete_settings,
    load_settings,
    load_watch_entries,
    save_settings,
    save_watch_entries,
)

ISIN_RE = re.compile(r"^[A-Za-z]{2}[A-Za-z0-9]{9}[0-9]$")
BUNDESLAENDER_HINWEIS = "Nutze `--help` fuer die erlaubten Werte."


def _json_flag(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--json",
        action="store_true",
        default=argparse.SUPPRESS,
        help="Ausgabe als genau ein JSON-Objekt (auch im Terminal)",
    )


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        raise UsageError(
            f"Ungueltige Eingabe: {message}",
            "Pruefe die Optionen mit `boerse-frankfurt --help` oder "
            "`boerse-frankfurt <befehl> --help`.",
        )


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="boerse-frankfurt",
        description=(
            "Offizielle Boerse-Frankfurt-/Xetra-Daten im Terminal: Aktien, "
            "ETFs/ETPs, Live-Kurs, Fundamentaldaten, Watch. Read-only."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"boerse-frankfurt {__version__}",
    )
    _json_flag(parser)
    sub = parser.add_subparsers(dest="command", title="Befehle")
    _add_aktien(sub)
    _add_etf(sub)
    _add_kurs(sub)
    _add_kennzahlen(sub)
    _add_watch(sub)
    _add_config(sub)
    return parser


def _add_aktien(sub) -> None:
    p = sub.add_parser(
        "aktien",
        help="Aktien suchen und filtern",
        description="Aktien nach Name/ISIN/WKN suchen und nach Index, Land, "
        "Dividendenrendite oder Sortierung filtern.",
    )
    _json_flag(p)
    p.add_argument("suche", nargs="?", metavar="SUCHE", help="Name, ISIN oder WKN (optional)")
    p.add_argument(
        "--index",
        metavar="INDEX",
        help="Index: " + ", ".join(INDEX_NAMES),
    )
    p.add_argument("--land", metavar="LAND", help="Laendercode, z. B. DE")
    p.add_argument(
        "--min-dividende",
        metavar="PCT",
        type=float,
        help="Minimale Dividendenrendite in Prozent (>= 0)",
    )
    p.add_argument(
        "--sort",
        metavar="ART",
        default="umsatz",
        help="Sortierung: umsatz, kurs, aenderung, dividende, kgv",
    )
    p.add_argument("--limit", metavar="N", type=int, help="Maximale Trefferzahl (>= 1)")
    p.set_defaults(handler=cmd_aktien)


def _add_etf(sub) -> None:
    p = sub.add_parser(
        "etf",
        help="ETFs/ETPs suchen und filtern",
        description="ETFs/ETPs nach Name/ISIN/WKN, Typ, Anbieter, "
        "Ausschuettung und maximaler TER filtern.",
    )
    _json_flag(p)
    p.add_argument("suche", nargs="?", metavar="SUCHE", help="Name, ISIN oder WKN (optional)")
    p.add_argument("--typ", metavar="TYP", help="Instrumententyp: ETF, ETC, ETN")
    p.add_argument("--anbieter", metavar="NAME", help="Anbieter, z. B. iShares, Xtrackers, Vanguard")
    p.add_argument(
        "--ausschuettung",
        metavar="ART",
        help="Ausschuettung: ausschuettend, thesaurierend",
    )
    p.add_argument(
        "--max-ter",
        metavar="PCT",
        type=float,
        help="Maximale TER in Prozent (>= 0), z. B. 0.25 für 0,25 %%",
    )
    p.add_argument(
        "--sort",
        metavar="ART",
        default="umsatz",
        help="Sortierung: umsatz, volumen, ter, aenderung",
    )
    p.add_argument("--limit", metavar="N", type=int, help="Maximale Trefferzahl (>= 1)")
    p.set_defaults(handler=cmd_etf)


def _add_kurs(sub) -> None:
    p = sub.add_parser(
        "kurs",
        help="Live-Kurs und Orderbuch-Quote",
        description="Live-Kurs, Bid/Ask/Spread, Tagesaenderung, Handelsstatus "
        "und 1M/1J-Performance abrufen.",
    )
    _json_flag(p)
    p.add_argument("wertpapier", metavar="NAME_ODER_ISIN", help="Name, WKN oder ISIN")
    p.add_argument("--boerse", metavar="BOERSE", help="Boerse: XETR oder XFRA")
    p.set_defaults(handler=cmd_kurs)


def _add_kennzahlen(sub) -> None:
    p = sub.add_parser(
        "kennzahlen",
        help="Fundamentaldaten und Mehrjahres-Performance",
        description="Dividende, Rendite, KGV, Marktkapitalisierung, Beta, "
        "Volatilitaet und Mehrjahres-Performance (nur Aktien).",
    )
    _json_flag(p)
    p.add_argument("wertpapier", metavar="NAME_ODER_ISIN", help="Name, WKN oder ISIN")
    p.add_argument("--boerse", metavar="BOERSE", help="Boerse: XETR oder XFRA")
    p.set_defaults(handler=cmd_kennzahlen)


def _add_watch(sub) -> None:
    p = sub.add_parser(
        "watch",
        help="Wertpapiere beobachten",
        description="Gespeicherte Wertpapiere auf Kurs- oder Schwellenaenderungen pruefen.",
    )
    _json_flag(p)
    inner = p.add_subparsers(dest="watch_action", title="Aktionen")
    p.set_defaults(handler=cmd_watch, watch_action="list")

    p_list = inner.add_parser("list", help="Watch-Liste anzeigen")
    _json_flag(p_list)
    p_list.set_defaults(watch_handler=cmd_watch_list)

    p_add = inner.add_parser("add", help="Wertpapier hinzufuegen/aktualisieren")
    _json_flag(p_add)
    p_add.add_argument("isin", metavar="ISIN", help="12-stellige ISIN")
    p_add.add_argument(
        "--schwelle-prozent",
        metavar="PCT",
        type=float,
        help="Schwelle fuer relative Kursaenderung in Prozent",
    )
    p_add.add_argument("--boerse", metavar="BOERSE", help="Boerse: XETR oder XFRA")
    p_add.set_defaults(watch_handler=cmd_watch_add)

    p_check = inner.add_parser("check", help="Aenderungen pruefen")
    _json_flag(p_check)
    p_check.set_defaults(watch_handler=cmd_watch_check)

    p_remove = inner.add_parser("remove", help="Wertpapier entfernen")
    _json_flag(p_remove)
    p_remove.add_argument("isin", metavar="ISIN", help="12-stellige ISIN")
    p_remove.set_defaults(watch_handler=cmd_watch_remove)


def _add_config(sub) -> None:
    p = sub.add_parser(
        "config",
        help="Lokale Konfiguration",
        description="Standard-Boerse und Standard-Limit lokal speichern (0600, kein Login).",
    )
    _json_flag(p)
    inner = p.add_subparsers(dest="config_action", title="Aktionen")
    p.set_defaults(handler=cmd_config, config_action="show")

    p_show = inner.add_parser("show", help="Konfiguration anzeigen")
    _json_flag(p_show)
    p_show.set_defaults(config_handler=cmd_config_show)

    p_set = inner.add_parser("set", help="Konfiguration aendern")
    _json_flag(p_set)
    p_set.add_argument("--boerse", metavar="BOERSE", help="Standard-Boerse: XETR oder XFRA")
    p_set.add_argument("--limit", metavar="N", type=int, help="Standard-Limit (>= 1)")
    p_set.set_defaults(config_handler=cmd_config_set)

    p_reset = inner.add_parser("reset", help="Konfiguration zuruecksetzen")
    _json_flag(p_reset)
    p_reset.set_defaults(config_handler=cmd_config_reset)


def _emit_json(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")


def _comma(value: Any, digits: int = 2, sign: bool = False) -> str:
    if not _is_number(value):
        return "-"
    number = float(value)
    text = f"{number:+.{digits}f}" if sign else f"{number:.{digits}f}"
    return text.replace(".", ",")


def _fmt_percent(value: Any, sign: bool = True) -> str:
    if not _is_number(value):
        return "-"
    return f"{_comma(value, 2, sign)} %"


def _fmt_price(value: Any, currency: str = "EUR") -> str:
    if not _is_number(value):
        return "-"
    return f"{_comma(value)} {currency}"


def _fmt_int(value: Any) -> str:
    if not _is_number(value):
        return "-"
    if float(value).is_integer():
        return str(int(value))
    return _comma(value)


def _validate_choice(value: str | None, allowed: list[str], option: str) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    lowered = normalized.casefold()
    mapping = {item.casefold(): item for item in allowed}
    if lowered in mapping:
        return mapping[lowered]
    raise UsageError(
        f"Ungueltiger Wert fuer {option}: {value!r}. Erlaubt: {', '.join(allowed)}.",
        f"Verwende {option} mit einem der erlaubten Werte: {', '.join(allowed)}.",
    )


def _validate_boerse(value: str | None, settings: dict[str, Any]) -> str:
    if value is None:
        return str(settings.get("boerse") or "XETR")
    normalized = value.strip().upper()
    if normalized in MARKETS:
        return normalized
    raise UsageError(
        f"Ungueltiger Wert fuer --boerse: {value!r}. Erlaubt: {', '.join(MARKETS)}.",
        f"Verwende --boerse mit einem der erlaubten Werte: {', '.join(MARKETS)}.",
    )


def _validate_limit(value: int | None, settings: dict[str, Any]) -> int:
    if value is None:
        limit = settings.get("limit")
        if isinstance(limit, int) and not isinstance(limit, bool) and limit >= 1:
            return limit
        return int(DEFAULT_SETTINGS["limit"])
    if value < 1:
        raise UsageError(
            f"Ungueltiger Wert fuer --limit: {value}. Erlaubt: ganze Zahl >= 1.",
            "Verwende z.B. --limit 5 (erlaubt: ganze Zahl >= 1).",
        )
    return value


def _validate_nonnegative(value: float | None, option: str) -> float | None:
    if value is None:
        return None
    if not math.isfinite(value) or value < 0:
        raise UsageError(
            f"Ungueltiger Wert fuer {option}: {value}. Erlaubt: Zahl >= 0.",
            f"Verwende {option} mit einer Zahl >= 0.",
        )
    return value


def _validate_isin(value: str) -> str:
    normalized = value.strip().upper()
    if not ISIN_RE.fullmatch(normalized):
        raise UsageError(
            f"Ungueltige ISIN: {value!r}. Erwartet werden 12 Zeichen "
            "(2 Buchstaben, 9 alphanumerisch, 1 Ziffer), z. B. DE0007164600.",
            "Gib eine gueltige 12-stellige ISIN an (z.B. DE0007164600).",
        )
    return normalized


def _validate_ausschuettung(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip().casefold().replace("ü", "ue")
    if normalized in ("ausschuettend", "thesaurierend"):
        return normalized
    if normalized == "accumulating":
        return "thesaurierend"
    if normalized == "distributing":
        return "ausschuettend"
    raise UsageError(
        f"Ungueltiger Wert fuer --ausschuettung: {value!r}. "
        "Erlaubt: ausschuettend, thesaurierend.",
        "Verwende --ausschuettung ausschuettend oder --ausschuettung thesaurierend.",
    )


def cmd_aktien(args: argparse.Namespace, json_mode: bool) -> int:
    settings = load_settings()
    limit = _validate_limit(args.limit, settings)
    index = _validate_choice(args.index, INDEX_NAMES, "--index")
    index = index.casefold() if index else None
    sort = _validate_choice(
        args.sort, ["umsatz", "kurs", "aenderung", "dividende", "kgv"], "--sort"
    )
    min_div = _validate_nonnegative(args.min_dividende, "--min-dividende")
    land = args.land.strip().upper() if args.land and args.land.strip() else None
    query = (args.suche or "").strip()
    isin_query = bool(query and ISIN_RE.fullmatch(query))
    if isin_query:
        query = query.upper()

    base_body: dict[str, Any] = {
        "lang": "de",
        "sorting": "TURNOVER",
        "sortOrder": "DESC",
    }
    if isin_query:
        base_body["isins"] = [query]
    else:
        if index:
            base_body["indices"] = [INDEX_ISINS[index]]
        if land:
            base_body["countries"] = [land]
        if not index and not land:
            base_body["countries"] = ["DE"]

    q_fold = fold_search(query)

    def predicate(item: dict[str, Any]) -> bool:
        _, keydata, overview = _equity_parts(item)
        if query and not isin_query:
            name = fold_search(_name_of(item))
            isin = str(item.get("isin") or "").casefold()
            wkn = str(item.get("wkn") or "").casefold()
            if not (q_fold in name or q_fold in isin or q_fold in wkn):
                return False
        if min_div is not None:
            yield_value = keydata.get("dividendYield")
            if not _is_number(yield_value) or float(yield_value) < min_div:
                return False
        return True

    client = ApiClient()
    items = client.search_equity_pages(base_body, predicate, limit, page_size=300)
    items = _sort_equity(items, sort or "umsatz")[:limit]
    records = [equity_record(item) for item in items]
    payload = {"anzahl": len(records), "treffer": records}
    if json_mode:
        _emit_json(payload)
    else:
        _print_equity(records)
    return 0


def _equity_parts(item: dict[str, Any]):
    keydata = item.get("keyData") if isinstance(item.get("keyData"), dict) else {}
    overview = item.get("overview") if isinstance(item.get("overview"), dict) else {}
    return item, keydata, overview


def _sort_equity(items: list[dict[str, Any]], sort: str) -> list[dict[str, Any]]:
    def raw(item: dict[str, Any]) -> Any:
        _, keydata, overview = _equity_parts(item)
        if sort == "kurs":
            return overview.get("lastPrice")
        if sort == "aenderung":
            return overview.get("changeToPrevDay")
        if sort == "dividende":
            return keydata.get("dividendYield")
        if sort == "kgv":
            return keydata.get("priceEarningsRatio")
        return overview.get("turnover")

    def key(item: dict[str, Any]):
        value = raw(item)
        if not _is_number(value):
            return (1, 0.0, "")
        return (0, -float(value), str(item.get("isin") or ""))

    return sorted(items, key=key)


def _print_equity(records: list[dict[str, Any]]) -> None:
    if not records:
        print("Keine Aktien gefunden.")
        return
    for number, rec in enumerate(records, start=1):
        currency = rec.get("waehrung") or "EUR"
        price = _fmt_price(rec.get("kurs"), currency)
        change = _fmt_percent(rec.get("aenderung_prozent"), sign=True)
        print(
            f"{number}) {rec.get('name')} ({rec.get('isin')}, WKN {rec.get('wkn')}) "
            f"| {price} ({change})"
        )


def cmd_etf(args: argparse.Namespace, json_mode: bool) -> int:
    settings = load_settings()
    limit = _validate_limit(args.limit, settings)
    typ = _validate_choice(args.typ, ["ETF", "ETC", "ETN"], "--typ")
    ausschuettung = _validate_ausschuettung(args.ausschuettung)
    max_ter = _validate_nonnegative(args.max_ter, "--max-ter")
    sort = _validate_choice(
        args.sort, ["umsatz", "volumen", "ter", "aenderung"], "--sort"
    )
    anbieter = args.anbieter.strip().casefold() if args.anbieter and args.anbieter.strip() else None
    query = (args.suche or "").strip()
    q_fold = fold_search(query)

    base_body: dict[str, Any] = {
        "lang": "de",
        "sorting": "TURNOVER",
        "sortOrder": "DESC",
    }

    def predicate(item: dict[str, Any]) -> bool:
        _, keydata, overview = _etp_parts(item)
        if query:
            name = fold_search(_name_of(item))
            isin = str(item.get("isin") or "").casefold()
            wkn = str(item.get("wkn") or "").casefold()
            if not (q_fold in name or q_fold in isin or q_fold in wkn):
                return False
        if typ and str(item.get("instrumentType") or "").upper() != typ:
            return False
        if anbieter:
            issuer = str(keydata.get("issuer") or "").casefold()
            if anbieter not in issuer:
                return False
        if ausschuettung:
            if normalize_use_of_profits(item) != ausschuettung:
                return False
        if max_ter is not None:
            ter = overview.get("totalExpenseRatio")
            if not _is_number(ter) or float(ter) * 100.0 > max_ter + 1e-9:
                return False
        return True

    client = ApiClient()
    items = client.search_etp_pages(base_body, predicate, limit, page_size=500)
    items = _sort_etp(items, sort or "umsatz")[:limit]
    records = [etp_record(item) for item in items]
    payload = {"anzahl": len(records), "treffer": records}
    if json_mode:
        _emit_json(payload)
    else:
        _print_etp(records)
    return 0


def _etp_parts(item: dict[str, Any]):
    keydata = item.get("keyData") if isinstance(item.get("keyData"), dict) else {}
    overview = item.get("overview") if isinstance(item.get("overview"), dict) else {}
    return item, keydata, overview


def _sort_etp(items: list[dict[str, Any]], sort: str) -> list[dict[str, Any]]:
    def raw(item: dict[str, Any]) -> Any:
        _, _, overview = _etp_parts(item)
        if sort == "volumen":
            return overview.get("assetsUnderManagement")
        if sort == "ter":
            return overview.get("totalExpenseRatio")
        if sort == "aenderung":
            return overview.get("changeToPrevDay")
        return overview.get("turnover")

    if sort == "ter":
        def key_asc(item: dict[str, Any]):
            value = raw(item)
            if not _is_number(value):
                return (1, 0.0, str(item.get("isin") or ""))
            return (0, float(value), str(item.get("isin") or ""))
        return sorted(items, key=key_asc)

    def key_desc(item: dict[str, Any]):
        value = raw(item)
        if not _is_number(value):
            return (1, 0.0, "")
        return (0, -float(value), str(item.get("isin") or ""))

    return sorted(items, key=key_desc)


def _print_etp(records: list[dict[str, Any]]) -> None:
    if not records:
        print("Keine ETFs/ETPs gefunden.")
        return
    for number, rec in enumerate(records, start=1):
        ter = rec.get("ter_prozent")
        ter_text = f"TER {_comma(ter)} %" if _is_number(ter) else "TER -"
        raw_ausschuettung = rec.get("ausschuettung") or "-"
        ausschuettung = "aussch\u00fcttend" if raw_ausschuettung == "ausschuettend" else raw_ausschuettung
        print(
            f"{number}) {rec.get('name')} ({rec.get('isin')}, WKN {rec.get('wkn')}) "
            f"| {ter_text} | {ausschuettung} | {rec.get('anbieter') or '-'}"
        )


def _print_candidates(candidates: list[dict[str, Any]]) -> None:
    for number, cand in enumerate(candidates, start=1):
        wkn = cand.get("wkn") or "-"
        print(f"{number}) {cand.get('name')} ({cand.get('isin')}, WKN {wkn})")


def _candidate_line(cand: dict[str, Any]) -> str:
    return (
        f"{cand.get('name')} ({cand.get('isin')}, WKN {cand.get('wkn') or '-'})"
    )


def _resolve_value(
    client: ApiClient, query: str, json_mode: bool
) -> dict[str, Any]:
    raw = (query or "").strip()
    if not raw:
        raise UsageError(
            "Es wurde kein Name und keine ISIN angegeben.",
            "Gib einen Namen, eine WKN oder eine ISIN an.",
        )
    if ISIN_RE.fullmatch(raw):
        isin = raw.upper()
        candidate = client.lookup_isin(isin)
        if candidate:
            candidate = dict(candidate)
            candidate["isin"] = candidate.get("isin") or isin
            return candidate
        return {"isin": isin, "wkn": "", "name": "", "typ": "aktie"}

    candidates = client.resolve_candidates(raw)
    if not candidates:
        raise NotFoundError(
            f"nicht gefunden: Kein Wertpapier zu {raw!r} gefunden.",
            "Suche mit `boerse-frankfurt aktien <Name>` oder "
            "`boerse-frankfurt etf <Name>` oder gib eine ISIN an.",
        )
    if len(candidates) == 1:
        return candidates[0]
    if not json_mode and sys.stdin.isatty() and sys.stdout.isatty():
        print(f"Mehrdeutige Treffer fuer {raw!r}:", file=sys.stderr)
        for number, cand in enumerate(candidates, start=1):
            print(
                f"{number}) {_candidate_line(cand)}",
                file=sys.stderr,
            )
        sys.stderr.write(f"Auswahl [1-{len(candidates)}]: ")
        sys.stderr.flush()
        try:
            line = sys.stdin.readline()
        except (EOFError, KeyboardInterrupt) as exc:
            raise CliError(
                "Auswahl abgebrochen.",
                "Erneut starten und eine Nummer waehlen oder die ISIN direkt angeben.",
                code=1,
            ) from exc
        if not line:
            raise CliError(
                "Auswahl abgebrochen (keine Eingabe).",
                "Erneut starten und eine Nummer waehlen oder die ISIN direkt angeben.",
                code=1,
            )
        text = line.strip()
        try:
            choice = int(text)
        except ValueError as exc:
            raise UsageError(
                f"Ungueltige Auswahl: {text!r}.",
                f"Waehle eine Nummer von 1 bis {len(candidates)}.",
            ) from exc
        if not 1 <= choice <= len(candidates):
            raise UsageError(
                f"Ungueltige Auswahl: {choice}.",
                f"Waehle eine Nummer von 1 bis {len(candidates)}.",
            )
        return candidates[choice - 1]
    listed = "; ".join(
        f"{number}) {_candidate_line(cand)}"
        for number, cand in enumerate(candidates[:12], start=1)
    )
    more = "" if len(candidates) <= 12 else f" ... ({len(candidates)} Treffer)"
    raise UsageError(
        f"Mehrdeutiger Name {raw!r}. Kandidaten: {listed}{more}.",
        "Gib eine eindeutige ISIN an (z. B. die ISIN eines Kandidaten) oder "
        "praezisiere den Namen.",
    )


def _quote_spread(quote: dict[str, Any]) -> tuple[float | None, float | None]:
    bid = quote.get("bidLimit")
    ask = quote.get("askLimit")
    has_bid = _is_number(bid) and float(bid) > 0
    has_ask = _is_number(ask) and float(ask) > 0
    if not (has_bid and has_ask):
        return None, None
    raw = quote.get("spreadAbsolute")
    if _is_number(raw) and float(raw) >= 0:
        spread = round(float(raw), 4)
    else:
        diff = float(ask) - float(bid)
        spread = round(diff, 4) if diff >= 0 else None
    raw_pct = quote.get("spreadRelative")
    if _is_number(raw_pct) and float(raw_pct) >= 0:
        spread_pct = round(float(raw_pct), 2)
    elif spread is not None:
        mid = (float(bid) + float(ask)) / 2.0
        spread_pct = round(spread / mid * 100.0, 2) if mid > 0 else None
    else:
        spread_pct = None
    return spread, spread_pct


def cmd_kurs(args: argparse.Namespace, json_mode: bool) -> int:
    settings = load_settings()
    boerse = _validate_boerse(args.boerse, settings)
    client = ApiClient()
    resolved = _resolve_value(client, args.wertpapier, json_mode)
    isin = resolved["isin"]
    name = resolved.get("name") or isin
    wkn = resolved.get("wkn") or ""
    quote = client.quote(isin, boerse)
    perf = client.performance(isin, boerse)
    perf_map = performance_values(perf, [("1M", "months1"), ("1J", "years1")])
    spread, spread_pct = _quote_spread(quote)
    payload = {
        "isin": quote.get("isin") or isin,
        "name": name,
        "wkn": wkn,
        "boerse": boerse,
        "letzter_kurs": quote.get("lastPrice"),
        "waehrung": "EUR",
        "aenderung_prozent": quote.get("changeToPrevDayInPercent"),
        "aenderung_absolut": quote.get("changeToPrevDayAbsolute"),
        "geld": quote.get("bidLimit"),
        "geld_stueck": quote.get("bidSize"),
        "brief": quote.get("askLimit"),
        "brief_stueck": quote.get("askSize"),
        "spread": spread,
        "spread_prozent": spread_pct,
        "handelsstatus": quote.get("tradingStatus"),
        "instrument_status": quote.get("instrumentStatus"),
        "performance": perf_map,
    }
    if json_mode:
        _emit_json(payload)
    else:
        print(f"{name} ({payload['isin']}) | B\u00f6rse {boerse} | "
              f"Handelsstatus: {payload.get('handelsstatus') or '-'}")
        currency = payload["waehrung"]
        print(
            f"Letzter Kurs: {_fmt_price(payload['letzter_kurs'], currency)} "
            f"({_fmt_percent(payload['aenderung_prozent'], sign=True)} / "
            f"{_comma(payload['aenderung_absolut'], sign=True)} {currency})"
        )
        spread_text = (
            f"Spread {_fmt_price(payload['spread'], currency)} "
            f"({_fmt_percent(payload['spread_prozent'], sign=False)})"
            if _is_number(payload["spread"])
            else "Spread -"
        )
        print(
            f"Geld {_comma(payload['geld'])} x {_fmt_int(payload['geld_stueck'])} | "
            f"Brief {_comma(payload['brief'])} x {_fmt_int(payload['brief_stueck'])} | "
            f"{spread_text}"
        )
        print(
            f"Performance 1M: {_fmt_percent(payload['performance'].get('1M'), sign=True)} | "
            f"1J: {_fmt_percent(payload['performance'].get('1J'), sign=True)}"
        )
    return 0


def cmd_kennzahlen(args: argparse.Namespace, json_mode: bool) -> int:
    settings = load_settings()
    boerse = _validate_boerse(args.boerse, settings)
    client = ApiClient()
    resolved = _resolve_value(client, args.wertpapier, json_mode)
    isin = resolved["isin"]
    name = resolved.get("name") or isin
    keydata = client.key_data(isin)
    perf = client.performance(isin, boerse)
    mapping = [
        ("1M", "months1"),
        ("3M", "months3"),
        ("6M", "months6"),
        ("1J", "years1"),
        ("2J", "years2"),
        ("3J", "years3"),
    ]
    perf_map = performance_values(perf, mapping)
    beta = keydata.get("beta250")
    volatility = keydata.get("volatility250")
    volatility_pct = (
        round(float(volatility) * 100.0, 2) if _is_number(volatility) else None
    )
    payload = {
        "isin": keydata.get("isin") or isin,
        "name": name,
        "dividende": keydata.get("dividendPerShare"),
        "dividendenjahr": keydata.get("dividendYear"),
        "dividendenrendite": (
            round(float(keydata["dividendYield"]), 2)
            if _is_number(keydata.get("dividendYield"))
            else None
        ),
        "kgv": (
            round(float(keydata["priceEarningsRatio"]), 2)
            if _is_number(keydata.get("priceEarningsRatio"))
            else None
        ),
        "marktkapitalisierung": keydata.get("marketCapitalization"),
        "beta250": (
            round(float(beta), 2) if _is_number(beta) else None
        ),
        "volatilitaet250": volatility_pct,
        "performance": perf_map,
    }
    if json_mode:
        _emit_json(payload)
    else:
        print(f"{name} ({payload['isin']})")
        year = payload.get("dividendenjahr")
        year_text = f" ({year})" if year is not None else ""
        dividend = (
            f"{_comma(payload.get('dividende'))} EUR"
            if _is_number(payload.get("dividende"))
            else "-"
        )
        yield_text = _fmt_percent(payload.get("dividendenrendite"), sign=False)
        print(f"Dividende: {dividend}{year_text} | Rendite: {yield_text}")
        mcap = payload.get("marktkapitalisierung")
        mcap_text = (
            f"{_comma(float(mcap) / 1e9)} Mrd. EUR" if _is_number(mcap) else "-"
        )
        kgv = _comma(payload.get("kgv")) if _is_number(payload.get("kgv")) else "-"
        print(f"KGV: {kgv} | Marktkapitalisierung: {mcap_text}")
        beta_text = _comma(beta) if _is_number(beta) else "-"
        vol_text = _fmt_percent(volatility_pct, sign=False)
        print(f"Beta (250 Tage): {beta_text} | Volatilit\u00e4t (250 Tage): {vol_text}")
        print(
            "Performance: "
            + " | ".join(
                f"{label} {_fmt_percent(perf_map.get(label), sign=True)}"
                for label, _ in mapping
            )
        )
    return 0


def cmd_watch(args: argparse.Namespace, json_mode: bool) -> int:
    handler = getattr(args, "watch_handler", None)
    if handler is None:
        return cmd_watch_list(args, json_mode)
    return handler(args, json_mode)


def _watch_public(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "isin": entry["isin"],
            "boerse": entry["boerse"],
            "schwelle_prozent": entry.get("schwelle_prozent"),
        }
        for entry in entries
    ]


def cmd_watch_list(args: argparse.Namespace, json_mode: bool) -> int:
    entries = load_watch_entries()
    payload = {"anzahl": len(entries), "eintraege": _watch_public(entries)}
    if json_mode:
        _emit_json(payload)
    else:
        if not entries:
            print("Watch-Liste ist leer.")
        else:
            for number, entry in enumerate(entries, start=1):
                schwelle = entry.get("schwelle_prozent")
                threshold = (
                    f" | Schwelle {_fmt_percent(schwelle, sign=False)}"
                    if _is_number(schwelle)
                    else ""
                )
                print(
                    f"{number}) {entry['isin']} | Boerse {entry['boerse']}{threshold}"
                )
    return 0


def cmd_watch_add(args: argparse.Namespace, json_mode: bool) -> int:
    isin = _validate_isin(args.isin)
    settings = load_settings()
    boerse = _validate_boerse(args.boerse, settings)
    threshold = _validate_nonnegative(args.schwelle_prozent, "--schwelle-prozent")
    entries = load_watch_entries()
    existing = next((entry for entry in entries if entry["isin"] == isin), None)
    if existing is None:
        entries.append(
            {
                "isin": isin,
                "boerse": boerse,
                "schwelle_prozent": threshold,
                "signatur": None,
            }
        )
    else:
        if existing.get("boerse") != boerse:
            existing["signatur"] = None
        existing["boerse"] = boerse
        existing["schwelle_prozent"] = threshold
    save_watch_entries(entries)
    payload = {
        "aktion": "add",
        "isin": isin,
        "boerse": boerse,
        "schwelle_prozent": threshold,
        "anzahl": len(entries),
    }
    if json_mode:
        _emit_json(payload)
    else:
        print(
            f"{isin} beobachtet (Boerse {boerse}"
            + (
                f", Schwelle {_fmt_percent(threshold, sign=False)}"
                if threshold is not None
                else ""
            )
            + f"). Eintraege: {len(entries)}"
        )
    return 0


def cmd_watch_remove(args: argparse.Namespace, json_mode: bool) -> int:
    isin = _validate_isin(args.isin)
    entries = load_watch_entries()
    remaining = [entry for entry in entries if entry["isin"] != isin]
    removed = len(remaining) != len(entries)
    if removed:
        save_watch_entries(remaining)
    payload = {
        "aktion": "remove",
        "isin": isin,
        "entfernt": removed,
        "anzahl": len(remaining),
    }
    if json_mode:
        _emit_json(payload)
    else:
        print(
            f"{isin} "
            + ("entfernt" if removed else "war nicht in der Watch-Liste")
            + f". Eintraege: {len(remaining)}"
        )
    return 0


def cmd_watch_check(args: argparse.Namespace, json_mode: bool) -> int:
    entries = load_watch_entries()
    if not entries:
        payload = {"anzahl": 0, "geprueft": 0, "treffer": []}
        if json_mode:
            _emit_json(payload)
        else:
            print("Watch-Liste ist leer – nichts zu pruefen.")
        return 0
    client = ApiClient()
    updated: list[dict[str, Any]] = []
    treffer: list[dict[str, Any]] = []
    for entry in entries:
        isin = entry["isin"]
        boerse = entry.get("boerse") or "XETR"
        quote = client.quote(isin, boerse)
        current = {
            "lastPrice": quote.get("lastPrice"),
            "tradingStatus": quote.get("tradingStatus"),
            "instrumentStatus": quote.get("instrumentStatus"),
        }
        previous = entry.get("signatur")
        if isinstance(previous, dict):
            price_changed = previous.get("lastPrice") != current.get("lastPrice")
            status_changed = (
                previous.get("tradingStatus") != current.get("tradingStatus")
                or previous.get("instrumentStatus") != current.get("instrumentStatus")
            )
            threshold = entry.get("schwelle_prozent")
            report = False
            raw_change_percent: float | None = None
            change_percent: float | None = None
            if status_changed:
                report = True
            if price_changed:
                old_price = previous.get("lastPrice")
                new_price = current.get("lastPrice")
                if _is_number(old_price) and float(old_price) != 0.0 and _is_number(new_price):
                    raw_change_percent = (
                        (float(new_price) - float(old_price)) / float(old_price) * 100.0
                    )
                    change_percent = round(raw_change_percent, 2)
                if threshold is None:
                    report = True
                elif raw_change_percent is not None and abs(raw_change_percent) >= float(threshold):
                    report = True
            if report:
                treffer.append(
                    {
                        "isin": isin,
                        "boerse": boerse,
                        "vorher": previous.get("lastPrice"),
                        "kurs": current.get("lastPrice"),
                        "aenderung_prozent": change_percent,
                        "handelsstatus": current.get("tradingStatus"),
                        "instrument_status": current.get("instrumentStatus"),
                    }
                )
        new_entry = dict(entry)
        new_entry["signatur"] = current
        updated.append(new_entry)
    save_watch_entries(updated)
    payload = {
        "anzahl": len(treffer),
        "geprueft": len(updated),
        "treffer": treffer,
    }
    if json_mode:
        _emit_json(payload)
    else:
        if not treffer:
            print(f"{len(updated)} Eintraege geprueft: keine Aenderungen.")
        else:
            print(f"{len(updated)} Eintraege geprueft: {len(treffer)} Aenderung(en).")
            for item in treffer:
                print(
                    f"- {item['isin']} ({item['boerse']}): "
                    f"{_comma(item.get('vorher'))} -> {_comma(item.get('kurs'))} "
                    f"({_fmt_percent(item.get('aenderung_prozent'), sign=True)})"
                )
    return 0


def cmd_config(args: argparse.Namespace, json_mode: bool) -> int:
    handler = getattr(args, "config_handler", None)
    if handler is None:
        return cmd_config_show(args, json_mode)
    return handler(args, json_mode)


def cmd_config_show(args: argparse.Namespace, json_mode: bool) -> int:
    settings = load_settings()
    payload = {
        "boerse": settings["boerse"],
        "limit": settings["limit"],
        "watch_anzahl": len(load_watch_entries()),
    }
    if json_mode:
        _emit_json(payload)
    else:
        print(
            f"Boerse: {payload['boerse']} | Limit: {payload['limit']} | "
            f"Watch-Eintraege: {payload['watch_anzahl']}"
        )
    return 0


def cmd_config_set(args: argparse.Namespace, json_mode: bool) -> int:
    if args.boerse is None and args.limit is None:
        raise UsageError(
            "config set braucht mindestens eine Option: --boerse oder --limit.",
            "Nutze z. B. `boerse-frankfurt config set --boerse XFRA --limit 10`.",
        )
    settings = load_settings()
    if args.boerse is not None:
        settings["boerse"] = _validate_boerse(args.boerse, settings)
    if args.limit is not None:
        settings["limit"] = _validate_limit(args.limit, settings)
    save_settings(settings)
    payload = {
        "boerse": settings["boerse"],
        "limit": settings["limit"],
        "watch_anzahl": len(load_watch_entries()),
    }
    if json_mode:
        _emit_json(payload)
    else:
        print(f"Gespeichert: Boerse {payload['boerse']} | Limit {payload['limit']}.")
    return 0


def cmd_config_reset(args: argparse.Namespace, json_mode: bool) -> int:
    delete_settings()
    payload = {
        "zurueckgesetzt": True,
        "boerse": DEFAULT_SETTINGS["boerse"],
        "limit": DEFAULT_SETTINGS["limit"],
    }
    if json_mode:
        _emit_json(payload)
    else:
        print(
            f"Konfiguration zurueckgesetzt: Boerse {payload['boerse']} | "
            f"Limit {payload['limit']}."
        )
    return 0


def _error_output(exc: CliError, json_mode: bool) -> None:
    if json_mode:
        _emit_json(
            {"fehler": exc.message, "naechster_schritt": exc.naechster_schritt}
        )
    else:
        sys.stderr.write(f"Fehler: {exc.message}\n")
        sys.stderr.write(f"Naechster Schritt: {exc.naechster_schritt}\n")


def main(argv: list[str] | None = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    wants_json = "--json" in args_list
    parse_json_mode = wants_json or not sys.stdout.isatty()
    parser = build_parser()
    try:
        args = parser.parse_args(args_list)
    except CliError as exc:
        _error_output(exc, parse_json_mode)
        return exc.code
    except KeyboardInterrupt:
        _error_output(
            CliError(
                "Abgebrochen.",
                "Erneut starten oder `boerse-frankfurt --help` anzeigen.",
                code=130,
            ),
            parse_json_mode,
        )
        return 130
    json_mode = bool(getattr(args, "json", False)) or not sys.stdout.isatty()
    command = getattr(args, "command", None)
    try:
        if not command:
            raise UsageError(
                "Kein Unterkommando angegeben.",
                "Nutze `boerse-frankfurt --help` fuer die Liste der Befehle.",
            )
        handler = getattr(args, "handler", None)
        if handler is None:
            raise UsageError(
                "Kein Unterkommando angegeben.",
                "Nutze `boerse-frankfurt --help` fuer die Liste der Befehle.",
            )
        return int(handler(args, json_mode))
    except CliError as exc:
        _error_output(exc, json_mode)
        return exc.code
    except KeyboardInterrupt:
        _error_output(
            CliError(
                "Abgebrochen.",
                "Erneut starten oder `boerse-frankfurt --help` anzeigen.",
                code=130,
            ),
            json_mode,
        )
        return 130
    except EOFError:
        _error_output(
            CliError(
                "Eingabe abgebrochen (EOF).",
                "Erneut starten oder Werte direkt als Argument angeben.",
                code=1,
            ),
            json_mode,
        )
        return 1
    except BrokenPipeError:
        return 0
    except Exception as exc:  # noqa: BLE001 - nie Traceback im Terminal
        _error_output(
            CliError(
                f"Unerwarteter Fehler: {type(exc).__name__}: {exc}",
                "Pruefe die Eingabe mit `boerse-frankfurt --help` oder versuche es erneut.",
                code=1,
            ),
            json_mode,
        )
        return 1
