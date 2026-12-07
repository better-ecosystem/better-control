"""Desktop session detection."""

from __future__ import annotations

import os


def get_current_session() -> str | None:
    """Return the compositor name used by the current desktop, if known."""
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    if "hyprland" in desktop:
        return "Hyprland"
    if "sway" in desktop:
        return "sway"
    return None
