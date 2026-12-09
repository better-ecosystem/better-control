"""Application logging with optional file output and redaction."""

from __future__ import annotations

import datetime
import re
import sys
import threading
from enum import Enum

from better_control.config.paths import cache_dir
from better_control.core.cli import Options
from better_control.core.terminal import term_support_color


class LogLevel(Enum):
    Debug = 3
    Info = 2
    Warn = 1
    Error = 0


_COLORS = {
    LogLevel.Info: "\x1b[1;37m[\x1b[1;32mINFO\x1b[1;37m]:\x1b[0;0;0m",
    LogLevel.Error: "\x1b[1;37m[\x1b[1;31mERROR\x1b[1;37m]:\x1b[0;0;0m",
    LogLevel.Debug: "\x1b[1;37m[\x1b[1;36mDEBUG\x1b[1;37m]:\x1b[0;0;0m",
    LogLevel.Warn: "\x1b[1;37m[\x1b[1;33mWARNING\x1b[1;37m]:\x1b[0;0;0m",
}

_LABELS = {
    LogLevel.Info: "[INFO]:",
    LogLevel.Error: "[ERROR]:",
    LogLevel.Debug: "[DEBUG]:",
    LogLevel.Warn: "[WARNING]:",
}

# Numeric --log values are verbosity levels: 0 prints everything and 3 only
# prints errors.
_LOG_VERBOSITY_THRESHOLD = {
    LogLevel.Debug: 1,
    LogLevel.Info: 2,
    LogLevel.Warn: 3,
}

_REDACTION_PATTERNS = [
    (r"(Connecting to WiFi network: )([^\s]+)", r"\1[REDACTED-WIFI]"),
    (r"(Connected to )([^\s]+)( using saved connection)", r"\1[REDACTED-WIFI]\3"),
    (r"(Current active output sink: )(.*)", r"\1[REDACTED-DEVICE]"),
    (r"(Current active input source: )(.*)", r"\1[REDACTED-DEVICE]"),
    (r"(Adding output sink: )([^(]+)(\(.*\))", r"\1[REDACTED-DEVICE-ID] \3"),
    (r"(Adding input source: )([^(]+)(\(.*\))", r"\1[REDACTED-DEVICE-ID] \3"),
    (r'(application\.process\.user = ")[^"]+(")', r"\1[REDACTED-USER]\2"),
    (r'(application\.process\.host = ")[^"]+(")', r"\1[REDACTED-HOSTNAME]\2"),
    (r'(application\.process\.machine_id = ")[^"]+(")', r"\1[REDACTED-MACHINE-ID]\2"),
    (r"(Connecting to )([A-Z][a-z]+ [A-Z][a-z]+)(\.\.\.)", r"\1[REDACTED-NAME]\3"),
    (r"(password=)[^\s,;'\"]+", r"\1[REDACTED-PASSWORD]"),
    (r'(password="?)[^"\']+("?)', r"\1[REDACTED-PASSWORD]\2"),
    (r'(psk="?)[^"\']+("?)', r"\1[REDACTED-PASSWORD]\2"),
    (r'(media\.name = ")[^"]+(")', r"\1[REDACTED-MEDIA]\2"),
    (r"(token=)[^\s]+", r"\1[REDACTED-TOKEN]"),
    (r"(auth[-_]?token=)[^\s]+", r"\1[REDACTED-TOKEN]"),
]


def emergency_log(message: str, stack: str = "") -> None:
    """Write a crash report without relying on the normal logger."""
    try:
        directory = cache_dir() / "crashes"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"crash_{datetime.datetime.now():%Y%m%d_%H%M%S}.log"
        path.write_text(
            f"CRASH: {message}\nPython: {sys.version}\nStack:\n{stack}\n",
            encoding="utf-8",
        )
    except OSError:
        pass


class Logger:
    def __init__(self, options: Options) -> None:
        self.should_redact = options.redact
        self.should_log = options.log is not None
        self.log_level = 3
        self.log_file = None
        self.last_log_msg = ""
        self.color = term_support_color()
        self._lock = threading.Lock()

        if options.log:
            if options.log.isdigit():
                level = int(options.log)
                if 0 <= level <= 3:
                    self.log_level = level
                else:
                    self.log(LogLevel.Error, "Invalid log level provided")
            else:
                try:
                    self.log_file = open(options.log, "a", encoding="utf-8")
                except OSError as error:
                    self.log(LogLevel.Error, f"Could not open log file: {error}")

    def close(self) -> None:
        with self._lock:
            if self.log_file is not None:
                self.log_file.close()
                self.log_file = None

    def flush(self) -> None:
        with self._lock:
            if self.log_file is not None:
                self.log_file.flush()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass

    def _redact(self, message: str) -> str:
        if not self.should_redact:
            return message
        for pattern, replacement in _REDACTION_PATTERNS:
            message = re.sub(pattern, replacement, message, flags=re.IGNORECASE)
        return message

    def _write(self, text: str, stream) -> None:
        with self._lock:
            print(text, file=stream, flush=True)

    def log(self, log_level: LogLevel, message: str) -> None:
        # Drop messages as early as possible: formatting every debug line is
        # pointless when no log output is enabled (the default).
        if log_level is not LogLevel.Error:
            if not self.should_log:
                return
            if (
                self.log_file is None
                and self.log_level >= _LOG_VERBOSITY_THRESHOLD[log_level]
            ):
                return

        message = self._redact(str(message))
        now = datetime.datetime.now()
        timestamp = f"{now:%H:%M:%S}.{now.microsecond // 1000:03d}"
        plain = f"{timestamp} {_LABELS[log_level]} {message}"
        self.last_log_msg = plain

        if self.log_file is not None:
            # Keep escape codes out of log files; only the echoed terminal
            # output should be colored.
            with self._lock:
                self.log_file.write(plain + "\n")
                self.log_file.flush()
            label = _COLORS[log_level] if self.color else _LABELS[log_level]
            self._write(f"{timestamp} {label} {message}", sys.stderr)
            return

        if self.color:
            formatted = f"{timestamp} {_COLORS[log_level]} {message}"
        else:
            formatted = plain
        self._write(formatted, sys.stdout)

    def get_last_log_msg(self) -> str:
        return self.last_log_msg
