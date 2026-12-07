"""Wi-Fi tab styling."""

from __future__ import annotations

import gi  # type: ignore

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # type: ignore

_css = b"""
    .qr-button {
        background-color: transparent;
    }
    .qr_image_holder {
        border-radius: 12px;
    }
    .scan_label {
        font-size: 18px;
        font-weight: bold;
    }
    .ssid-box {
        background: @wm_button_unfocused_bg;
        border-radius: 6px;
        border-bottom-right-radius: 0;
        border-bottom-left-radius: 0;
        padding: 10px;
    }
    .dimmed-label {
        opacity: 0.5;
    }
    .secrity-box {
        background: @wm_button_unfocused_bg;
        border-radius: 6px;
        border-top-right-radius: 0;
        border-top-left-radius: 0;
        padding: 10px;
    }
"""


def load_wifi_css() -> None:
    provider = Gtk.CssProvider()
    provider.load_from_data(_css)
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(),
        provider,
        Gtk.STYLE_PROVIDER_PRIORITY_USER,
    )
