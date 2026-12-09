"""UI translations backed by GNU gettext catalogs.

English strings live in :class:`English` and are the source of truth for the
``txt.<key>`` attributes used by the UI. Translations live in
``locale/<language>/LC_MESSAGES/better_control.po`` and are compiled to
``.mo`` files with ``scripts/update_translations.py``.
"""

from __future__ import annotations

import gettext
import locale
import os
from pathlib import Path

from better_control.core.logger import Logger, LogLevel

DOMAIN = "better_control"
LOCALE_DIR = Path(__file__).resolve().parent.parent / "locale"
DEFAULT_LANGUAGE = "en"

# Language code -> native name. Keep this in sync with the catalogs under
# ``locale/``; the settings tab builds its language list from this mapping.
LANGUAGES: dict[str, str] = {
    "en": "English",
    "es": "Español",
    "pt": "Português",
    "fr": "Français",
    "id": "Bahasa Indonesia",
    "it": "Italiano",
    "tr": "Türkçe",
    "de": "Deutsch",
    "ru": "Русский",
}


class English:
    """English source strings, keyed by the names used as ``txt.<key>``."""

    def __init__(self):
        # confirmation dialogs
        self.power_confirm_title = "Confirm action"
        self.power_confirm_message = "Are you sure you want to {action}?"
        self.power_confirm_cancel = "Cancel"
        self.power_confirm_ok = "Confirm"

        # app description
        self.msg_desc = "A sleek GTK-themed control panel for Linux."

        # USB notifications
        self.usb_connected = "{device} connected."
        self.usb_disconnected = "{device} disconnected."
        self.permission_allowed = "USB permission granted"
        self.permission_blocked = "USB permission blocked"
        self.msg_app_url = "https://github.com/quantumvoid0/better-control"
        self.msg_usage = "Usage"

        # for args
        self.msg_args_help = "Prints this message"
        self.msg_args_autostart = "Starts with the autostart tab open"
        self.msg_args_battery = "Starts with the battery tab open"
        self.msg_args_bluetooth = "Starts with the bluetooth tab open"
        self.msg_args_display = "Starts with the display tab open"
        self.msg_args_force = "Makes the app force to have all dependencies installed"
        self.msg_args_power = "Starts with the power tab open"
        self.msg_args_volume = "Starts with the volume tab open"
        self.msg_args_volume_v = "Also starts with the volume tab open"
        self.msg_args_wifi = "Starts with the wifi tab open"

        self.msg_args_log = "The program will either log to a file if given a file path,\n or output to stdout based on the log level if given a value between 0, and 3."
        self.msg_args_redact = "Redact sensitive information from logs (network names, device IDs, etc.)"
        self.msg_args_size = "Sets a custom window size"

        # commonly used
        self.connect = "Connect"
        self.connected = "Connected"
        self.connecting = "Connecting..."
        self.disconnect = "Disconnect"
        self.disconnected = "Disconnected"
        self.disconnecting = "Disconnecting..."
        self.enable = "Enable"
        self.disable = "Disable"
        self.close = "Close"
        self.show = "Show"
        self.loading = "Loading..."
        self.loading_tabs = "Loading tabs..."

        # for tabs
        self.msg_tab_autostart = "Autostart"
        self.msg_tab_usbguard = "USBGuard"
        self.usbguard_title = "USB Device Control"
        self.refresh = "Refresh"
        self.allow = "Allow"
        self.block = "Block"
        self.allowed = "Allowed"
        self.blocked = "Blocked"
        self.rejected = "Rejected"
        self.policy = "View Policy"
        self.usbguard_error = "Error accessing USBGuard"
        self.usbguard_not_installed = "USBGuard not installed"
        self.usbguard_not_running = "USBGuard service not running"
        self.no_devices = "No USB devices connected"
        self.operation_failed = "Operation failed"
        self.policy_error = "Failed to load policy"
        self.permanent_allow = "Permanently Allow"
        self.permanent_allow_tooltip = "Permanently allow this device (adds to policy)"
        self.usbguard_active = "Active"
        self.usbguard_inactive = "Inactive"
        self.usbguard_refresh = "Refresh"
        self.usbguard_working = "Working…"
        self.usbguard_manage = "Manage Devices"
        self.usbguard_manage_title = "Manage Device Visibility"
        self.usbguard_manage_help = "Uncheck a device to hide it from the main list."
        self.usbguard_done = "Done"
        self.usbguard_policy_title = "USBGuard Policy"
        self.usbguard_close = "Close"
        self.usbguard_grant_permission = "Grant permission"
        self.usbguard_permission_granted = (
            "Permission granted. Log out and back in to apply the group change."
        )
        self.msg_tab_battery = "Battery"
        self.msg_tab_bluetooth = "Bluetooth"
        self.msg_tab_display = "Display"
        self.msg_tab_power = "Power"
        self.msg_tab_volume = "Volume"
        self.msg_tab_wifi = "Wi-Fi"

        # Autostart tab translations
        self.autostart_title = "Autostart Applications"
        self.autostart_session = "Session"
        self.autostart_show_system_apps = "Show system autostart applications"
        self.autostart_configured_applications = "Configured Applications"
        self.autostart_tooltip_rescan = "Rescan autostart apps"

        # Battery tab translations
        self.battery_title = "Battery Dashboard"
        self.battery_power_saving = "Power Saving"
        self.battery_balanced = "Balanced"
        self.battery_performance = "Performance"
        self.battery_batteries = "Batteries"
        self.battery_overview = "Overview"
        self.battery_details = "Details"
        self.battery_tooltip_refresh = "Refresh Battery Information"
        self.battery_no_batteries = "No battery detected"

        # Bluetooth tab translations
        self.bluetooth_title = "Bluetooth Devices"
        self.bluetooth_scan_devices = "Scan for Devices"
        self.bluetooth_scanning = "Scanning..."
        self.bluetooth_power = "Bluetooth"
        self.bluetooth_available_devices = "Available Devices"
        self.bluetooth_tooltip_refresh = "Scan for Devices"
        self.bluetooth_connect_failed = "Failed to connect to device"
        self.bluetooth_disconnect_failed = "Failed to disconnect from device"
        self.bluetooth_try_again = "Please try again later."

        # Bluetooth forget button translations
        self.bluetooth_forget_failed = "Failed to forget device"
        self.forget = "Forget"
        self.forget_in_progress = "Forgetting..."

        # Display tab translations
        self.display_title = "Display Settings"
        self.display_brightness = "Screen Brightness"
        self.display_blue_light = "Blue Light"
        self.display_orientation = "Orientation"
        self.display_default = "Default"
        self.display_left = "Left"
        self.display_right = "Right"
        self.display_inverted = "Inverted"

        self.display_rotation = "Rotation Options"
        self.display_simple_rotation = "Quick Rotation"
        self.display_specific_orientation = "Specific Orientation"
        self.display_flip_controls = "Display Flipping"
        self.display_rotate_cw = "Rotate Clockwise"
        self.display_rotate_ccw = "Rotate Counter-clockwise"
        self.display_rotation_help = "Rotation applies right away. It’ll reset if you don’t confirm in 10 seconds."

        # Power tab translations
        self.power_title = "Power Management"
        self.power_tooltip_menu = "Configure Power Menu"
        self.power_menu_buttons = "Buttons"
        self.power_menu_commands = "Commands"
        self.power_menu_colors = "Colors"
        self.power_menu_show_hide_buttons = "Show/Hide Buttons"
        self.power_menu_shortcuts_tab_label = "Shortcuts"
        self.power_menu_visibility = "Buttons"
        self.power_menu_keyboard_shortcut = "Keyboard Shortcuts"
        self.power_menu_show_keyboard_shortcut = "Show Keyboard Shortcuts"
        self.power_menu_lock = "Lock"
        self.power_menu_logout = "Logout"
        self.power_menu_suspend = "Suspend"
        self.power_menu_hibernate = "Hibernate"
        self.power_menu_reboot = "Reboot"
        self.power_menu_shutdown = "Shutdown"
        self.power_menu_apply = "Apply"
        self.power_menu_tooltip_lock = "Lock the screen"
        self.power_menu_tooltip_logout = "Log out of the current session"
        self.power_menu_tooltip_suspend = "Suspend the system (sleep)"
        self.power_menu_tooltip_hibernate = "Hibernate the system"
        self.power_menu_tooltip_reboot = "Restart the screen"
        self.power_menu_tooltip_shutdown = "Power off the screen"

        # Volume tab translations
        self.volume_title = "Volume Settings"
        self.volume_speakers = "Speakers"
        self.volume_tab_tooltip = "Speakers Settings"
        self.volume_output_device = "Output Device"
        self.volume_device = "Device"
        self.volume_output = "Output"
        self.volume_speaker_volume = "Speaker Volume"
        self.volume_mute_speaker = "Mute Speakers"
        self.volume_unmute_speaker = "Unmute Speakers"
        self.volume_quick_presets = "Quick Presets"
        self.volume_output_combo_tooltip = "Select output device for this application"

        # Volume tab microphone translations
        self.microphone_tab_microphone = "Microphone"
        self.microphone_tab_input_device = "Input Device"
        self.microphone_tab_volume = "Microphone Volume"
        self.microphone_tab_mute_microphone = "Mute Microphone"
        self.microphone_tab_unmute_microphone = "Unmute Microphone"
        self.microphone_tab_tooltip = "Microphone Settings"

        # Volume tab App output translations
        self.app_output_title = "App Output"
        self.app_output_volume = "Application Output Volume"
        self.app_output_mute = "Mute"
        self.app_output_unmute = "Unmute"
        self.app_output_tab_tooltip = "Application Output Settings"
        self.app_output_no_apps = "No applications playing audio"
        self.app_output_dropdown_tooltip = "Select output device for this application"

        # Volume tab App input translations
        self.app_input_title = "App Input"
        self.app_input_volume = "Application Input Volume"
        self.app_input_mute = "Mute Microphone for this application"
        self.app_input_unmute = "Unmute Microphone for this application"
        self.app_input_tab_tooltip = "Application Microphone Settings"
        self.app_input_no_apps = "No applications using microphone"

        # WiFi tab translations
        self.wifi_title = "Wi-Fi Networks"
        self.wifi_refresh_tooltip = "Refresh Networks"
        self.wifi_power = "Wi-Fi"
        self.wifi_speed = "Connection Speed"
        self.wifi_download = "Download"
        self.wifi_upload = "Upload"
        self.wifi_available = "Available Networks"
        self.wifi_forget = "Forget"
        self.wifi_share_title = "Share Network"
        self.wifi_share_scan = "Scan to connect"
        self.wifi_network_name = "Network Name"
        self.wifi_password = "Password"
        self.wifi_open_network = "Open network"
        self.wifi_password_hidden = "Hidden"
        self.wifi_loading_networks = "Loading Networks..."

        # Settings tab translations
        self.settings_title = "Settings"
        self.settings_tab_settings = "Tab Settings"
        self.settings_language = "Language"
        self.settings_language_default = "Default (System)"
        self.settings_language_changed_restart = "Please restart the application for the language change to take effect."
        self.settings_language_changed = "Language changed"
        self.settings_vertical_tabs_label = "Enable Vertical Tabs"
        self.settings_vertical_tabs_icon_only_label = "Show only icons in vertical tabs"


