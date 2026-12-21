# Interface: boerse-frankfurt

Konsolenbefehl: `boerse-frankfurt` (Python-Paket `boerse_frankfurt`, Aufruf
alternativ `python -m boerse_frankfurt`). Read-only, kein Login.

## Globale Optionen

| Option | Bedeutung |
|---|---|
| `--json` | Ausgabe als genau ein JSON-Objekt auf stdout. Funktioniert vor **und** nach dem Unterkommando, auch im TTY (in Unterparsern `default=argparse.SUPPRESS`, damit der globale Wert nicht überschrieben wird). Ohne TTY ist JSON die Standardausgabe; im TTY ist Text der Standard. |
| `--version` | Programmversion ausgeben, Exit 0. |
| `-h`, `--help` | Hilfe ausgeben, Exit 0; auch `<befehl> --help` und `<befehl> <aktion> --help`. |

Ohne `--json` und mit TTY erscheint lesbare deutsche Textausgabe (deutsche
Zahlenformatierung, z. B. `132,64 EUR (+1,22 %)`). Fehler nennen den nächsten
Schritt und enthalten nie einen Traceback (auch nicht bei Strg+C/EOF). Mit
`--json` gehen Fehlerobjekte auf **stdout** (nicht stderr), damit
`json.loads(stdout)` funktioniert:

```json
{"fehler": "…", "naechster_schritt": "…"}
```

## Unterkommandos

### `boerse-frankfurt aktien [SUCHE] [OPTIONEN]`

Aktien suchen und filtern.

- `SUCHE` (optional, positional): Name, ISIN oder WKN, case-insensitive.
  Bei 12-stelliger ISIN direkte Serverabfrage über `isins: [ISIN]`; sonst
  Textsuche clientseitig über die geladenen Seiten.
- `--index dax|mdax|sdax|tecdax|eurostoxx50`: Indexfilter (Serverfilter
  `indices`; DAX `DE0008469008`, MDAX `DE0008467416`, SDAX `DE0009653386`,
  TecDAX `DE0007203275`, EURO STOXX 50 `EU0009658145`). Unbekannter Index →
  Exit 2 mit erlaubten Werten.
- `--land LAND`: Ländercode (z. B. `DE`, Serverfilter `countries`).
- `--min-dividende PCT`: minimale Dividendenrendite in Prozent (Zahl ≥ 0,
  clientseitiger Filter auf `keyData.dividendYield`).
- `--sort umsatz|kurs|aenderung|dividende|kgv` (Standard `umsatz`):
  `umsatz` servergestützt (`sorting: "TURNOVER"`, `sortOrder: "DESC"`), die
  übrigen clientseitig.
- `--limit N`: maximale Trefferzahl (Ganzzahl ≥ 1, Standard aus Config bzw.
  20). Filter und Sortierung greifen **vor** `--limit`. Seiten werden mit
  `offset`/`limit` (max. Seitengröße 300) nachgeladen, bis `limit` passende
  Treffer vorliegen oder die Quelle endet; ohne Filter liefert `--limit N` mit
  `N` > Seitengröße `N` eindeutige Treffer.

Ohne `--index` und `--land` werden standardmäßig deutsche Aktien (`countries:
["DE"]`) geladen. Textsuche lädt seitenweise bis `limit` erfüllt oder Seiten
erschöpft; Filter werden nie nach `--limit` angewendet.

Textzeile: `1) SAP SE (DE0007164600, WKN 716460) | 189,24 EUR (+1,09 %)`.

JSON:
```json
{"anzahl": 5, "treffer": [
  {"isin": "DE0007164600", "wkn": "716460", "name": "SAP SE",
   "kurs": 189.24, "waehrung": "EUR", "aenderung_prozent": 1.09,
   "dividende": 2.5, "dividendenrendite": 1.33, "kgv": 32.13,
   "marktkapitalisierung": 230098050000.0}
]}
```
Echte „keine Treffer“-Antwort (`data: []`) → Exit 0, `{"anzahl": 0, "treffer": []}`.

