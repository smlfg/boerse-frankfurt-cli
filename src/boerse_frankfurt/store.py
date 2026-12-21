"""Lokale Einstellungen und Watch-Liste (0600, kein Login)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .api import MARKETS, UsageError

DEFAULT_SETTINGS = {"boerse": "XETR", "limit": 20}


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME")
    if not base:
        home = os.environ.get("HOME") or os.path.expanduser("~")
        base = os.path.join(home, ".config")
    return Path(base) / "boerse-frankfurt"


def config_path() -> Path:
    return config_dir() / "config.json"


def watch_path() -> Path:
    return config_dir() / "watch.json"


def _ensure_dir() -> Path:
    directory = config_dir()
    directory.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(directory, 0o700)
    except OSError:
        pass
    return directory


def _read_json(path: Path) -> Any:
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError, ValueError):
        return None


def _write_json(path: Path, data: Any) -> None:
    _ensure_dir()
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def load_settings() -> dict[str, Any]:
    raw = _read_json(config_path())
    settings = dict(DEFAULT_SETTINGS)
    if isinstance(raw, dict):
        boerse = raw.get("boerse")
        if isinstance(boerse, str) and boerse.upper() in MARKETS:
            settings["boerse"] = boerse.upper()
        limit = raw.get("limit")
        if isinstance(limit, int) and not isinstance(limit, bool) and limit >= 1:
            settings["limit"] = limit
    return settings


def save_settings(settings: dict[str, Any]) -> None:
    _write_json(
        config_path(),
        {"boerse": settings["boerse"], "limit": int(settings["limit"])},
    )


def delete_settings() -> bool:
    path = config_path()
    try:
        path.unlink()
        return True
    except FileNotFoundError:
        return False
    except OSError as exc:
        raise UsageError(
            f"Konfiguration konnte nicht geloescht werden: {exc}",
            f"Pruefe die Rechte von {path}.",
        ) from exc


def load_watch_entries() -> list[dict[str, Any]]:
    raw = _read_json(watch_path())
    entries = raw.get("eintraege") if isinstance(raw, dict) else None
    if not isinstance(entries, list):
        return []
    result: list[dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        isin = entry.get("isin")
        if not isinstance(isin, str) or not isin:
            continue
        boerse = entry.get("boerse")
        if not isinstance(boerse, str) or boerse.upper() not in MARKETS:
            boerse = DEFAULT_SETTINGS["boerse"]
        schwelle = entry.get("schwelle_prozent")
        if not isinstance(schwelle, (int, float)) or isinstance(schwelle, bool):
            schwelle = None
        signatur = entry.get("signatur")
        if not isinstance(signatur, dict):
            signatur = None
        result.append(
            {
                "isin": isin.upper(),
                "boerse": boerse.upper(),
                "schwelle_prozent": schwelle,
                "signatur": signatur,
            }
        )
    return result


def save_watch_entries(entries: list[dict[str, Any]]) -> None:
    _write_json(watch_path(), {"eintraege": entries})
