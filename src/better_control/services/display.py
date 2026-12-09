"""Display brightness and blue-light control."""

from __future__ import annotations

import subprocess

from better_control.core.logger import LogLevel, Logger


def get_brightness(logger: Logger) -> int:
    """Return the current brightness as a percentage."""
    # `brightnessctl -m` returns "device,class,current,percent,max" in a
    # single call, which is noticeably cheaper than two subprocesses and is
    # polled every second while the Display tab is visible.
    try:
        output = subprocess.check_output(
            ["brightnessctl", "-m"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        fields = output.split(",")
        if len(fields) >= 4 and fields[3].endswith("%"):
            return max(0, min(100, int(fields[3][:-1])))
    except (OSError, ValueError, subprocess.CalledProcessError):
        pass

    # Fallback for brightnessctl builds without --machine-readable output.
    try:
        current = int(subprocess.check_output(["brightnessctl", "g"], text=True).strip())
        maximum = int(subprocess.check_output(["brightnessctl", "m"], text=True).strip())
        if maximum <= 0:
            return 0
        return max(0, min(100, round(current / maximum * 100)))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        logger.log(LogLevel.Error, f"Could not read brightness: {error}")
        return 0


def set_brightness(percentage: int, logger: Logger) -> bool:
    """Set the brightness to a percentage between 0 and 100."""
    value = max(0, min(100, int(percentage)))
    try:
        subprocess.run(
            ["brightnessctl", "s", f"{value}%"],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    except (OSError, subprocess.CalledProcessError) as error:
        logger.log(LogLevel.Error, f"Could not set brightness: {error}")
        return False


def apply_blue_light(temperature: int, logger: Logger) -> bool:
    """Apply a colour temperature with a one-shot gammastep call.

    A one-shot call avoids leaving a daemon behind and avoids killing a
    gammastep instance the user may have configured themselves.
    """
    kelvin = max(2500, min(6500, int(temperature)))
    try:
        subprocess.run(
            ["gammastep", "-O", str(kelvin)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    except (OSError, subprocess.CalledProcessError) as error:
        logger.log(LogLevel.Error, f"Could not apply blue light filter: {error}")
        return False