### `boerse-frankfurt etf [SUCHE] [OPTIONEN]`

ETFs/ETPs suchen und filtern. Alle Filter sind clientseitig und greifen immer
vor `--limit`; es wird seitenweise über `etp_search` (`offset`/`limit`, max.
Seitengröße ≥ 500) nachgeladen.

- `SUCHE` (optional, positional): Name, ISIN oder WKN, case-insensitive.
- `--typ ETF|ETC|ETN`: Instrumententyp (`instrumentType`, exakter Vergleich).
- `--anbieter NAME`: Anbieter (`keyData.issuer`, Teiltreffer case-insensitive).
- `--ausschuettung ausschuettend|thesaurierend`: Ausschüttungsart
  (`keyData.useOfProfits`, normalisiert aus `Distributing`/`Accumulating` bzw.
  deutschen Übersetzungen). Ungültiger Wert → Exit 2.
- `--max-ter PCT`: maximale TER in Prozent (Zahl ≥ 0; `0.25` bedeutet 0,25 %,
  Vergleich gegen `overview.totalExpenseRatio <= 0.0025`). Negativ → Exit 2.
- `--sort umsatz|volumen|ter|aenderung` (Standard `umsatz`): `umsatz`
  servergestützt, übrige clientseitig.
- `--limit N`: maximale Trefferzahl (Ganzzahl ≥ 1, Standard Config bzw. 20).

Textzeile: `1) iShares Core MSCI World UCITS ETF (IE00B4L5Y983, WKN A0RPWH) | TER 0,20 % | thesaurierend | iShares`.

JSON:
```json
{"anzahl": 5, "treffer": [
  {"isin": "IE00B4L5Y983", "wkn": "A0RPWH",
   "name": "iShares Core MSCI World UCITS ETF", "typ": "ETF",
   "anbieter": "iShares", "ausschuettung": "thesaurierend",
   "ter_prozent": 0.2, "kurs": 130.645, "waehrung": "EUR",
   "aenderung_prozent": 0.38, "benchmark": "MSCI World Index"}
]}
```
Leere Quelle `data: []` → Exit 0, `"anzahl": 0`.

### `boerse-frankfurt kurs <NAME_ODER_ISIN> [--boerse XETR|XFRA]`

Live-Kurs, Bid/Ask/Spread, Tagesänderung, Handelsstatus und 1M/1J-Performance.

- `<NAME_ODER_ISIN>` (Pflicht, positional): 12-stellige ISIN direkt oder Name
  bzw. WKN. Namen werden über `aktien`/`etf` aufgelöst (exakter Treffer vor
  Teilstring). Bei mehrdeutigem Namen nennt das Tool die Kandidaten mit ISIN
  und WKN (im TTY nummerierte Auswahl, sonst Exit 2 mit Auswahlliste; im
  nicht-interaktiven Betrieb ISIN angeben). Kein Treffer → Exit 1 mit
  nächstem Schritt.
- `--boerse XETR|XFRA` (Standard aus Config, sonst `XETR`). Ungültig → Exit 2.

Text (Beispiel SAP XETR):
```text
SAP SE (DE0007164600) | Börse XETR | Handelsstatus: Continuous Trading
Letzter Kurs: 189,26 EUR (+1,10 % / +2,06 EUR)
Geld 189,20 x 98 | Brief 189,26 x 206 | Spread 0,06 EUR (0,03 %)
Performance 1M: +3,17 % | 1J: -9,24 %
```

JSON:
```json
{"isin": "DE0007164600", "name": "SAP SE", "wkn": "716460",
 "boerse": "XETR", "letzter_kurs": 189.26, "waehrung": "EUR",
 "aenderung_prozent": 1.1, "aenderung_absolut": 2.06,
 "geld": 189.2, "geld_stueck": 98, "brief": 189.26, "brief_stueck": 206,
 "spread": 0.06, "spread_prozent": 0.03,
 "handelsstatus": "Continuous Trading", "instrument_status": "Active",
 "performance": {"1M": 3.17, "1J": -9.24}}
```
Unbekannte ISIN / 404 / 410 / Redirect (301/302) / falscher Inhaltstyp
(200 `text/html` statt JSON) / leeres JSON `{}` → Exit 1 mit
„nicht gefunden“ (oder Quellenfehler) und nächstem Schritt, nie Traceback.

