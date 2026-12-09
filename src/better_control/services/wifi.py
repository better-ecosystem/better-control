#!/usr/bin/env python3
"""NetworkManager (nmcli) helpers for the Wi-Fi tab."""

from __future__ import annotations

import io
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from better_control.core.logger import LogLevel, Logger

_QR_SPECIAL = set('\\;,:"')


def _split_terse(line: str) -> list[str]:
    """Split nmcli terse output on unescaped colons."""
    fields: list[str] = []
    buffer: list[str] = []
    escaped = False
    for character in line:
        if escaped:
            buffer.append(character)
            escaped = False
        elif character == "\\":
            escaped = True
        elif character == ":":
            fields.append("".join(buffer))
            buffer = []
        else:
            buffer.append(character)
    if escaped:
        buffer.append("\\")
    fields.append("".join(buffer))
    return fields


def _run(
    argv: list[str], logger: Logger, *, timeout: float = 30
) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as error:
        logger.log(LogLevel.Error, f"NetworkManager command failed: {error}")
        return None


def get_wifi_status(logger: Logger) -> bool:
    result = _run(["nmcli", "radio", "wifi"], logger)
    return result is not None and result.stdout.strip().lower() == "enabled"


def set_wifi_power(enabled: bool, logger: Logger) -> bool:
    result = _run(
        ["nmcli", "radio", "wifi", "on" if enabled else "off"],
        logger,
    )
    return result is not None and result.returncode == 0


def _wifi_interfaces(logger: Logger) -> list[str]:
    result = _run(["nmcli", "-t", "-f", "DEVICE,TYPE", "device"], logger)
    if result is None:
        return []
    interfaces = []
    for line in result.stdout.splitlines():
        fields = _split_terse(line)
        if len(fields) >= 2 and fields[1] == "wifi":
            interfaces.append(fields[0])
    return interfaces


