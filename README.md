# boerse-frankfurt

Offizielle Börse-Frankfurt- und Xetra-Daten im Terminal: Aktien, ETFs/ETPs,
Live-Kurse mit Orderbuch-Quote, Fundamentaldaten, Mehrjahres-Performance und
Watch. Read-only, ohne Login, ohne Orders.

## Schnellstart

```bash
pipx install git+https://github.com/smlfg/boerse-frankfurt-cli
boerse-frankfurt aktien --index dax --limit 5
boerse-frankfurt etf "MSCI World" --max-ter 0.25 --limit 5
boerse-frankfurt kurs SAP
boerse-frankfurt kennzahlen SAP
```

Die Installation landet mit dem Befehl `boerse-frankfurt` im PATH. Beim ersten
Aufruf ist kein Login nötig; alle Abfragen sind lesend.

## Befehle und Beispiele

### Aktien suchen und filtern

```bash
boerse-frankfurt aktien --index dax --limit 5
boerse-frankfurt aktien "Siemens" --limit 5
boerse-frankfurt aktien SAP --index dax
boerse-frankfurt aktien DE0007164600
boerse-frankfurt aktien --index dax --sort dividende --limit 10
boerse-frankfurt aktien --land DE --min-dividende 3 --sort umsatz --limit 10
```

- `SUCHE` ist Name, ISIN oder WKN (case-insensitive, optional).
- `--index dax|mdax|sdax|tecdax|eurostoxx50`, `--land DE`,
  `--min-dividende PCT`, `--sort umsatz|kurs|aenderung|dividende|kgv`,
  `--limit N`.

### ETFs und ETPs suchen und filtern

```bash
boerse-frankfurt etf "MSCI World" --max-ter 0.25 --limit 5
boerse-frankfurt etf --anbieter iShares --typ ETF --limit 10
boerse-frankfurt etf --ausschuettung thesaurierend --max-ter 0.2 --limit 10
boerse-frankfurt etf IE00B4L5Y983
```

- `--max-ter 0.25` bedeutet 0,25 % (API-Dezimalbruch `0.0025`), die Ausgabe
  zeigt Prozent (z. B. `TER 0,20 %`).
- `--typ ETF|ETC|ETN`, `--anbieter NAME`,
  `--ausschuettung ausschuettend|thesaurierend`,
  `--sort umsatz|volumen|ter|aenderung`, `--limit N`.
- Alle Filter greifen clientseitig vor `--limit`; Folgeseiten werden nachgeladen.

### Live-Kurs und Orderbuch-Quote

```bash
boerse-frankfurt kurs SAP
boerse-frankfurt kurs "MSCI World"
boerse-frankfurt kurs DE0007164600 --boerse XFRA
```

Zeigt Letzter Kurs, Tagesänderung, Geld/Brief, Spread, Handelsstatus auf
`XETR`/`XFRA` und 1M/1J-Performance. Namen werden über die Aktien- und
ETF-Suche aufgelöst; bei mehrdeutigen Namen nennt das Tool Kandidaten mit ISIN.

### Fundamentaldaten und Mehrjahres-Performance

```bash
boerse-frankfurt kennzahlen SAP
boerse-frankfurt kennzahlen DE0007164600 --boerse XETR
```

Zeigt Dividende, Dividendenrendite, KGV, Marktkapitalisierung, Beta,
Volatilität und Performance über 1M/3M/6M/1J/2J/3J (nur Aktien).

### Watch

```bash
boerse-frankfurt watch add DE0007164600 --schwelle-prozent 2 --boerse XETR
boerse-frankfurt watch list
boerse-frankfurt watch check
boerse-frankfurt watch remove DE0007164600
```

`watch check` vergleicht nur stabile Kurs-/Status-Felder (`lastPrice`,
`tradingStatus`, `instrumentStatus`), keine volatilen Zeitstempel.

### Konfiguration

```bash
boerse-frankfurt config show
boerse-frankfurt config set --boerse XFRA --limit 10
boerse-frankfurt config reset
```

Gespeichert wird in `$XDG_CONFIG_HOME/boerse-frankfurt/config.json` (Standard
`~/.config/boerse-frankfurt/config.json`) mit Rechten 0600. Kein Login, keine
Zugangsdaten.

### JSON und globale Optionen

```bash
boerse-frankfurt --json aktien --index dax --limit 5
boerse-frankfurt etf "MSCI World" --max-ter 0.25 --json
```

`--json` funktioniert vor und nach dem Unterkommando und liefert genau ein
JSON-Objekt; ohne TTY ist JSON die Standardausgabe. `--version` und `--help`
(ebenso `<befehl> --help`) enden mit Exit 0.

## Umgebungsvariablen

- `BOERSE_FRANKFURT_BASE_URL` – Basis-URL der API, Standard
  `https://api.boerse-frankfurt.de` (für Tests/Fake-Server überschreibbar).
- `XDG_CONFIG_HOME` / `HOME` – Ort der lokalen Konfiguration.

## Exit-Codes

| Code | Bedeutung |
|---|---|
| `0` | Erfolg, auch echte leere Trefferliste (`anzahl: 0`) |
| `1` | Nicht gefunden / fachlicher oder Quellfehler (404, 410, Redirect, HTML statt JSON, Hinweisbody, unbekannte ISIN) |
| `2` | Usage: ungültige Option/Filterwerte, mehrdeutiger Name ohne TTY |
| `3` | Netzwerk-/Verbindungsfehler (Timeout, DNS, nicht erreichbar) |
| `4` | Login nötig – hier nicht verwendet (kein Login) |

Fehler nennen den nächsten Schritt und geben keine Tracebacks aus.

## Hinweis

Dieses Werkzeug ist **inoffiziell** und nutzt die öffentliche API
`api.boerse-frankfurt.de` read-only. Es ist kein Angebot der Börse Frankfurt;
Endpunkte und Felder können sich ohne Vorwarnung ändern. Keine
Anlageberatung. Es werden keine Orders ausgelöst und keine Zugangsdaten
gespeichert.

## Tests und UX-Spec

Die wichtigsten Nutzer-Aufgaben stehen als abtippbare Sitzungen in
[docs/UX.md](docs/UX.md); Anforderungen in [ANFORDERUNGEN.md](ANFORDERUNGEN.md),
das Schnittstellen-Contract in [INTERFACE.md](INTERFACE.md). Das UX-Gate liegt
unverändert unter `tests/harness/`.

## Lizenz

MIT – Copyright (c) smlfg
