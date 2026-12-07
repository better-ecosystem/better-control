"""Filesystem locations used by Better Control."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

APP_NAME = "better-control"


def _xdg_path(environment: str, fallback: str) -> Path:
    value = os.environ.get(environment)
    return Path(value).expanduser() if value else Path(fallback).expanduser()


def config_dir() -> Path:
    return _xdg_path("XDG_CONFIG_HOME", "~/.config") / APP_NAME


def cache_dir() -> Path:
    return _xdg_path("XDG_CACHE_HOME", "~/.cache") / APP_NAME


def _private_directory(path: Path) -> Path | None:
    try:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        if path.stat().st_uid != os.getuid():
            return None
        path.chmod(0o700)
        return path
    except OSError:
        return None


def runtime_dir() -> Path:
    """Return a private per-user runtime directory.

    The legacy /tmp/better-control path is kept because waybar integrations
    write tab requests there. If it cannot be secured, fall back to the
    user's XDG runtime directory or a private temporary directory.
    """
    legacy = _private_directory(Path(tempfile.gettempdir()) / APP_NAME)
    if legacy is not None:
        return legacy

    xdg_runtime = os.environ.get("XDG_RUNTIME_DIR")
    if xdg_runtime:
        path = _private_directory(Path(xdg_runtime) / APP_NAME)
        if path is not None:
            return path

    return Path(tempfile.mkdtemp(prefix=f"{APP_NAME}-"))


def ensure_directory(path: Path, mode: int = 0o700) -> Path:
    path.mkdir(parents=True, exist_ok=True, mode=mode)
    return path
