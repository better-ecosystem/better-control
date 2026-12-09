"""Persistence for hidden and permanently allowed USB devices."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path

from better_control.config.paths import config_dir, ensure_directory
from better_control.core.logger import LogLevel, Logger

HIDDEN_DEVICES_FILE = config_dir() / "hidden_devices.json"


class DeviceStorage:
    def __init__(self, storage_file: Path, logger: Logger) -> None:
        self.storage_file = storage_file
        self.logger = logger
        self.devices: set[str] = set()
        self._lock = threading.RLock()
        self._ensure_config_dir()
        self.load()

    def _ensure_config_dir(self) -> None:
        try:
            ensure_directory(self.storage_file.parent)
        except OSError as error:
            self.logger.log(LogLevel.Error, f"Could not create config directory: {error}")

    def load(self) -> bool:
        try:
            if not self.storage_file.exists():
                return False
            with self.storage_file.open(encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, list):
                with self._lock:
                    self.devices = {str(item) for item in data}
                return True
            self.logger.log(LogLevel.Warn, f"Invalid device file: {self.storage_file}")
            return False
        except (OSError, ValueError, json.JSONDecodeError) as error:
            self.logger.log(LogLevel.Error, f"Could not load devices: {error}")
            return False

    def save(self) -> bool:
        temp_path: Path | None = None
        with self._lock:
            try:
                ensure_directory(self.storage_file.parent)
                file_descriptor, raw_path = tempfile.mkstemp(
                    prefix=".devices-", dir=self.storage_file.parent
                )
                temp_path = Path(raw_path)
                with os.fdopen(file_descriptor, "w", encoding="utf-8") as handle:
                    json.dump(sorted(self.devices), handle)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temp_path, self.storage_file)
                temp_path = None
                return True
            except (OSError, ValueError, TypeError) as error:
                self.logger.log(LogLevel.Error, f"Could not save devices: {error}")
                return False
            finally:
                if temp_path is not None:
                    try:
                        temp_path.unlink()
                    except OSError:
                        pass

    def add(self, device_id: str) -> bool:
        with self._lock:
            if device_id in self.devices:
                return True
            self.devices.add(device_id)
            if self.save():
                return True
            self.devices.discard(device_id)
            return False

    def remove(self, device_id: str) -> bool:
        with self._lock:
            if device_id not in self.devices:
                return True
            self.devices.discard(device_id)
            if self.save():
                return True
            self.devices.add(device_id)
            return False

    def contains(self, device_id: str) -> bool:
        with self._lock:
            return device_id in self.devices

    def __iter__(self):
        with self._lock:
            return iter(sorted(self.devices))


class HiddenDevices(DeviceStorage):
    def __init__(self, logger: Logger) -> None:
        super().__init__(HIDDEN_DEVICES_FILE, logger)
