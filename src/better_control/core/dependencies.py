"""External command dependency checks."""

from __future__ import annotations

import shutil
from dataclasses import dataclass

from better_control.core.logger import LogLevel, Logger


@dataclass(frozen=True)
class Dependency:
    command: str
    name: str
    install_hint: str


DEPENDENCIES = (
    Dependency(
        "powerprofilesctl",
        "Power Profiles Control",
        "install power-profiles-daemon",
    ),
    Dependency("nmcli", "NetworkManager CLI", "install NetworkManager"),
    Dependency("bluetoothctl", "Bluetooth Control", "install bluez and bluez-utils"),
    Dependency("pactl", "PulseAudio/PipeWire control", "install pulseaudio-utils or pipewire-pulse"),
    Dependency("brightnessctl", "Brightness control", "install brightnessctl"),
    Dependency("gammastep", "Blue light filter", "install gammastep"),
    Dependency("upower", "Battery information", "install upower"),
)


def missing_dependencies() -> list[Dependency]:
    return [dependency for dependency in DEPENDENCIES if shutil.which(dependency.command) is None]


def check_all_dependencies(logger: Logger) -> bool:
    missing = missing_dependencies()
    for dependency in missing:
        logger.log(
            LogLevel.Warn,
            f"{dependency.name} is not installed ({dependency.command}); {dependency.install_hint}",
        )
    return not missing
