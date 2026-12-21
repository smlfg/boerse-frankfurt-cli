# UX-Spec: boerse-frankfurt

Diese Datei beschreibt die wichtigsten Nutzer-Aufgaben von `boerse-frankfurt` als
abtippbare Terminal-Sitzungen. Das Werkzeug ist read-only und braucht keinen Login.
Alle Antworten der Sitzungen kommen im Test aus Fixtures unter `tests/fixtures/ux/`,
die aus echten Live-Antworten der Börse-Frankfurt-API gekürzt wurden.

## Meta

Das Tool spricht standardmäßig mit `https://api.boerse-frankfurt.de`. Für Tests und
den Fake-Server überschreibt `BOERSE_FRANKFURT_BASE_URL` die Basis-URL. Es gibt
keine Zugangsdaten (`credential_env` fehlt bewusst, UX09 entfällt).

```ux-meta
{"tool": "boerse-frankfurt",
 "install": "pipx install git+https://github.com/smlfg/boerse-frankfurt-cli",
 "base_url_env": "BOERSE_FRANKFURT_BASE_URL",
 "env": {}}
```

## Sitzungen

### Installation und DAX-Aktien auflisten

Der Index wird kurz per Name angegeben (`dax`, `mdax`, `sdax`, `tecdax`,
`eurostoxx50`). Die Ausgabe zeigt nummerierte Treffer mit Name, ISIN, WKN, Kurs und
Tagesänderung in deutscher Schreibweise.

```ux-session
$ pipx install git+https://github.com/smlfg/boerse-frankfurt-cli
< boerse-frankfurt
$ boerse-frankfurt aktien --index dax --limit 5
< 1) Siemens Energy AG (DE000ENER6Y0, WKN ENER6Y) | 132,64 EUR (+1,22 %)
< 2) MTU Aero Engines AG (DE000A0D9PT0, WKN A0D9PT) | 319,60 EUR (+5,79 %)
< 3) SAP SE (DE0007164600, WKN 716460) | 189,24 EUR (+1,09 %)
< 4) Rheinmetall AG (DE0007030009, WKN 703000) | 791,80 EUR (+1,98 %)
< 5) Infineon Technologies AG (DE0006231004, WKN 623100) | 51,10 EUR (+2,20 %)
! exit 0
```

### ETFs nach Name und TER filtern

Der Suchbegriff ist positional. `--max-ter 0.25` bedeutet 0,25 % und wird
clientseitig gegen jeden Treffer geprüft, bevor `--limit` greift.

```ux-session
$ boerse-frankfurt etf "MSCI World" --max-ter 0.25 --limit 5
< 1) iShares Core MSCI World UCITS ETF (IE00B4L5Y983, WKN A0RPWH) | TER 0,20 % | thesaurierend | iShares
< 2) Xtrackers MSCI World UCITS ETF 1C (IE00BJ0KDQ92, WKN A1XB5U) | TER 0,19 % | thesaurierend | Xtrackers
< 3) Xtrackers MSCI World UCITS ETF 1D (IE00BK1PV551, WKN A1XEY2) | TER 0,12 % | ausschüttend | Xtrackers
< 4) Xtrackers MSCI World ESG UCITS ETF 1C (IE00BZ02LR44, WKN A2AQST) | TER 0,20 % | thesaurierend | Xtrackers
< 5) Xtrackers MSCI World Information Technology UCITS ETF 1C (IE00BM67HT60, WKN A113FM) | TER 0,25 % | thesaurierend | Xtrackers
! exit 0
```

### Live-Kurs per Name abfragen

`kurs` löst Namen über die Aktien- und ETF-Suche auf und zeigt dann Kurs,
Geld/Brief, Spread, Handelsstatus und Kurz-Performance. Bei mehrdeutigen Namen
nennt das Tool die Kandidaten mit ISIN.

```ux-session
$ boerse-frankfurt kurs SAP
< SAP SE (DE0007164600) | Börse XETR | Handelsstatus: Continuous Trading
< Letzter Kurs: 189,26 EUR (+1,10 % / +2,06 EUR)
< Geld 189,20 x 98 | Brief 189,26 x 206 | Spread 0,06 EUR (0,03 %)
< Performance 1M: +3,17 % | 1J: -9,24 %
! exit 0
```

### Fundamentaldaten und Mehrjahres-Performance per Name abfragen

`kennzahlen` zeigt Dividende, Rendite, KGV, Marktkapitalisierung, Beta,
Volatilität und die Performance über 1M/3M/6M/1J/2J/3J.

```ux-session
$ boerse-frankfurt kennzahlen SAP
< SAP SE (DE0007164600)
< Dividende: 2,50 EUR (2025) | Rendite: 1,33 %
< KGV: 32,13 | Marktkapitalisierung: 230,10 Mrd. EUR
< Beta (250 Tage): 0,98 | Volatilität (250 Tage): 42,39 %
< Performance: 1M +3,17 % | 3M +3,63 % | 6M +41,27 % | 1J -9,24 % | 2J -19,96 % | 3J +37,74 %
! exit 0
```

## Lesende Routen

Alle Requests der Sitzungen gegen den Fake-Server. Die Aktien-Suche wird auch für
die Namensauflösung in `kurs SAP` und `kennzahlen SAP` verwendet; ihre Fixture
enthält deshalb die fünf DAX-Titel inklusive SAP SE. Die ETF-Fixture enthält fünf
echte MSCI-World-ETFs mit TER ≤ 0,25 % in Umsatz-Reihenfolge.

```ux-routes
[{"method":"POST","path":"/v1/search/equity_search","response":"tests/fixtures/ux/equity_search_dax.json","status":200,"content_type":"application/json"},
 {"method":"POST","path":"/v1/search/etp_search","response":"tests/fixtures/ux/etp_search_msci_world.json","status":200,"content_type":"application/json"},
 {"method":"GET","path":"/v1/data/quote_box/single","query_contains":"DE0007164600","response":"tests/fixtures/ux/quote_sap.json","status":200,"content_type":"application/json"},
 {"method":"GET","path":"/v1/data/equity_key_data","query_contains":"DE0007164600","response":"tests/fixtures/ux/keydata_sap.json","status":200,"content_type":"application/json"},
 {"method":"GET","path":"/v1/data/performance","query_contains":"DE0007164600","response":"tests/fixtures/ux/performance_sap.json","status":200,"content_type":"application/json"}]
```

## Formularschritte der schreibenden Aktion

Es gibt keine schreibende Aktion: das Tool ist read-only, ohne Login und ohne
Orders. Daher gibt es keinen `ux-formsteps`-Block.
