"""Autostart discovery and toggling for XDG, Sway, and Hyprland."""

from __future__ import annotations

import configparser
from dataclasses import dataclass
from pathlib import Path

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
    name = path.name.removesuffix(".desktop").removesuffix(".disabled")
    return StartupApp(
        name=name,
        kind="desktop",
        path=path,
        enabled=enabled,
        hidden=_is_hidden(path) if enabled else False,
    )


def _desktop_entries(directory: Path) -> dict[str, StartupApp]:
    apps: dict[str, StartupApp] = {}
    if not directory.is_dir():
        return apps
    for path in sorted(directory.iterdir()):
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
        if hidden:
            path.write_text(
                "[Desktop Entry]\nType=Application\nHidden=true\n",
                encoding="utf-8",
            )
        elif path.exists():
            path.unlink()
        return True
    except OSError:
        return False


def set_desktop_enabled(app: StartupApp, enabled: bool) -> bool:
    user_entry = USER_AUTOSTART_DIR / f"{app.name}.desktop"
    if app.path.parent == USER_AUTOSTART_DIR:
        if enabled:
            source = app.path if app.path.name.endswith(".desktop.disabled") else app.path
            target = USER_AUTOSTART_DIR / f"{app.name}.desktop"
            if source.name.endswith(".desktop.disabled"):
                source.rename(target)
            return True

        target = USER_AUTOSTART_DIR / f"{app.name}.desktop.disabled"
        source = USER_AUTOSTART_DIR / f"{app.name}.desktop"
        if source.exists():
            source.rename(target)
            return True
        return app.path.exists()

    if not enabled:
        return _write_override(user_entry, hidden=True)
    if app.hidden:
        return _write_override(user_entry, hidden=False)
    if user_entry.exists():
        user_entry.unlink()
    return True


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