### `boerse-frankfurt kennzahlen <NAME_ODER_ISIN> [--boerse XETR|XFRA]`

Fundamentaldaten (nur Aktien) und Mehrjahres-Performance (1M/3M/6M/1J/2J/3J).

- `<NAME_ODER_ISIN>` (Pflicht, positional): ISIN oder Name (Auflösung wie bei
  `kurs`).
- `--boerse XETR|XFRA` (Standard Config bzw. `XETR`).

Text (Beispiel SAP):
```text
SAP SE (DE0007164600)
Dividende: 2,50 EUR (2025) | Rendite: 1,33 %
KGV: 32,13 | Marktkapitalisierung: 230,10 Mrd. EUR
Beta (250 Tage): 0,98 | Volatilität (250 Tage): 42,39 %
Performance: 1M +3,17 % | 3M +3,63 % | 6M +41,27 % | 1J -9,24 % | 2J -19,96 % | 3J +37,74 %
```

JSON:
```json
{"isin": "DE0007164600", "name": "SAP SE",
 "dividende": 2.5, "dividendenjahr": 2025, "dividendenrendite": 1.33,
 "kgv": 32.13, "marktkapitalisierung": 230098050000.0,
 "beta250": 0.98, "volatilitaet250": 42.39,
 "performance": {"1M": 3.17, "3M": 3.63, "6M": 41.27,
                 "1J": -9.24, "2J": -19.96, "3J": 37.74}}
```
Unbekannte ISIN / Nicht-Aktie (HTTP 500 bzw. `null`-Felder) → Exit 1 mit
Hinweis auf `boerse-frankfurt aktien` / `kurs`. Fehlerformen wie bei `kurs`.

### `boerse-frankfurt watch [AKTION]`

Gespeicherte Wertpapiere (ISIN + optionale Schwelle/Börse) beobachten. Ohne
Aktion wird `list` ausgeführt.

- `watch list` – Einträge anzeigen:
  `{"anzahl": N, "eintraege": [{"isin": ..., "boerse": ..., "schwelle_prozent": ...}]}`.
  Leere Liste → Exit 0, `"anzahl": 0`.
- `watch add <ISIN> [--schwelle-prozent PCT] [--boerse XETR|XFRA]` – Eintrag
  speichern/aktualisieren (kein Netzwerk-Request; ISIN-Format und Börse werden
  validiert, ungültig → Exit 2). JSON:
  `{"aktion": "add", "isin": ..., "boerse": ..., "schwelle_prozent": ..., "anzahl": N}`.
- `watch check` – für jeden Eintrag `quote_box/single` abrufen und mit dem
  zuletzt gespeicherten stabilen Zustand vergleichen. Signaturfelder:
  nur `lastPrice`, `tradingStatus`, `instrumentStatus` – **keine** Zeitstempel
  (`timestamp`, `timestampLastPrice`, `timestampRetailBid`,
  `timestampRetailAsk`). Ändert sich nur ein Zeitstempel, gilt der Eintrag als
  unverändert. Schwellen (`--schwelle-prozent`) gelten für die relative
  Kursänderung seit dem letzten Check; ohne Schwelle zählt jede Kurs- oder
  Statusänderung. Nach dem Check wird der aktuelle stabile Zustand gespeichert;
  beim ersten Check eines Eintrags wird nur der Ausgangszustand gespeichert und
  keine Änderung gemeldet. JSON: `{"anzahl": N, "geprueft": M, "treffer": [...]}`
  (`anzahl` = Anzahl gemeldeter Änderungen). Keine Änderungen → Exit 0, `"anzahl": 0` und
  `"treffer": []`. Quellhinweis/Fehler (404/410/302/text/html/Hinweisbody)
  → Fehler-Exit ≠ 0 mit nächstem Schritt, **nie** „keine neuen“/`"anzahl": 0`.
