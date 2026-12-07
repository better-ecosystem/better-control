"""Persistent application settings."""

from __future__ import annotations

import copy
import json
import os
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from better_control.config.paths import config_dir, ensure_directory
from better_control.core.logger import LogLevel, Logger

SETTINGS_FILE = config_dir() / "settings.json"

TAB_NAMES = (
    "Volume",
    "Wi-Fi",
    "Bluetooth",
    "Battery",
    "Display",
    "Power",
    "Autostart",
    "USBGuard",
)

DEFAULT_SETTINGS: dict[str, Any] = {
    "visibility": {},
    "language": "en",
    "vertical_tabs": False,
    "vertical_tabs_icon_only": False,
    "tab_order": list(TAB_NAMES),
}

_lock = threading.RLock()


def ensure_config_dir(logger: Logger) -> Path:
    directory = config_dir()
    try:
        ensure_directory(directory)
    except OSError as error:
        logger.log(LogLevel.Error, f"Could not create config directory: {error}")
    return directory


def _merge_defaults(settings: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(DEFAULT_SETTINGS)
    for key, value in settings.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key].update(value)
        else:
            merged[key] = value

    if not isinstance(merged.get("visibility"), dict):
        merged["visibility"] = {}
    if not isinstance(merged.get("tab_order"), list):
        merged["tab_order"] = list(DEFAULT_SETTINGS["tab_order"])
    else:
        merged["tab_order"] = [
            name for name in merged["tab_order"] if isinstance(name, str)
        ]
        if not merged["tab_order"]:
            merged["tab_order"] = list(DEFAULT_SETTINGS["tab_order"])
    for key in ("vertical_tabs", "vertical_tabs_icon_only"):
        if not isinstance(merged.get(key), bool):
            merged[key] = False
    if not isinstance(merged.get("language"), str):
        merged["language"] = "en"
    return merged


def _backup_corrupt_file(path: Path, logger: Logger) -> None:
    backup = path.with_name(f"{path.name}.corrupt-{datetime.now():%Y%m%d-%H%M%S}")
    try:
        path.replace(backup)
        logger.log(LogLevel.Warn, f"Backed up malformed settings to {backup}")
    except OSError as error:
        logger.log(LogLevel.Warn, f"Could not back up malformed settings: {error}")


def load_settings(logger: Logger) -> dict[str, Any]:
    with _lock:
        ensure_config_dir(logger)
        if not SETTINGS_FILE.exists():
            return copy.deepcopy(DEFAULT_SETTINGS)
        try:
            with SETTINGS_FILE.open(encoding="utf-8") as handle:
                settings = json.load(handle)
            if not isinstance(settings, dict):
                raise ValueError("settings root is not an object")
            logger.log(LogLevel.Info, f"Loaded settings from {SETTINGS_FILE}")
            return _merge_defaults(settings)
        except (OSError, ValueError, json.JSONDecodeError) as error:
            logger.log(LogLevel.Error, f"Could not load settings: {error}")
            _backup_corrupt_file(SETTINGS_FILE, logger)
            return copy.deepcopy(DEFAULT_SETTINGS)


def save_settings(settings: dict[str, Any], logger: Logger) -> bool:
    if not isinstance(settings, dict):
        logger.log(LogLevel.Error, "Settings must be a dictionary")
        return False

    with _lock:
        ensure_config_dir(logger)
        directory = SETTINGS_FILE.parent
        temp_path: Path | None = None
        try:
            merged = _merge_defaults(settings)
            file_descriptor, raw_path = tempfile.mkstemp(
                prefix=".settings-", suffix=".json", dir=directory
            )
            temp_path = Path(raw_path)
            with os.fdopen(file_descriptor, "w", encoding="utf-8") as handle:
                json.dump(merged, handle, indent=4)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, SETTINGS_FILE)
            temp_path = None
            logger.log(LogLevel.Info, f"Saved settings to {SETTINGS_FILE}")
            return True
        except (OSError, TypeError, ValueError) as error:
            logger.log(LogLevel.Error, f"Could not save settings: {error}")
            return False
        finally:
            if temp_path is not None:
                try:
                    temp_path.unlink()
                except OSError:
                    pass
