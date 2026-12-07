"""Battery and power-profile queries backed by UPower and power-profiles-daemon."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from better_control.core.logger import LogLevel, Logger

_UPOWER_KEYS = {
    "vendor": "Manufacturer",
    "model": "Model",
    "state": "State",
    "warning-level": "Warning Level",
    "energy": "Energy",
    "energy-empty": "Energy Empty",
    "energy-full": "Energy Full",
    "energy-full-design": "Energy Full Design",
    "energy-rate": "Energy Rate",
    "voltage": "Voltage",
    "time to empty": "Time to Empty",
    "time to full": "Time to Full",
    "percentage": "Charge",
    "capacity": "Capacity",
    "technology": "Technology",
}


@dataclass(frozen=True)
class Battery:
    path: str
    fields: dict[str, str] = field(default_factory=dict)

    @property
    def device_id(self) -> str:
        return Path(self.path).name

    @property
    def percentage(self) -> int:
        value = self.fields.get("Charge", "")
        try:
            return int(value.split("%", 1)[0])
        except (ValueError, IndexError):
            return 0

    @property
    def state(self) -> str:
        return self.fields.get("State", "Unknown")

    @property
    def title(self) -> str:
        return self.fields.get("Model") or f"Battery {self.device_id}"


def parse_upower_output(output: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key, value = key.strip(), value.strip()
        if not value:
            continue
        fields[_UPOWER_KEYS.get(key, key.capitalize())] = value
    return fields


def _run(argv: list[str], logger: Logger) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(argv, capture_output=True, text=True, check=False)
    except OSError as error:
        logger.log(LogLevel.Debug, f"Could not run {' '.join(argv)}: {error}")
        return None


def list_battery_devices(logger: Logger) -> list[str]:
    result = _run(["upower", "-e"], logger)
    if result is None or result.returncode != 0:
        return []
    return [line for line in result.stdout.splitlines() if "battery" in line.lower()]


def read_battery(path: str, logger: Logger) -> Battery | None:
    result = _run(["upower", "-i", path], logger)
    if result is None or result.returncode != 0:
        return None
    return Battery(path=path, fields=parse_upower_output(result.stdout))


def read_batteries(logger: Logger) -> list[Battery]:
    batteries = []
    for path in list_battery_devices(logger):
        battery = read_battery(path, logger)
        if battery is not None:
            batteries.append(battery)
    return batteries


def battery_supported(logger: Logger) -> bool:
    return bool(list_battery_devices(logger))


def current_power_profile(logger: Logger) -> str | None:
    result = _run(["powerprofilesctl", "get"], logger)
    if result is None or result.returncode != 0:
        return None
    profile = result.stdout.strip()
    return profile or None


def set_power_profile(profile: str, logger: Logger) -> bool:
    result = _run(["powerprofilesctl", "set", profile], logger)
    if result is None or result.returncode != 0:
        return False
    return True
