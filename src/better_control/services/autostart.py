"""Autostart discovery and toggling for XDG, Sway, and Hyprland."""

from __future__ import annotations

import configparser
from dataclasses import dataclass
from pathlib import Path
import re

from better_control.core.logger import LogLevel, Logger
from better_control.core.session import get_current_session
from better_control.services.hyprland import (
    get_hyprland_startup_apps,
    toggle_hyprland_startup,
)
from better_control.services.swaywm import get_sway_startup_apps, toggle_sway_startup

USER_AUTOSTART_DIR = Path.home() / ".config" / "autostart"
SYSTEM_AUTOSTART_DIR = Path("/etc/xdg/autostart")


@dataclass
class StartupApp:
    name: str
    kind: str
    path: Path
    enabled: bool
    hidden: bool = False


def _is_hidden(path: Path) -> bool:
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read(path, encoding="utf-8")
        return parser.getboolean("Desktop Entry", "Hidden", fallback=False)
    except (OSError, configparser.Error):
        return False


def _desktop_app(path: Path, enabled: bool) -> StartupApp:
    name = path.name.removesuffix(".disabled").removesuffix(".desktop")
    hidden = _is_hidden(path) if enabled else False
    return StartupApp(
        name=name,
        kind="desktop",
        path=path,
        enabled=enabled and not hidden,
        hidden=hidden,
    )


def _desktop_entries(directory: Path) -> dict[str, StartupApp]:
    apps: dict[str, StartupApp] = {}
    if not directory.is_dir():
        return apps
    try:
        paths = sorted(directory.iterdir())
    except OSError:
        return apps
    for path in paths:
        if not path.is_file():
            continue
        if path.name.endswith(".desktop"):
            app = _desktop_app(path, enabled=True)
        elif path.name.endswith(".desktop.disabled"):
            app = _desktop_app(path, enabled=False)
        else:
            continue
        apps[app.name] = app
    return apps


def _session_apps(logger: Logger) -> dict[str, StartupApp]:
    session = get_current_session()
    if session == "Hyprland":
        source = get_hyprland_startup_apps(logger)
    elif session == "sway":
        source = get_sway_startup_apps(logger)
    else:
        return {}

    apps = {}
    for name, info in source.items():
        apps[name] = StartupApp(
            name=name,
            kind=info["type"],
            path=Path(info["path"]),
            enabled=bool(info["enabled"]),
        )
    return apps


def discover_startup_apps(
    *,
    include_system: bool,
    include_hidden: bool,
    logger: Logger,
) -> dict[str, StartupApp]:
    apps = _desktop_entries(USER_AUTOSTART_DIR)
    if include_system:
        for name, app in _desktop_entries(SYSTEM_AUTOSTART_DIR).items():
            apps.setdefault(name, app)

    apps.update(_session_apps(logger))
    if not include_hidden:
        apps = {name: app for name, app in apps.items() if not app.hidden}
    logger.log(LogLevel.Debug, f"Found {len(apps)} autostart entries")
    return apps


def _write_override(path: Path, hidden: bool) -> bool:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "[Desktop Entry]\n"
            "Type=Application\n"
            f"Hidden={'true' if hidden else 'false'}\n"
            "X-Better-Control-Override=true\n",
            encoding="utf-8",
        )
        return True
    except OSError:
        return False


def _set_hidden(path: Path, hidden: bool) -> bool:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return False
    value = "true" if hidden else "false"
    if re.search(r"(?mi)^Hidden\s*=", text):
        text = re.sub(r"(?mi)^Hidden\s*=.*$", f"Hidden={value}", text)
    else:
        text = text.rstrip() + f"\nHidden={value}\n"
    try:
        path.write_text(text, encoding="utf-8")
        return True
    except OSError:
        return False


def set_desktop_enabled(app: StartupApp, enabled: bool) -> bool:
    if app.path.parent == USER_AUTOSTART_DIR:
        target = USER_AUTOSTART_DIR / f"{app.name}.desktop"
        if not enabled:
            if app.path.name.endswith(".desktop.disabled"):
                return True
            try:
                app.path.rename(USER_AUTOSTART_DIR / f"{app.name}.desktop.disabled")
                return True
            except OSError:
                return False

        source = app.path
        if source.name.endswith(".desktop.disabled"):
            try:
                source.rename(target)
            except OSError:
                return False
            source = target
        # The disabled file may have been disabled by a Hidden=true entry
        # rather than by its filename, so clear it before declaring success.
        if app.hidden or _is_hidden(source):
            return _set_hidden(source, False)
        return True

    # System-wide entries are disabled with a user override. Enabling one
    # again must remove the override: leaving a Hidden=false stub behind
    # would shadow the real desktop entry and lose its Exec line.
    override = USER_AUTOSTART_DIR / f"{app.name}.desktop"
    if enabled:
        if not override.exists():
            return True
        try:
            text = override.read_text(encoding="utf-8")
        except OSError:
            return False
        if "X-Better-Control-Override=true" not in text:
            return True
        try:
            override.unlink()
            return True
        except OSError:
            return False
    return _write_override(override, hidden=True)


def set_startup_enabled(app: StartupApp, enabled: bool, logger: Logger) -> bool:
    if app.kind == "desktop":
        success = set_desktop_enabled(app, enabled)
    elif app.kind == "hyprland":
        success = toggle_hyprland_startup(app.name, logger)
    elif app.kind == "sway":
        success = toggle_sway_startup(app.name, logger)
    else:
        logger.log(LogLevel.Error, f"Unknown autostart entry type: {app.kind}")
        return False

    if success:
        logger.log(
            LogLevel.Info,
            f"{'Enabled' if enabled else 'Disabled'} autostart entry {app.name}",
        )
    else:
        logger.log(
            LogLevel.Error,
            f"Could not {'enable' if enabled else 'disable'} autostart entry {app.name}",
        )
    return success
