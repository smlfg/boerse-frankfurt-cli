# Anforderungen: boerse-frankfurt

## Zweck

`boerse-frankfurt` bringt offizielle Börse-Frankfurt- und Xetra-Daten aus der
öffentlichen API `api.boerse-frankfurt.de` ins Terminal. Das Werkzeug ist
read-only, braucht keinen Login und kann keine Orders auslösen. Es richtet sich
an Privatanleger, Analysten und Agenten, die schnell und skriptbar nach
Wertpapieren suchen, Kurse und Fundamentaldaten abrufen oder Kursänderungen
beobachten wollen.

## Nutzer-Aufgaben

1. **Aktien finden und sortieren** – nach Name, ISIN oder WKN suchen, nach Index
   (`dax`, `mdax`, `sdax`, `tecdax`, `eurostoxx50`) oder Land filtern, nach
   Umsatz, Kurs, Tagesänderung, Dividendenrendite oder KGV sortieren.
   Beispiel: „welche DAX-Aktien haben die höchste Dividendenrendite?“
2. **ETFs/ETPs finden und filtern** – nach Name, ISIN oder WKN suchen, nach
   Typ (ETF/ETC/ETN), Anbieter (z. B. iShares, Xtrackers, Vanguard),
   Ausschüttung (ausschüttend/thesaurierend) und maximaler TER filtern.
   Beispiel: „finde günstige thesaurierende MSCI-World-ETFs unter 0,20 % TER“.
3. **Live-Kurs und Orderbuch-Quote abrufen** – Letzter Kurs, Bid/Ask, Spread,
   Tagesänderung, Handelsstatus und 1M/1J-Performance für XETR oder XFRA.
   Beispiel: „wie steht SAP gerade auf Xetra?“
4. **Fundamentaldaten und Mehrjahres-Performance abrufen** – Dividende,
   Dividendenrendite, KGV, Marktkapitalisierung, Beta, Volatilität sowie
   Performance über 1M/3M/6M/1J/2J/3J.
5. **Watch** – gespeicherte Wertpapiere auf Kurs-/Schwellenänderungen prüfen.
   Die gespeicherte Signatur enthält keine volatilen Zeitstempel
   (`timestamp`, `timestampLastPrice`, `timestampRetailBid`,
   `timestampRetailAsk`), sondern nur stabile Kurs-/Status-Felder.
6. **Konfiguration** – Standard-Börse (`XETR`/`XFRA`) und Standard-Limit lokal
   speichern (Datei mit Rechten 0600, kein Login).

## Nachfrage

Quelle: Demand-Gate vom 21.12.2026
(`/home/box/cli-daily/demand-1221/demand.md`). Starke GitHub-Nachfrage nach
Börse-Frankfurt-/Xetra-Daten:

- `joqueka/bf4py` – ★55 (03/2026)
- `msrst/stocks_dl` – ★10
- `cardom/ghostfolio-xetra-scraper` – ★1 (11/2025)
- `coezbek/Bf4GS`
- npm `@ampms-libs/effect-boerse-frankfurt`

Lücke: 0 CLI auf GitHub/PyPI/npm (`boerse-frankfurt-cli`,
`boerse-frankfurt`, `xetra-cli` lieferten 404 auf PyPI), 0 MCP auf
GH/Glama/Smithery, 0 Einträge bei `maschinenlesbar-org`.

## Datenquelle

- Basis-URL: `https://api.boerse-frankfurt.de`, überschreibbar über
  `BOERSE_FRANKFURT_BASE_URL` (für Tests und Fake-Server).
- Header: `User-Agent`, `Accept: application/json`,
  `Content-Type: application/json`. Kein `Origin`-Header senden (die API
  antwortet sonst mit HTTP 403 `Invalid CORS request`).
- Endpunkte:
  - `POST /v1/search/equity_search` – Aktien-Suche (Serverfilter `indices`,
    `countries`, `isins`; Textsuche clientseitig).
  - `POST /v1/search/etp_search` – ETF-/ETP-Suche (`issuers` wird akzeptiert,
    aber unzuverlässig; `useOfProfits` liefert HTTP 400 → clientseitig filtern).
  - `GET /v1/data/quote_box/single?isin=<ISIN>&mic=<XETR|XFRA>` – Quote/Orderbuch.
  - `GET /v1/data/equity_key_data?isin=<ISIN>` – Fundamentaldaten Aktien.
  - `GET /v1/data/performance?isin=<ISIN>&mic=<XETR|XFRA>` – Mehrjahres-Performance.
- Einheiten: `overview.totalExpenseRatio` ist ein Dezimalbruch (`0.002` =
  0,20 %). CLI-Option `--max-ter 0.25` bedeutet 0,25 % (Vergleich gegen
  `0.0025`), Ausgabe in Prozent. `volatility250` ist ein Bruchteil
  (`0.42393` = 42,39 %). `spreadRelative` ist ein Prozentwert (`0.0317` =
  0,03 %).
- Leere Treffer: echte Antwort `{"data":[],"recordsTotal":0}` →
  erfolgreiche leere Liste (`"anzahl": 0`). Hinweise im 200-Body oder
  Fehlerantworten (z. B. `{"messages":["ISIN is not valid: …"]}`) sind Fehler,
  nie eine leere Trefferliste.
- Live-Erkundung vom 21.12.2026, Rohantworten und Notizen unter
  `scratch/live/` (nicht versioniert).

## Grenzen

- **Inoffiziell:** Die API ist nicht als öffentliche, stabile Schnittstelle
  dokumentiert; Endpunkte, Felder und Antwortformen können sich ohne Vorwarnung
  ändern. Das Tool ist kein Angebot der Börse Frankfurt.
- **Nur lesend:** Kein Login, keine Cookies, keine Orders, keine schreibenden
  Requests. Live wurde ausschließlich lesend GET/POST-Suche getestet
  (`scratch/live/NOTIZEN.md`).
- **Keine Anlageberatung:** Angezeigte Kurse und Kennzahlen können verzögert
  oder unvollständig sein; vor Handelsentscheidungen offizielle Quellen prüfen.
- **Keine Secrets/Personendaten:** Keine Zugangsdaten, keine echten Konten;
  Fixtures sind anonymisiert (Namen/Mails ggf. `example.invalid`).
- **Marktstatus:** Geschlossene Handelsstatus konnten live nicht beobachtet
  werden; Statuswerte werden unverändert angezeigt.
- **Watch vergleicht stabil:** Zeitstempel-Felder der API sind volatil und
  fließen nicht in die gespeicherte Signatur ein.
