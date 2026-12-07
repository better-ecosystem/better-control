"""Application entry point and GTK lifecycle."""

from __future__ import annotations

import locale
import os
import signal
import sys
import threading

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")

from gi.repository import GLib, Gtk  # type: ignore

try:
    from setproctitle import setproctitle  # type: ignore
except ImportError:
    def setproctitle(_name: str) -> None:
        """setproctitle is optional when running from a source checkout."""

from better_control.config.paths import runtime_dir
from better_control.config.settings import ensure_config_dir, load_settings, save_settings
from better_control.core.cli import Options, parse_args
from better_control.core.dependencies import check_all_dependencies
from better_control.core.logger import LogLevel, Logger
from better_control.core.translations import English, get_translations
from better_control.services.bluetooth import restore_last_sink
from better_control.services.hyprland import set_better_control_floating_rule as set_hyprland_rule
from better_control.services.swaywm import set_better_control_floating_rule as set_sway_rule
from better_control.ui.main_window import BetterControl

LANGUAGES = ("en", "es", "pt", "fr", "id", "it", "tr", "de", "ru")


def _system_language() -> str:
    try:
        language = locale.getlocale()[0] or ""
    except ValueError:
        language = ""
    language = language or os.environ.get("LANG", "")
    code = language.split(".", 1)[0].split("_", 1)[0].lower()
    return code if code in LANGUAGES else "en"


def _resolve_language(options: Options, settings: dict, logger: Logger) -> str:
    if options.language is not None:
        language = options.language
        if language not in LANGUAGES:
            logger.log(LogLevel.Warn, f"Invalid language '{language}', falling back to English")
            language = "en"
        settings["language"] = language
        save_settings(settings, logger)
        return language

    language = settings.get("language", "default")
    if language == "default":
        return _system_language()
    if language not in LANGUAGES:
        logger.log(LogLevel.Warn, f"Invalid language '{language}', falling back to English")
        language = "en"
        settings["language"] = language
        save_settings(settings, logger)
    return language


def _translations(options: Options, settings: dict, logger: Logger) -> English:
    language = _resolve_language(options, settings, logger)
    return get_translations(logger, language)


def _set_floating_rule(logger: Logger) -> None:
    desktop = " ".join(
        filter(None, (os.environ.get("XDG_CURRENT_DESKTOP", ""), os.environ.get("SWAYSOCK", "")))
    ).lower()
    try:
        if "hyprland" in desktop:
            set_hyprland_rule(logger)
        elif "sway" in desktop:
            set_sway_rule(logger)
    except Exception as error:  # noqa: BLE001 - compositor integration is best effort
        logger.log(LogLevel.Warn, f"Could not set window rule: {error}")


def _restore_audio(logger: Logger) -> None:
    try:
        restore_last_sink(logger)
    except Exception as error:  # noqa: BLE001 - startup audio restore is optional
        logger.log(LogLevel.Warn, f"Could not restore audio sink: {error}")


def _handle_signal(signum, frame) -> None:
    GLib.idle_add(Gtk.main_quit)


def main(argv: list[str] | None = None) -> int:
    options = parse_args(argv)

    if not Gtk.init_check()[0]:
        sys.stderr.write("Failed to initialize GTK\n")
        return 1

    logger = Logger(options)
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    try:
        ensure_config_dir(logger)
        runtime_dir()
        settings = load_settings(logger)
        text = _translations(options, settings, logger)

        if not options.force:
            check_all_dependencies(logger)

        window = BetterControl(text, options, logger, settings)
        window.set_default_size(*options.size)
        window.connect("destroy", Gtk.main_quit)
        window.show_all()

        setproctitle("better-control")
        threading.Thread(target=_set_floating_rule, args=(logger,), daemon=True).start()
        threading.Thread(target=_restore_audio, args=(logger,), daemon=True).start()

        Gtk.main()
        return 0
    except KeyboardInterrupt:
        logger.log(LogLevel.Info, "Interrupted")
        return 0
    except Exception as error:  # noqa: BLE001 - report fatal startup errors
        logger.log(LogLevel.Error, f"Fatal error: {error}")
        import traceback

        traceback.print_exc()
        return 1
    finally:
        logger.close()


def initialize_and_start() -> None:
    raise SystemExit(main())


if __name__ == "__main__":
    raise SystemExit(main())
