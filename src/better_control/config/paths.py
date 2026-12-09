"""Filesystem locations used by Better Control."""

from __future__ import annotations

import os
import stat
import tempfile
from pathlib import Path

APP_NAME = "better-control"

_runtime_dir_cache: Path | None = None


def _xdg_path(environment: str, fallback: str) -> Path:
    value = os.environ.get(environment)
    return Path(value).expanduser() if value else Path(fallback).expanduser()


def config_dir() -> Path:
    return _xdg_path("XDG_CONFIG_HOME", "~/.config") / APP_NAME


def cache_dir() -> Path:
    return _xdg_path("XDG_CACHE_HOME", "~/.cache") / APP_NAME


def _private_directory(path: Path) -> Path | None:
    try:
        # Refuse symlinks: a pre-created /tmp/better-control symlink could
        # otherwise make us chmod an unrelated directory owned by the user.
        if path.is_symlink():
            return None
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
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
    global _runtime_dir_cache
    if _runtime_dir_cache is not None and _runtime_dir_cache.is_dir():
        return _runtime_dir_cache

    legacy = _private_directory(Path(tempfile.gettempdir()) / APP_NAME)
    if legacy is not None:
        _runtime_dir_cache = legacy
        return legacy

    xdg_runtime = os.environ.get("XDG_RUNTIME_DIR")
    if xdg_runtime:
        path = _private_directory(Path(xdg_runtime) / APP_NAME)
        if path is not None:
            _runtime_dir_cache = path
            return path

    _runtime_dir_cache = Path(tempfile.mkdtemp(prefix=f"{APP_NAME}-"))
    return _runtime_dir_cache


def ensure_directory(path: Path, mode: int = 0o700) -> Path:
    path.mkdir(parents=True, exist_ok=True, mode=mode)
    return path
