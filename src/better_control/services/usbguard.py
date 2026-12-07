"""USBGuard queries and privileged operations."""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from better_control.core.logger import LogLevel, Logger

_NAME_PATTERN = re.compile(r'name "([^"]*)"')
_SERIAL_PATTERN = re.compile(r'serial "([^"]*)"')

EMPTY_POLICY_HELP = (
    "No USBGuard policy rules found.\n\n"
    "Generate a policy for the currently connected devices:\n\n"
    "sudo usbguard generate-policy > rules.conf\n"
    "sudo cp rules.conf /etc/usbguard/rules.conf\n"
    "sudo systemctl restart usbguard"
)


@dataclass(frozen=True)
class USBDevice:
    id: str
    status: str
    info: str

    @property
    def name(self) -> str:
        match = _NAME_PATTERN.search(self.info)
        if match and match.group(1).strip():
            return match.group(1).strip()
        return self.id

    @property
    def serial(self) -> str | None:
        match = _SERIAL_PATTERN.search(self.info)
        return match.group(1).strip() if match else None


def installed() -> bool:
    return shutil.which("usbguard") is not None


def _run(
    argv: list[str],
    logger: Logger,
    *,
    check: bool = True,
    timeout: float | None = None,
) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            argv,
            capture_output=True,
            text=True,
            check=check,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError) as error:
        logger.log(LogLevel.Error, f"USBGuard command failed: {error}")
        return None


class USBGuardError(RuntimeError):
    """Raised when USBGuard cannot complete a query."""


def _error_text(result: subprocess.CompletedProcess[str]) -> str:
    return (result.stderr or result.stdout or "").strip() or f"exit status {result.returncode}"


def parse_devices(output: str) -> list[USBDevice]:
    devices = []
    for line in output.splitlines():
        line = line.strip()
        if not line or ":" not in line:
            continue
        device_id, rest = line.split(":", 1)
        fields = rest.strip().split(None, 1)
        if not fields:
            continue
        status = fields[0]
        info = fields[1] if len(fields) > 1 else ""
        devices.append(USBDevice(device_id.strip(), status, info))
    return devices


def list_devices(logger: Logger) -> list[USBDevice]:
    result = _run(["usbguard", "list-devices"], logger, check=False, timeout=5)
    if result is None:
        raise USBGuardError("Could not run usbguard")
    if result.returncode != 0:
        raise USBGuardError(_error_text(result))
    return parse_devices(result.stdout)


def list_rules(logger: Logger) -> str:
    result = _run(["usbguard", "list-rules"], logger, check=False, timeout=5)
    if result is None:
        raise USBGuardError("Could not run usbguard")
    if result.returncode != 0:
        raise USBGuardError(_error_text(result))
    return result.stdout.strip()


def policy_text(logger: Logger) -> str:
    try:
        return list_rules(logger) or EMPTY_POLICY_HELP
    except USBGuardError as error:
        logger.log(LogLevel.Error, f"Could not read USBGuard policy: {error}")
        raise


def service_active(logger: Logger) -> bool:
    if shutil.which("systemctl"):
        result = _run(["systemctl", "is-active", "usbguard"], logger, check=False)
        return result is not None and result.stdout.strip() == "active"
    if shutil.which("rc-service"):
        result = _run(["rc-service", "usbguard", "status"], logger, check=False)
        return result is not None and result.returncode == 0
    return False


def _privileged(argv: list[str], logger: Logger) -> bool:
    result = _run(["pkexec", *argv], logger, check=False)
    if result is None:
        return False
    if result.returncode != 0:
        message = (result.stderr or result.stdout).strip()
        logger.log(
            LogLevel.Error,
            f"Privileged USBGuard operation failed: {message or result.returncode}",
        )
        return False
    return True


def allow_device(device_id: str, logger: Logger, permanent: bool = False) -> bool:
    argv = ["usbguard", "allow-device"]
    if permanent:
        argv.append("-p")
    argv.append(device_id)
    result = _run(argv, logger)
    return result is not None and result.returncode == 0


def block_device(device_id: str, logger: Logger, permanent: bool = True) -> bool:
    argv = ["usbguard", "block-device"]
    if permanent:
        argv.append("-p")
    argv.append(device_id)
    result = _run(argv, logger)
    return result is not None and result.returncode == 0


def set_service_running(running: bool, logger: Logger) -> bool:
    action = "start" if running else "stop"
    if shutil.which("systemctl"):
        return _privileged(["systemctl", action, "usbguard"], logger)
    if shutil.which("rc-service"):
        return _privileged(["rc-service", "usbguard", action], logger)
    logger.log(LogLevel.Error, "No supported service manager found for USBGuard")
    return False


def permissions_script() -> Path | None:
    candidates = (
        Path(__file__).resolve().parent.parent / "data" / "usbguard_permissions.sh",
        Path("/usr/share/better-control/better_control/data/usbguard_permissions.sh"),
        Path("/usr/local/share/better-control/better_control/data/usbguard_permissions.sh"),
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def grant_permissions(logger: Logger) -> bool:
    script = permissions_script()
    if script is None:
        logger.log(LogLevel.Error, "USBGuard permission script is missing")
        return False
    return _privileged(["/bin/sh", str(script)], logger)