_ENGLISH_STRINGS: dict[str, str] = {
    key: value
    for key, value in vars(English()).items()
    if not key.startswith("_") and isinstance(value, str)
}


class Translator:
    """Expose catalog entries through the historical ``txt.<key>`` API."""

    def __init__(self, translation: gettext.NullTranslations | None = None) -> None:
        self._translation = translation or gettext.NullTranslations()

    def __getattr__(self, key: str) -> str:
        try:
            message = _ENGLISH_STRINGS[key]
        except KeyError:
            raise AttributeError(f"unknown translation key: {key}") from None
        return self._translation.pgettext(key, message)


Translation = Translator


def is_supported(language: str | None) -> bool:
    """Return whether ``language`` has a translation catalog."""
    return language in LANGUAGES


def _language_code(value: str) -> str:
    return value.split(".", 1)[0].split("_", 1)[0].lower()


def system_language() -> str:
    """Return a supported language code for the current system locale.

    ``locale.getlocale()`` reports ``C`` unless the program called
    ``setlocale``, so the environment variables are checked first. This also
    follows the usual GNU precedence (``LANGUAGE``, then ``LC_ALL``,
    ``LC_MESSAGES`` and finally ``LANG``).
    """
    for variable in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        raw_value = os.environ.get(variable, "")
        values = raw_value.split(":") if variable == "LANGUAGE" else [raw_value]
        for value in values:
            value = value.strip()
            if not value or value in ("C", "POSIX"):
                continue
            code = _language_code(value)
            if code in LANGUAGES:
                return code

    try:
        value = locale.getlocale()[0] or ""
    except ValueError:
        value = ""
    code = _language_code(value)
    return code if code in LANGUAGES else DEFAULT_LANGUAGE


