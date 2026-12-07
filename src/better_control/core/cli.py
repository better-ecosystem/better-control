"""Command-line parsing for Better Control."""

from __future__ import annotations

import argparse
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence


TAB_ORDER = (
    "Volume",
    "Wi-Fi",
    "Autostart",
    "Bluetooth",
    "Battery",
    "Display",
    "Power",
    "USBGuard",
)


@dataclass(frozen=True)
class Options:
    force: bool = False
    minimal: bool = False
    size: tuple[int, int] = (900, 600)
    language: str | None = None
    log: str | None = None
    redact: bool = False
    tab: str | None = None


def _parse_size(value: str) -> tuple[int, int]:
    parts = value.lower().split("x", 1)
    if len(parts) != 2:
        raise argparse.ArgumentTypeError("expected WIDTHxHEIGHT")
    try:
        width, height = int(parts[0]), int(parts[1])
    except ValueError as error:
        raise argparse.ArgumentTypeError("width and height must be integers") from error
    if width <= 0 or height <= 0:
        raise argparse.ArgumentTypeError("width and height must be positive")
    return width, height


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="better-control",
        description="A sleek GTK-themed control panel for Linux.",
        epilog="https://github.com/better-ecosystem/better-control",
    )
    parser.add_argument("-f", "--force", action="store_true", help="skip dependency checks")
    parser.add_argument(
        "-s",
        "--size",
        type=_parse_size,
        default=(900, 600),
        metavar="WxH",
        help="window size, for example 900x600",
    )
    parser.add_argument("-L", "--lang", dest="language", metavar="LANG", help="UI language code")
    parser.add_argument(
        "-m",
        "--minimal",
        action="store_true",
        help="show only the selected tab and hide the tab bar",
    )
    parser.add_argument(
        "-l",
        "--log",
        metavar="LEVEL|FILE",
        help="log level (0-3) or a log file path",
    )
    parser.add_argument(
        "-r",
        "--redact",
        action="store_true",
        help="redact network names and device identifiers from logs",
    )

    tabs = parser.add_argument_group("tab selection")
    tabs.add_argument("-V", "--volume", "-v", dest="volume", action="store_true", help="open the volume tab")
    tabs.add_argument("-w", "--wifi", dest="wifi", action="store_true", help="open the Wi-Fi tab")
    tabs.add_argument("-a", "--autostart", dest="autostart", action="store_true", help="open the autostart tab")
    tabs.add_argument("-b", "--bluetooth", dest="bluetooth", action="store_true", help="open the bluetooth tab")
    tabs.add_argument("-B", "--battery", dest="battery", action="store_true", help="open the battery tab")
    tabs.add_argument("-d", "--display", dest="display", action="store_true", help="open the display tab")
    tabs.add_argument("-p", "--power", dest="power", action="store_true", help="open the power tab")
    tabs.add_argument("-u", "--usbguard", dest="usbguard", action="store_true", help="open the USBGuard tab")
    return parser


def _selected_tab(namespace: argparse.Namespace) -> str | None:
    for attribute in (
        "volume",
        "wifi",
        "autostart",
        "bluetooth",
        "battery",
        "display",
        "power",
        "usbguard",
    ):
        if getattr(namespace, attribute):
            return {
                "volume": "Volume",
                "wifi": "Wi-Fi",
                "autostart": "Autostart",
                "bluetooth": "Bluetooth",
                "battery": "Battery",
                "display": "Display",
                "power": "Power",
                "usbguard": "USBGuard",
            }[attribute]
    return None


def parse_args(argv: Sequence[str] | None = None) -> Options:
    namespace = build_parser().parse_args(argv)
    return Options(
        force=namespace.force,
        minimal=namespace.minimal,
        size=namespace.size,
        language=namespace.language,
        log=namespace.log,
        redact=namespace.redact,
        tab=_selected_tab(namespace),
    )


def parse_tab_request(text: str) -> str | None:
    """Parse the contents of the runtime tab-request file."""
    try:
        return parse_args(shlex.split(text)).tab
    except (ValueError, SystemExit):
        return None


def read_tab_request(path: Path) -> str | None:
    try:
        return parse_tab_request(path.read_text(encoding="utf-8"))
    except OSError:
        return None
