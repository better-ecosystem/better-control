"""Read tab requests written by external launchers such as waybar."""

from __future__ import annotations

from pathlib import Path

from better_control.config.paths import runtime_dir
from better_control.core.cli import read_tab_request


def tab_request_file() -> Path:
    return runtime_dir() / "tab.txt"


def read_tab_from_file() -> str | None:
    return read_tab_request(tab_request_file())