def resolve_language(language: str | None, logger: Logger | None = None) -> str:
    """Resolve ``default`` and unsupported codes to a concrete language."""
    if language in (None, "", "default"):
        resolved = system_language()
        if logger:
            logger.log(LogLevel.Info, f"Using system language: {resolved}")
        return resolved
    if language not in LANGUAGES:
        if logger:
            logger.log(
                LogLevel.Warn,
                f"Invalid language '{language}', falling back to English",
            )
        return DEFAULT_LANGUAGE
    return language


def get_translations(logging: Logger | None = None, lang: str = "en") -> Translator:
    """Load the gettext catalog for ``lang``."""
    language = resolve_language(lang, logging)
    if logging:
        logging.log(LogLevel.Info, f"Using language: {language}")

    if language == DEFAULT_LANGUAGE:
        return Translator()

    catalog = LOCALE_DIR / language / "LC_MESSAGES" / f"{DOMAIN}.mo"
    if not catalog.is_file():
        if logging:
            logging.log(
                LogLevel.Warn,
                f"Translations for '{language}' are not compiled; using English",
            )
        return Translator()

    try:
        translation = gettext.translation(
            DOMAIN,
            localedir=str(LOCALE_DIR),
            languages=[language],
        )
    except OSError as error:
        if logging:
            logging.log(
                LogLevel.Warn,
                f"Could not load translations for '{language}': {error}",
            )
        return Translator()

    return Translator(translation)
