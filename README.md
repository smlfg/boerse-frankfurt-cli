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

## Befehle

- `boerse-frankfurt aktien [SUCHE] [--index dax|mdax|sdax|tecdax|eurostoxx50] [--land DE] [--min-dividende PCT] [--sort umsatz|kurs|aenderung|dividende|kgv] [--limit N]`
- `boerse-frankfurt etf [SUCHE] [--typ ETF|ETC|ETN] [--anbieter NAME] [--ausschuettung ausschuettend|thesaurierend] [--max-ter PCT] [--sort umsatz|volumen|ter|aenderung] [--limit N]`
- `boerse-frankfurt kurs <NAME_ODER_ISIN> [--boerse XETR|XFRA]`
- `boerse-frankfurt kennzahlen <NAME_ODER_ISIN> [--boerse XETR|XFRA]`
- `boerse-frankfurt watch [add/list/check/remove]`
- `boerse-frankfurt config [show/set/reset]`

Globales `--json` funktioniert vor oder nach dem Unterkommando. Die Basis-URL
lässt sich über `BOERSE_FRANKFURT_BASE_URL` überschreiben (Standard:
`https://api.boerse-frankfurt.de`).

## UX-Spec und Tests

Die wichtigsten Nutzer-Aufgaben stehen als abtippbare Sitzungen in
[docs/UX.md](docs/UX.md). Das UX-Gate liegt unverändert unter `tests/harness/`.