def wifi_supported() -> bool:
    try:
        result = subprocess.run(
            ["nmcli", "-t", "-f", "DEVICE,TYPE", "device"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return any(
        len(fields := _split_terse(line)) >= 2 and fields[1] == "wifi"
        for line in result.stdout.splitlines()
    )


def get_wifi_networks(logger: Logger) -> list[dict[str, Any]]:
    if not _wifi_interfaces(logger):
        logger.log(LogLevel.Warn, "Wi-Fi is not supported on this machine")
        return []

    result = _run(
        [
            "nmcli",
            "-t",
            "-f",
            "IN-USE,SSID,SIGNAL,SECURITY",
            "device",
            "wifi",
            "list",
        ],
        logger,
    )
    if result is None or result.returncode != 0:
        return []

    networks: dict[str, dict[str, Any]] = {}
    for line in result.stdout.splitlines():
        fields = _split_terse(line)
        if len(fields) < 4:
            continue
        ssid = fields[1].strip()
        if not ssid:
            continue
        try:
            signal = int(fields[2].strip() or 0)
        except ValueError:
            signal = 0
        network = {
            "in_use": fields[0].strip() == "*",
            "ssid": ssid,
            "signal": signal,
            "security": fields[3].strip() or "none",
        }
        existing = networks.get(ssid)
        if existing is None or network["in_use"] or signal > int(existing["signal"] or 0):
            networks[ssid] = network

    return sorted(
        networks.values(),
        key=lambda item: (not item["in_use"], -int(item["signal"] or 0), item["ssid"].lower()),
    )


def get_connection_info(ssid: str, logger: Logger) -> dict[str, str]:
    result = _run(
        ["nmcli", "-t", "--show-secrets", "connection", "show", ssid],
        logger,
    )
    if result is None or result.returncode != 0:
        logger.log(LogLevel.Debug, f"Could not read connection details for {ssid}")
        return {}

    info: dict[str, str] = {}
    for line in result.stdout.splitlines():
        fields = _split_terse(line)
        if len(fields) >= 2:
            info[fields[0].strip()] = ":".join(fields[1:]).strip()
    info["password"] = info.get("802-11-wireless-security.psk", "")
    return info


def get_network_details(logger: Logger) -> dict[str, str]:
    details = {"ip_address": "N/A", "dns": "N/A", "gateway": "N/A"}
    result = _run(
        ["nmcli", "-t", "-f", "NAME,DEVICE,STATE", "connection", "show", "--active"],
        logger,
    )
    if result is None:
        return details

    device_name = None
    for line in result.stdout.splitlines():
        fields = _split_terse(line)
        if len(fields) >= 3 and fields[2] == "activated":
            device_name = fields[1]
            break

    if not device_name:
        return details

    result = _run(
        ["nmcli", "-t", "-f", "IP4.ADDRESS,IP4.DNS,IP4.GATEWAY", "device", "show", device_name],
        logger,
    )
    if result is None:
        return details

    dns_servers = []
    for line in result.stdout.splitlines():
        fields = _split_terse(line)
        if len(fields) < 2:
            continue
        key, value = fields[0], fields[1]
        if key.startswith("IP4.ADDRESS"):
            details["ip_address"] = value.split("/", 1)[0]
        elif key.startswith("IP4.DNS"):
            dns_servers.append(value)
        elif key.startswith("IP4.GATEWAY"):
            details["gateway"] = value

    if dns_servers:
        details["dns"] = ", ".join(dns_servers)
    return details


def _connection_exists(connection_name: str, logger: Logger) -> bool:
    result = _run(["nmcli", "-t", "-f", "NAME", "connection", "show"], logger)
    if result is None or result.returncode != 0:
        return False
    return any(
        _split_terse(line)[0] == connection_name
        for line in result.stdout.splitlines()
        if line.strip()
    )


def _active_connection_names(logger: Logger) -> set[str] | None:
    result = _run(
        ["nmcli", "-t", "-f", "NAME", "connection", "show", "--active"], logger
    )
    if result is None or result.returncode != 0:
        return None
    return {
        _split_terse(line)[0]
        for line in result.stdout.splitlines()
        if line.strip()
    }


def _temporary_cleanup(connection_name: str, logger: Logger) -> None:
    def remove() -> None:
        # Never delete a connection while it is carrying traffic: nmcli
        # deactivates the device when an active profile is deleted, which
        # would drop the network a couple of seconds after connecting.
        for delay in (2, 5, 5, 5, 5, 5):
            time.sleep(delay)
            active_names = _active_connection_names(logger)
            if active_names is None:
                logger.log(
                    LogLevel.Debug,
                    f"Could not verify whether {connection_name} is active; leaving it in place",
                )
                return
            if connection_name in active_names:
                continue
            result = _run(["nmcli", "connection", "delete", connection_name], logger)
            if result is not None and result.returncode == 0:
                logger.log(LogLevel.Debug, f"Removed temporary connection {connection_name}")
            return
        logger.log(
            LogLevel.Debug,
            f"Temporary connection {connection_name} is still active; leaving it in place",
        )

    threading.Thread(target=remove, daemon=True).start()


def _activate(connection_name: str, ssid: str, remember: bool, logger: Logger) -> bool:
    if not remember:
        # Even if cleanup has to give up while the connection is active, the
        # profile should not auto-connect on the next boot.
        _run(
            ["nmcli", "connection", "modify", connection_name, "connection.autoconnect", "no"],
            logger,
        )

    result = _run(["nmcli", "connection", "up", connection_name], logger)
    if result is None or result.returncode != 0:
        error = (result.stderr if result is not None else "").strip()
        logger.log(LogLevel.Error, f"Could not activate connection for {ssid}: {error}")
        return False

    if not remember:
        _temporary_cleanup(connection_name, logger)
    logger.log(LogLevel.Info, f"Connected to {ssid}")
    return True


def _connect_with_password(
    ssid: str, password: str, remember: bool, logger: Logger
) -> bool:
    connection_name = ssid if remember else f"{ssid} (temporary)"
    existed = _connection_exists(connection_name, logger)

    if existed:
        # Update the stored secret in place instead of deleting a working
        # profile before trying the new password.
        result = _run(
            [
                "nmcli",
                "connection",
                "modify",
                connection_name,
                "wifi.ssid",
                ssid,
                "wifi-sec.key-mgmt",
                "wpa-psk",
                "wifi-sec.psk",
                password,
            ],
            logger,
        )
    else:
        result = _run(
            [
                "nmcli",
                "connection",
                "add",
                "con-name",
                connection_name,
                "type",
                "wifi",
                "ssid",
                ssid,
                "wifi-sec.key-mgmt",
                "wpa-psk",
                "wifi-sec.psk",
                password,
            ],
            logger,
        )

    if result is not None and result.returncode == 0:
        if _activate(connection_name, ssid, remember, logger):
            return True
        if not existed:
            _run(["nmcli", "connection", "delete", connection_name], logger)
    else:
        error = (result.stderr if result is not None else "").strip()
        logger.log(LogLevel.Debug, f"Could not create connection profile: {error}")

    result = _run(["nmcli", "device", "wifi", "connect", ssid, "password", password], logger)
    if result is not None and result.returncode == 0:
        logger.log(LogLevel.Info, f"Connected to {ssid} using direct connection")
        return True
    logger.log(
        LogLevel.Error,
        f"Could not connect to {ssid}: "
        f"{(result.stderr if result is not None else '').strip()}",
    )
    return False


def _connect_saved(ssid: str, logger: Logger) -> bool:
    result = _run(["nmcli", "connection", "up", ssid], logger)
    if result is not None and result.returncode == 0:
        logger.log(LogLevel.Info, f"Connected to {ssid} using saved connection")
        return True

    stderr = result.stderr if result is not None else ""
    if "Secrets were required" in stderr:
        return False

    result = _run(["nmcli", "device", "wifi", "connect", ssid], logger)
    if result is not None and result.returncode == 0:
        logger.log(LogLevel.Info, f"Connected to {ssid} using direct connection")
        return True

    logger.log(
        LogLevel.Error,
        f"Could not connect to {ssid}: "
        f"{(result.stderr if result is not None else '').strip()}",
    )
    return False


def connect_network(
    ssid: str,
    logger: Logger,
    password: str = "",
    remember: bool = True,
) -> bool:
    if password:
        return _connect_with_password(ssid, password, remember, logger)
    return _connect_saved(ssid, logger)


def disconnect_network(ssid: str, logger: Logger) -> bool:
    result = _run(["nmcli", "connection", "down", ssid], logger)
    return result is not None and result.returncode == 0


def forget_network(ssid: str, logger: Logger) -> bool:
    result = _run(["nmcli", "connection", "delete", ssid], logger)
    return result is not None and result.returncode == 0


def get_public_ip(logger: Logger, timeout: float = 3) -> str:
    request = urllib.request.Request(
        "https://ifconfig.me/ip",
        headers={"User-Agent": "better-control"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            value = response.read().decode("utf-8").strip()
        return value or "N/A"
    except (OSError, ValueError, urllib.error.URLError) as error:
        logger.log(LogLevel.Debug, f"Could not fetch public IP: {error}")
        return "N/A"


def get_network_speed(logger: Logger) -> dict[str, Any]:
    result = _run(["nmcli", "-t", "-f", "DEVICE,TYPE", "device"], logger)
    if result is None:
        return {"rx_bytes": 0, "tx_bytes": 0, "wifi_supported": False}

    wifi_interfaces = []
    ethernet_interfaces = []
    for line in result.stdout.splitlines():
        fields = _split_terse(line)
        if len(fields) < 2:
            continue
        if fields[1] == "wifi":
            wifi_interfaces.append(fields[0])
        elif fields[1] == "ethernet":
            ethernet_interfaces.append(fields[0])

    def is_up(interface: str) -> bool:
        try:
            return (Path("/sys/class/net") / interface / "operstate").read_text().strip() == "up"
        except OSError:
            return False

    interface = next((item for item in wifi_interfaces if is_up(item)), None)
    if interface is None:
        interface = next((item for item in ethernet_interfaces if is_up(item)), None)
    if interface is None:
        return {"rx_bytes": 0, "tx_bytes": 0, "wifi_supported": False}

    try:
        base = Path("/sys/class/net") / interface / "statistics"
        rx_bytes = int((base / "rx_bytes").read_text().strip())
        tx_bytes = int((base / "tx_bytes").read_text().strip())
    except (OSError, ValueError) as error:
        logger.log(LogLevel.Error, f"Could not read network statistics: {error}")
        return {"rx_bytes": 0, "tx_bytes": 0, "wifi_supported": False}

    return {"rx_bytes": rx_bytes, "tx_bytes": tx_bytes, "wifi_supported": True}


def qrcode_install_instructions() -> str:
    return (
        "QR code generation requires python-qrcode and Pillow.\n\n"
        "Alpine: sudo apk add py3-qrcode py3-pillow\n"
        "Fedora: sudo dnf install python3-qrcode python3-pillow\n"
        "Debian/Ubuntu: sudo apt install python3-qrcode python3-pil\n"
        "Arch: sudo pacman -S python-qrcode python-pillow\n"
        "Void: sudo xbps-install python3-qrcode python3-Pillow\n\n"
        "After installing, restart Better Control."
    )


def _escape_qr_field(value: str) -> str:
    return "".join(f"\\{character}" if character in _QR_SPECIAL else character for character in value)


def generate_wifi_qrcode(
    ssid: str, password: str, security: str, logger: Logger
) -> bytes | None:
    """Render a Wi-Fi sharing QR code as PNG bytes.

    Keeping the image in memory avoids writing the network password to a
    world-readable temporary file.
    """
    try:
        import qrcode
        import qrcode.constants
    except ImportError:
        logger.log(LogLevel.Error, "python-qrcode is not installed")
        return None

    lowered = security.lower()
    if lowered in ("", "none", "--"):
        security_type = "nopass"
    elif "wep" in lowered:
        security_type = "WEP"
    else:
        security_type = "WPA"

    wifi_string = (
        f"WIFI:T:{security_type};S:{_escape_qr_field(ssid)};"
        f"P:{_escape_qr_field(password)};;"
    )
    try:
        code = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=6,
            border=2,
        )
        code.add_data(wifi_string)
        code.make(fit=True)
        image = code.make_image(fill_color="black", back_color="white")
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()
    except Exception as error:  # noqa: BLE001 - optional Pillow/qrcode failure
        logger.log(LogLevel.Error, f"Could not generate Wi-Fi QR code: {error}")
        return None
