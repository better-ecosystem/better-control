"""Terminal capability helpers."""

from __future__ import annotations

import subprocess
import sys

_cached: bool | None = None


def term_support_color() -> bool:
    """Return whether the current terminal advertises 256-color support."""
    global _cached
    if _cached is not None:
        return _cached
    if not sys.stdout.isatty():
        _cached = False
        return False
    try:
        result = subprocess.run(
            ["tput", "colors"],
            capture_output=True,
            text=True,
            check=False,
            timeout=1,
        )
        _cached = result.stdout.strip() == "256"
    except (OSError, subprocess.SubprocessError):
        _cached = False
    return _cached
