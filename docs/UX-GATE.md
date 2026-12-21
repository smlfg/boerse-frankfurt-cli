# UX-Gate-Bericht

- Datum: 21.12.2026
- `python3 tests/harness/ux_check.py . --report scratch/ux_check.md` → Exit 0 (PASS)
- `python3 tests/harness/ux_session.py . --report scratch/ux_session.md` → Exit 0 (PASS)
- `pytest -q` → 118 passed

## ux_check.py

| ID | Ergebnis | Befund |
|---|---|---|
| UX00 | PASS | 10 Request(s) am Fake-Server, keine Fremdverbindung |
| UX01 | PASS | docs/UX.md: 4 Sitzungen, 0 formsteps |
| UX02 | PASS | keine Credential-Env-Variablen gefunden |
| UX03 | PASS | --help, --version und 6 Unterkommandos mit Exit 0 |
| UX04 | PASS | 6 Unterkommandos ohne Pflicht-Option statt positional |
| UX05 | PASS | 4 Sitzungen ohne JSON/Traceback im TTY |
| UX06 | PASS | Schnellstart: 4 Tool-Befehle, Installation passt |
| UX07 | PASS | keine ux-formsteps, keine schreibende Aktion |
| UX08 | PASS | keine formsteps, keine schreibende Aktion |
| UX09 | SKIP | keine schreibende Sitzung |

## ux_session.py

| Sitzung | Lauf | Ergebnis | Befund |
|---|---|---|---|
| Installation und DAX-Aktien auflisten | 1 | PASS | OK |
| ETFs nach Name und TER filtern | 1 | PASS | OK |
| Live-Kurs per Name abfragen | 1 | PASS | OK |
| Fundamentaldaten und Mehrjahres-Performance per Name abfragen | 1 | PASS | OK |
