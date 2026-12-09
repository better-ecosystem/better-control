#!/usr/bin/env python3

import signal
import threading
import time
import traceback

import gi  # type: ignore

from better_control import __version__
from better_control.core.cli import Options
from better_control.core.tab_name import read_tab_from_file

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib, Gdk  # type: ignore

from better_control.ui.tabs.autostart_tab import AutostartTab
from better_control.ui.tabs.battery_tab import BatteryTab
from better_control.ui.tabs.bluetooth_tab import BluetoothTab
from better_control.ui.tabs.display_tab import DisplayTab
from better_control.ui.tabs.power_tab import PowerTab
from better_control.ui.tabs.volume_tab import VolumeTab
from better_control.ui.tabs.wifi_tab import WiFiTab
from better_control.ui.tabs.settings_tab import SettingsTab
from better_control.ui.tabs.usbguard_tab import USBGuardTab
from better_control.config.settings import load_settings, save_settings
from better_control.core.logger import LogLevel, Logger
from better_control.ui.css.animations import load_animations_css
from better_control.core.translations import Translation


class BetterControl(Gtk.Window):

    def __init__(
        self,
        txt: Translation,
        options: Options,
        logging: Logger,
        settings: dict | None = None,
    ) -> None:
        # Initialize thread safety mechanisms
        self._initialized = False
        self._is_destroyed = False
        self._init_lock = threading.Lock()
        self._tab_creation_lock = threading.RLock()
        self._destroy_lock = threading.Lock()

        # Focus-out grace timestamps (seeded at early show, restamped on
        # every real compositor map and SIGUSR1 present)
        self._had_focus = False
        self._last_present = 0.0
        self._last_mapped = 0.0
        self._last_focus_in = 0.0

        # Safe GTK initialization
        with self._init_lock:
            try:
                # Initialize GTK window
                super().__init__(title="Better Control")
                self._initialized = True
                # Seed the focus-out grace: the real map-event stamps this
                # again on actual compositor map; this covers cold start in
                # case the event is ever missed.
                self._last_mapped = time.monotonic()
            except Exception as e:
                logging.log(LogLevel.Error, f"Window initialization failed: {e}")
                raise

        self.logging = logging
        self.set_default_size(600, 400)
        self.logging.log(LogLevel.Info, "Initializing application")

        # Initialize important instance variables to prevent segfaults
        self.tabs = {}
        self.tab_pages = {}
        self.tabs_thread_running = False

        # Check if minimal mode is enabled
        self.minimal_mode = options.minimal
        if self.minimal_mode:
            self.logging.log(LogLevel.Info, "Minimal mode enabled")

        # Apply custom CSS to remove button focus/selection outline
        css_provider = Gtk.CssProvider()
        css = b"""
            button {
                outline: none;
                -gtk-outline-radius: 0;
                border: none;
            }
            button:focus, button:hover, button:active {
                outline: none;
                box-shadow: none;
                border: none;
            }
            notebook tab {
                outline: none;
            }
            notebook tab:focus {
                outline: none;
            }
            /* Make selections invisible */
            selection {
                background-color: transparent;
                color: inherit;
            }
            *:selected {
                background-color: transparent;
                color: inherit;
            }
            textview text selection {
                background-color: transparent;
            }
            entry selection {
                background-color: transparent;
            }
            label selection {
                background-color: transparent;
            }
            treeview:selected {
                background-color: transparent;
            }
            menuitem:selected {
                background-color: transparent;
            }
            listbox row:selected {
                background-color: transparent;
            }
        """
        css_provider.load_from_data(css)
        screen = Gdk.Screen.get_default()
        style_context = Gtk.StyleContext()
        style_context.add_provider_for_screen(
            screen, css_provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        # Load animations CSS
        self.animations_css_provider = load_animations_css()

        # Load settings and ensure we have the latest language setting
        self.settings = settings if settings is not None else load_settings(logging)
        self.txt = txt
        self.logging.log(
            LogLevel.Info,
            f"Main window loaded language setting: {self.settings.get('language', 'en')}",
        )

        self.notebook = Gtk.Notebook()
        self.add(self.notebook)

        # Set vertical tabs if enabled in settings
        if self.settings.get("vertical_tabs", False):
            self.notebook.set_tab_pos(Gtk.PositionType.LEFT)
        else:
            self.notebook.set_tab_pos(Gtk.PositionType.TOP)

        # Hide tab bar in minimal mode
        if self.minimal_mode:
            self.notebook.set_show_tabs(False)

        # Connect key-press-event to disable tab selection with Tab key
        self.notebook.connect("key-press-event", self.on_notebook_key_press)
        # Also connect key-press-event to the main window to catch all tab presses
        self.connect("key-press-event", self.on_key_press)

        # Initialize tabs and tab_pages earlier to avoid race conditions
        # These were previously initialized here but moved up to prevent segfaults

        # Skip loading spinner entirely for faster startup
        self.loading_page = -1  # No loading page used anymore

        self.options = options

        self.create_lazy_tabs()
        self.create_settings_button()

        self.connect("destroy", self.on_destroy)
        self.connect("focus-in-event", self.on_focus_in)
        self.connect("focus-out-event", self.on_focus_out)
        self.connect("map-event", self.on_map_event)
        self.notebook.connect("switch-page", self.on_tab_switched)
        
        signal.signal(signal.SIGUSR1, self.signal_handler)

    def create_lazy_tabs(self):
        """Create empty tab placeholders and build the active tab."""
        self.tab_classes = {
            "Volume": VolumeTab,
            "Wi-Fi": WiFiTab,
            "Bluetooth": BluetoothTab,
            "Battery": BatteryTab,
            "Display": DisplayTab,
            "Power": PowerTab,
            "Autostart": AutostartTab,
            "USBGuard": USBGuardTab,
        }
        self.tab_name_mapping = {
            "Volume": self.txt.msg_tab_volume,
            "Wi-Fi": self.txt.msg_tab_wifi,
            "Bluetooth": self.txt.msg_tab_bluetooth,
            "Battery": self.txt.msg_tab_battery,
            "Display": self.txt.msg_tab_display,
            "Power": self.txt.msg_tab_power,
            "Autostart": self.txt.msg_tab_autostart,
            "USBGuard": self.txt.msg_tab_usbguard,
        }

        self.tabs = {}
        self.tab_pages = {}
        self._loaded_tabs: set[str] = set()
        self._creating_tab = False

        tab_order = self._normalized_tab_order()
        self.settings["tab_order"] = tab_order
        visibility = self.settings.get("visibility", {})

        active_tab = self.options.tab
        if (
            active_tab not in self.tab_classes
            or not visibility.get(active_tab, True)
        ):
            active_tab = next(
                (name for name in tab_order if visibility.get(name, True)), None
            )

        for tab_name in tab_order:
            if not visibility.get(tab_name, True):
                continue
            placeholder = Gtk.Box()
            page_num = self.notebook.append_page(
                placeholder,
                self.create_tab_label(tab_name, self.get_icon_for_tab(tab_name)),
            )
            self.tabs[tab_name] = placeholder
            self.tab_pages[tab_name] = page_num

        self.notebook.connect("switch-page", self.lazy_load_tab)

        if active_tab is not None:
            self.notebook.set_current_page(self.tab_pages[active_tab])
            self._create_tab(active_tab)
            if self.minimal_mode:
                translated = self.tab_name_mapping.get(active_tab, active_tab)
                self.set_title(f"Better Control - {translated}")

        self.show_all()

    def _normalized_tab_order(self) -> list[str]:
        order = self.settings.get("tab_order", [])
        tabs = [name for name in order if name in self.tab_classes]
        tabs = list(dict.fromkeys(tabs))
        for name in self.tab_classes:
            if name not in tabs:
                tabs.append(name)
        return tabs

    def _tab_name_for_widget(self, widget):
        for tab_name, tab in self.tabs.items():
            if tab is widget:
                return tab_name
        return None

    def _sync_tab_pages(self) -> None:
        pages = {}
        for index in range(self.notebook.get_n_pages()):
            tab_name = self._tab_name_for_widget(self.notebook.get_nth_page(index))
            if tab_name is not None:
                pages[tab_name] = index
        self.tab_pages = pages

    def _create_tab(self, tab_name: str):
        if self._creating_tab or tab_name in self._loaded_tabs:
            return self.tabs.get(tab_name)
        tab_class = self.tab_classes.get(tab_name)
        placeholder = self.tabs.get(tab_name)
        if tab_class is None or placeholder is None:
            return None

        self._creating_tab = True
        try:
            if tab_name == "Display":
                tab = tab_class(self.logging, self.txt, self.settings)
            else:
                tab = tab_class(self.logging, self.txt)
            if tab_name == "Power":
                tab.minimal_mode = self.minimal_mode
                tab.is_visible = self.minimal_mode
            tab.show_all()

            page_num = self.notebook.page_num(placeholder)
            if page_num < 0:
                self.logging.log(
                    LogLevel.Warn, f"Placeholder for {tab_name} is no longer in the notebook"
                )
                return None

            was_current = self.notebook.get_current_page() == page_num
            self.notebook.insert_page(
                tab,
                self.create_tab_label(tab_name, self.get_icon_for_tab(tab_name)),
                page_num,
            )
            self.notebook.remove_page(page_num + 1)
            new_page_num = self.notebook.page_num(tab)
            self.tabs[tab_name] = tab
            self._loaded_tabs.add(tab_name)
            self._sync_tab_pages()
            if was_current and new_page_num >= 0:
                self.notebook.set_current_page(new_page_num)
            self.logging.log(LogLevel.Info, f"Created {tab_name} tab")
            return tab
        except Exception as error:  # noqa: BLE001 - a broken tab must not kill the app
            self.logging.log(LogLevel.Error, f"Failed to create {tab_name} tab: {error}")
            return None
        finally:
            self._creating_tab = False

    def lazy_load_tab(self, notebook, page, page_num):
        if self._creating_tab:
            return
        widget = notebook.get_nth_page(page_num)
        tab_name = self._tab_name_for_widget(widget)
        if tab_name is None or tab_name in self._loaded_tabs:
            return
        GLib.idle_add(self._create_tab, tab_name)

    def unhide_tab(self, tab_name):
        if tab_name not in self.tab_classes:
            self.logging.log(LogLevel.Warn, f"Cannot unhide unknown tab: {tab_name}")
            return

        self.settings.setdefault("visibility", {})[tab_name] = True
        save_settings(self.settings, self.logging)

        if tab_name in self.tabs:
            tab = self.tabs[tab_name]
            if self.notebook.page_num(tab) < 0:
                page_num = self.notebook.append_page(
                    tab,
                    self.create_tab_label(tab_name, self.get_icon_for_tab(tab_name)),
                )
                self.tab_pages[tab_name] = page_num
            self.apply_tab_order()
            self.notebook.set_current_page(self.notebook.page_num(tab))
            return

        try:
            tab = self.tab_classes[tab_name](self.logging, self.txt)
            if tab_name == "Power":
                tab.minimal_mode = self.minimal_mode
                tab.is_visible = self.minimal_mode
            tab.show_all()
        except Exception as error:  # noqa: BLE001 - report tab construction failures
            self.logging.log(LogLevel.Error, f"Failed to create tab {tab_name}: {error}")
            return

        self.tabs[tab_name] = tab
        self._loaded_tabs.add(tab_name)
        page_num = self.notebook.append_page(
            tab,
            self.create_tab_label(tab_name, self.get_icon_for_tab(tab_name)),
        )
        self.tab_pages[tab_name] = page_num
        self.apply_tab_order()
        self.notebook.set_current_page(self.notebook.page_num(tab))

    def apply_tab_visibility(self):
        """Apply tab visibility settings"""
        self.apply_tab_visibility_with_order()

    def apply_tab_visibility_with_order(self, newly_unhidden_tab=None):
        visibility = self.settings.get("visibility", {})
        for tab_name, tab in self.tabs.items():
            should_show = visibility.get(tab_name, True)
            page_num = self.notebook.page_num(tab)
            if should_show and page_num < 0:
                self.notebook.append_page(
                    tab,
                    self.create_tab_label(tab_name, self.get_icon_for_tab(tab_name)),
                )
            elif not should_show and page_num >= 0:
                self.notebook.remove_page(page_num)

        self._sync_tab_pages()
        if newly_unhidden_tab is not None:
            self.apply_tab_order()

    def apply_tab_order(self):
        tab_order = self._normalized_tab_order()
        self.settings["tab_order"] = tab_order

        target = 0
        for tab_name in tab_order:
            tab = self.tabs.get(tab_name)
            if tab is None or self.notebook.page_num(tab) < 0:
                continue
            self.notebook.reorder_child(tab, target)
            target += 1

        self._sync_tab_pages()
        self.notebook.show_all()

    def get_icon_for_tab(self, tab_name):
        icons = {
            "Volume": "audio-volume-high-symbolic",
            "Wi-Fi": "network-wireless-symbolic",
            "Bluetooth": "bluetooth-symbolic",
            "Battery": "battery-good-symbolic",
            "Display": "video-display-symbolic",
            "Settings": "preferences-system-symbolic",
            "Power": "system-shutdown-symbolic",
            "Autostart": "system-run-symbolic",
            "USBGuard": "drive-removable-media-symbolic",
        }
        return icons.get(tab_name, "application-x-executable-symbolic")

    def create_settings_button(self):
        """Create settings button in the notebook action area"""
        # Don't show settings button in minimal mode
        if self.minimal_mode:
            self.logging.log(LogLevel.Info, "Settings button not created in minimal mode")
            return

        settings_button = Gtk.Button()
        self.settings_icon = Gtk.Image.new_from_icon_name(
            "preferences-system-symbolic", Gtk.IconSize.BUTTON
        )
        settings_button.set_image(self.settings_icon)
        self.settings_icon.get_style_context().add_class("rotate-gear")
        settings_button.set_tooltip_text(self.txt.settings_title)

        # Connect the clicked signal with event controller to detect modifiers
        settings_button.connect("button-press-event", self.on_settings_button_pressed)

        # Add to the notebook action area
        self.notebook.set_action_widget(settings_button, Gtk.PackType.END)
        settings_button.show_all()

        self.logging.log(
            LogLevel.Info, "Settings button created and attached to notebook"
        )

    def on_settings_button_pressed(self, widget, event):
        if event.type == Gdk.EventType.BUTTON_PRESS and event.button == 1:
            state = event.state
            ctrl_mask = Gdk.ModifierType.CONTROL_MASK
            if state & ctrl_mask:
                self.show_app_info_dialog()
                return True  

            self.toggle_settings_panel(widget)
            return True

        return False

    def show_app_info_dialog(self):
        """Show a dialog with app version, name, and info"""
        dialog = Gtk.Dialog(
            title="About Better Control",
            parent=self,
            flags=Gtk.DialogFlags.MODAL,
            buttons=(Gtk.STOCK_CLOSE, Gtk.ResponseType.CLOSE),
        )
        dialog.set_default_size(400, 200)
        dialog.set_position(Gtk.WindowPosition.CENTER_ON_PARENT)

        content_area = dialog.get_content_area()

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_border_width(10)

        app_name_label = Gtk.Label()
        app_name_label.set_markup("<span size='xx-large' weight='bold'>Better Control</span>")
        app_name_label.set_justify(Gtk.Justification.CENTER)
        box.pack_start(app_name_label, False, False, 0)

        version_label = Gtk.Label(label=f"Version: v{__version__}")
        version_label.set_justify(Gtk.Justification.CENTER)
        box.pack_start(version_label, False, False, 0)

        desc_label = Gtk.Label(label="A sleek GTK-themed control panel for Linux.")
        desc_label.set_justify(Gtk.Justification.CENTER)
        box.pack_start(desc_label, False, False, 0)

        content_area.add(box)

        dialog.show_all()

        # Run dialog and wait for response
        response = dialog.run()
        if response == Gtk.ResponseType.CLOSE:
            dialog.destroy()

    def toggle_settings_panel(self, widget):
        self.logging.log(
            LogLevel.Info, "Settings button clicked, opening settings dialog"
        )
        self.settings_icon.get_style_context().add_class("rotate-gear-active")
        self.settings_icon.get_style_context().remove_class("rotate-gear")

        dialog = None
        try:
            dialog = Gtk.Dialog(
                title=self.txt.settings_title,
                parent=self,
                flags=Gtk.DialogFlags.MODAL,
                buttons=(self.txt.close, Gtk.ResponseType.CLOSE),
            )
            dialog.set_default_size(600, 540)
            dialog.set_size_request(600, 540)
            dialog.set_position(Gtk.WindowPosition.CENTER_ON_PARENT)
            # Create a fresh instance of the settings tab to use in the dialog
            settings_tab = SettingsTab(self.logging, self.txt, self.settings)
            settings_tab.connect(
                "tab-visibility-changed", self.on_tab_visibility_changed
            )
            settings_tab.connect("tab-order-changed", self.on_tab_order_changed)
            settings_tab.connect("vertical-tabs-changed", self.on_vertical_tabs_changed)
            settings_tab.connect("vertical-tabs-icon-only-changed", self.on_vertical_tabs_icon_only_changed)
            # Add the settings content to the dialog's content area
            content_area = dialog.get_content_area()
            content_area.add(settings_tab)
            content_area.set_border_width(10)

            # Add animation class to settings tab
            settings_tab.get_style_context().add_class("fade-in")

            # Show the dialog and all its contents
            dialog.show_all()

            # Run the dialog
            response = dialog.run()

            if response == Gtk.ResponseType.CLOSE:
                self.logging.log(LogLevel.Info, "Settings dialog closed")

        except Exception as e:
            self.logging.log(LogLevel.Error, f"Error in toggle_settings_panel: {e}")
            traceback.print_exc()
        finally:
            # The gear must return to its idle state even if the dialog fails
            # to open, otherwise every later click looks active.
            self.settings_icon.get_style_context().remove_class("rotate-gear-active")
            self.settings_icon.get_style_context().add_class("rotate-gear")
            if dialog is not None:
                dialog.destroy()

    def on_tab_visibility_changed(self, widget, tab_name, visible):
        self.settings.setdefault("visibility", {})[tab_name] = visible
        save_settings(self.settings, self.logging)
        if visible:
            self.unhide_tab(tab_name)
        else:
            self.apply_tab_visibility_with_order()

    def on_tab_order_changed(self, widget, tab_order):
        """Handle tab order changed signal from settings tab"""
        self.settings["tab_order"] = tab_order
        save_settings(self.settings, self.logging)
        self.apply_tab_order()

    def on_vertical_tabs_changed(self, widget, active):
        """Handle vertical tabs toggled signal from settings tab"""
        self.settings["vertical_tabs"] = active
        save_settings(self.settings, self.logging)
        if active:
            self.notebook.set_tab_pos(Gtk.PositionType.LEFT)
        else:
            self.notebook.set_tab_pos(Gtk.PositionType.TOP)

        self._refresh_tab_labels()

    def on_vertical_tabs_icon_only_changed(self, widget, active):
        """Handle vertical tabs icon-only toggled signal from settings tab"""
        self.settings["vertical_tabs_icon_only"] = active
        save_settings(self.settings, self.logging)

        self._refresh_tab_labels()

    def _refresh_tab_labels(self) -> None:
        for tab_name, tab in self.tabs.items():
            if self.notebook.page_num(tab) >= 0:
                self.notebook.set_tab_label(
                    tab,
                    self.create_tab_label(tab_name, self.get_icon_for_tab(tab_name)),
                )

    def create_tab_label(self, text: str, icon_name: str) -> Gtk.Box:
        """Create a tab label with icon and optionally text based on vertical_tabs and vertical_tabs_icon_only settings

        Args:
            text (str): Tab label text (internal name)
            icon_name (str): Icon name

        Returns:
            Gtk.Box: Box containing icon and optionally label
        """
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        icon = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.MENU)

        box.pack_start(icon, False, False, 0)

        if not self.settings.get("vertical_tabs", False) or not self.settings.get("vertical_tabs_icon_only", False):
            # Use the translated tab name if available
            translated_text = self.tab_name_mapping.get(text, text) if hasattr(self, 'tab_name_mapping') else text
            label = Gtk.Label(label=translated_text)
            box.pack_start(label, False, False, 0)

        box.show_all()
        return box


    def on_tab_switched(self, notebook, page, page_num):
        current_page = notebook.get_nth_page(page_num)
        if current_page is None:
            return
        current_page.get_style_context().add_class("fade-in")

        def remove_animation_class():
            if current_page.get_parent() is not None:
                current_page.get_style_context().remove_class("fade-in")
            return False

        GLib.timeout_add(350, remove_animation_class)

        tab_name = self._tab_name_for_widget(current_page)
        if tab_name is None:
            return
        for name, tab in self.tabs.items():
            if hasattr(tab, "tab_visible"):
                tab.tab_visible = name == tab_name
        if self.minimal_mode:
            translated = self.tab_name_mapping.get(tab_name, tab_name)
            self.set_title(f"Better Control - {translated}")

    def on_notebook_key_press(self, widget, event):
        return False

    def on_key_press(self, widget, event):
        state = event.state
        control = bool(state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(state & Gdk.ModifierType.SHIFT_MASK)

        if control and event.keyval in (Gdk.KEY_q, Gdk.KEY_Q):
            self.logging.log(LogLevel.Info, "Application quit shortcut pressed")
            Gtk.main_quit()
            return True

        if control and shift and event.keyval in (Gdk.KEY_s, Gdk.KEY_S):
            if not self.minimal_mode:
                self.toggle_settings_panel(None)
            return True

        power_tab = self.tabs.get("Power")
        if isinstance(power_tab, PowerTab) and power_tab.on_key_press(widget, event):
            return True

        if self.minimal_mode:
            current = self.notebook.get_nth_page(self.notebook.get_current_page())
            if (
                current is not None
                and current is not power_tab
                and hasattr(current, "on_key_press")
                and current.on_key_press(widget, event)
            ):
                return True

        return False

    def on_focus_in(self, widget, event):
        self._had_focus = True
        self._last_focus_in = time.monotonic()
        return False

    def on_map_event(self, widget, event):
        # Timestamp the real compositor map (not the show() call) so the
        # focus-out grace below covers resume/output-replug focus churn.
        self._last_mapped = time.monotonic()
        return False

    def on_focus_out(self, widget, event):
        if not self._had_focus:
            return False
        # Ignore focus loss right after map/present/focus-in: clicking a bar
        # icon first steals focus (queuing focus-out) and compositor focus
        # churn after resume/replug must not hide a freshly shown window.
        # NOTE: _had_focus stays True here so a later genuine focus-out
        # still dismisses the window once the grace has expired.
        if time.monotonic() - max(self._last_present, self._last_mapped, self._last_focus_in) < 2.0:
            return False
        self._had_focus = False
        for top in Gtk.Window.list_toplevels():
            if (
                top is not self
                and isinstance(top, Gtk.Dialog)
                and top.get_transient_for() is self
                and top.get_visible()
            ):
                return False
        self.hide()
        return False

    def signal_handler(self, sig, frame):
        """Handle SIGUSR1 signal - toggle window visibility on main thread"""

        def toggle_window_visibility():
            requested = read_tab_from_file()
            requested_page = self.tab_pages.get(requested) if requested else None
            current_page = self.notebook.get_current_page()
            if self.get_visible() and (requested_page is None or requested_page == current_page):
                # Already open on the requested tab (or no tab requested): toggle closed.
                self.hide()
            else:
                # Hidden, or a different tab was requested: show and switch.
                if requested_page is not None:
                    self.notebook.set_current_page(requested_page)
                    GLib.idle_add(lambda: self.lazy_load_tab(self.notebook, None, requested_page))
                self.present()
                self._last_present = time.monotonic()
            return False  # Only run once

        GLib.idle_add(toggle_window_visibility)

    def on_destroy(self, window):
        if getattr(self, "_is_destroyed", False):
            return
        self._is_destroyed = True
        self.logging.log(LogLevel.Info, "Application shutting down")
        try:
            self.settings["tab_order"] = self._normalized_tab_order()
            save_settings(self.settings, self.logging)
        except Exception as error:  # noqa: BLE001 - shutdown must continue
            self.logging.log(LogLevel.Error, f"Could not save settings on exit: {error}")
        self.logging.flush()
        if Gtk.main_level() > 0:
            Gtk.main_quit()