- `watch remove <ISIN>` – Eintrag entfernen, idempotent (auch wenn nicht
  vorhanden Exit 0). JSON:
  `{"aktion": "remove", "isin": ..., "entfernt": bool, "anzahl": N}`.

### `boerse-frankfurt config [show|set|reset]`

Lokale Einstellungen (kein Login). Ohne Aktion wird `show` ausgeführt.

- `config show` (Standard): `{"boerse": "XETR", "limit": 20, "watch_anzahl": N}`.
- `config set [--boerse XETR|XFRA] [--limit N]` – mindestens eine Option
  angeben (sonst Exit 2 mit nächstem Schritt). `--limit` Ganzzahl ≥ 1.
  Speichert in `config.json` mit Rechten 0600.
- `config reset` – Config-Datei löschen (idempotent), Exit 0.
  JSON: `{"zurueckgesetzt": true, "boerse": "XETR", "limit": 20}`.

## Exit-Codes

| Code | Bedeutung |
|---|---|
| `0` | Erfolg, inkl. echte leere Trefferliste (`"anzahl": 0`) und idempotentes Entfernen/Reset. |
| `1` | Fachlicher/inhaltlicher Fehler: nicht gefunden (404, 410, Redirect 301/302 auf Suche/Start, 200 mit HTML statt JSON, leeres JSON `{}`), unbekannte ISIN, Hinweis im 200-Body, Quellfehler (HTTP 4xx/5xx), kein Namensauflösungs-Treffer. Meldung enthält „nicht gefunden“ bzw. Ursache und nächsten Schritt. |
| `2` | Usage: ungültige Option/Unterkommando/Filterwert (`--limit 0` oder negativ, unbekannter Index, unbekannte Börse, negative `--max-ter`, ungültige Ausschüttung, fehlende Pflichtargumente), mehrdeutiger Name ohne TTY. Nennt erlaubte Werte/nächsten Schritt. Auch bei `--json` genau ein JSON-Fehlerobjekt. |
| `3` | Netz/Quelle nicht erreichbar: Verbindungsfehler, Timeout, DNS (Transportfehler). Nennt nächsten Schritt (z. B. Verbindung/`BOERSE_FRANKFURT_BASE_URL` prüfen). |
| `4` | Login nötig o. Ä. – bei diesem Tool nicht verwendet (kein Login). |

## Ausgabeformat

- Text (TTY, ohne `--json`): lesbare deutsche Ausgabe, nummerierte Treffer,
  Dezimalkomma, Prozent mit Vorzeichen, keine JSON-Zeilen, keine Tracebacks.
- JSON (`--json` oder stdout kein TTY): genau ein JSON-Objekt auf stdout;
  Prompts/Meldungen nur auf stderr. Fehlerobjekt `{"fehler", "naechster_schritt"}`.
- `--json` ist an jeder Stellung erlaubt: `boerse-frankfurt --json <cmd> …`
  und `boerse-frankfurt <cmd> … --json` (auch `watch list --json`,
  `config show --json`).

## Umgebungsvariablen und Config-Pfade

| Variable / Pfad | Bedeutung |
|---|---|
| `BOERSE_FRANKFURT_BASE_URL` | Basis-URL der API, Standard `https://api.boerse-frankfurt.de` (für Fake-Server/Tests). Ungültige URL → sauberer Exit 2/3 ohne Traceback. |
| `XDG_CONFIG_HOME` | Basis für Config-Verzeichnis; Datei `$XDG_CONFIG_HOME/boerse-frankfurt/config.json` (Standard `~/.config/boerse-frankfurt/config.json`), Rechte 0600, Verzeichnis 0700. |
| `HOME` | Fallback für `~/.config/boerse-frankfurt/config.json`, wenn `XDG_CONFIG_HOME` leer ist. |

Es gibt keine Credential-Env-Variablen und keinen Login-Befehl. Es sind keine
datumsabhängigen Befehle vorhanden; eine `BOERSE_FRANKFURT_HEUTE`-Variable
existiert daher nicht.
