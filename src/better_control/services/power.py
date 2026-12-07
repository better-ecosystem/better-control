"""Power actions and their persistent button configuration."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Any

from better_control.config.paths import config_dir, ensure_directory
from better_control.core.logger import LogLevel, Logger

POWER_SETTINGS_FILE = config_dir() / "power_settings.json"

DEFAULT_COMMANDS = {
    "lock": "loginctl lock-session",
    "logout": "loginctl terminate-user $USER",
    "suspend": "systemctl suspend",
    "hibernate": "systemctl hibernate",
    "reboot": "systemctl reboot",
    "shutdown": "systemctl poweroff",
}

if shutil.which("systemctl") is None:
    loginctl = shutil.which("loginctl")
    DEFAULT_COMMANDS.update(
        {
            "suspend": f"{loginctl} suspend" if loginctl else "zzz",
            "hibernate": f"{loginctl} hibernate" if loginctl else "ZZZ",
            "reboot": "reboot",
            "shutdown": "poweroff",
        }
    )

DEFAULT_COLORS = {
    "lock": "#4A90D9",
    "logout": "#729FCF",
    "suspend": "#8DB67A",
    "hibernate": "#AD7FA8",
    "reboot": "#F8C146",
    "shutdown": "#EF5350",
}

DEFAULT_SHORTCUTS = {
    "lock": "l",
    "logout": "o",
    "suspend": "s",
    "hibernate": "h",
    "reboot": "r",
    "shutdown": "p",
}

DEFAULT_POWER_SETTINGS: dict[str, Any] = {
    "lock": True,
    "logout": True,
    "suspend": True,
    "hibernate": True,
    "reboot": True,
    "shutdown": True,
    "commands": dict(DEFAULT_COMMANDS),
    "colors": dict(DEFAULT_COLORS),
    "shortcuts": dict(DEFAULT_SHORTCUTS),
    "show_keybinds": True,
}

DESTRUCTIVE_ACTIONS = frozenset({"logout", "reboot", "shutdown"})

_lock = threading.RLock()


def _merge_defaults(settings: dict[str, Any]) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for key, value in DEFAULT_POWER_SETTINGS.items():
        merged[key] = dict(value) if isinstance(value, dict) else value
    for key, value in settings.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key].update(value)
        else:
            merged[key] = value
    return merged


def load_power_settings(logger: Logger) -> dict[str, Any]:
    with _lock:
        try:
            if not POWER_SETTINGS_FILE.exists():
                return _merge_defaults({})
            with POWER_SETTINGS_FILE.open(encoding="utf-8") as handle:
                settings = json.load(handle)
            if not isinstance(settings, dict):
                raise ValueError("power settings root is not an object")
            commands = settings.get("commands")
            if isinstance(commands, dict) and shutil.which("systemctl") is None:
                for action, command in commands.items():
                    if isinstance(command, str) and command.startswith("systemctl "):
                        commands[action] = DEFAULT_COMMANDS.get(action, command)
            return _merge_defaults(settings)
        except (OSError, ValueError, json.JSONDecodeError) as error:
            logger.log(LogLevel.Error, f"Could not load power settings: {error}")
            return _merge_defaults({})


def save_power_settings(settings: dict[str, Any], logger: Logger) -> bool:
    with _lock:
        temp_path: Path | None = None
        try:
            ensure_directory(config_dir())
            file_descriptor, raw_path = tempfile.mkstemp(
                prefix=".power-", suffix=".json", dir=config_dir()
            )
            temp_path = Path(raw_path)
            with os.fdopen(file_descriptor, "w", encoding="utf-8") as handle:
                json.dump(_merge_defaults(settings), handle, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, POWER_SETTINGS_FILE)
            temp_path = None
            logger.log(LogLevel.Info, "Power menu settings saved")
            return True
        except (OSError, TypeError, ValueError) as error:
            logger.log(LogLevel.Error, f"Could not save power settings: {error}")
            return False
        finally:
            if temp_path is not None:
                try:
                    temp_path.unlink()
                except OSError:
                    pass


def execute_command(command: str, logger: Logger) -> bool:
    """Run a user-configured command through the shell."""
    command = command.strip()
    if not command:
        logger.log(LogLevel.Error, "Refusing to run an empty power command")
        return False
    logger.log(LogLevel.Info, f"Executing command: {command}")
    try:
        subprocess.Popen(["/bin/sh", "-c", command], start_new_session=True)
        return True
    except OSError as error:
        logger.log(LogLevel.Error, f"Could not execute command: {error}")
        return False
