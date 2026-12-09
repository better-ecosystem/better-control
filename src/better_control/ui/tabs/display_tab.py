#!/usr/bin/env python3

from typing import Any

import gi  # type: ignore

from better_control.core.logger import LogLevel, Logger
from better_control.core.translations import Translation

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib  # type: ignore

from better_control.config.settings import load_settings, save_settings
from better_control.services.display import apply_blue_light, get_brightness, set_brightness

class DisplayTab(Gtk.Box):
    """Display settings tab"""

    def __init__(
        self,
        logging: Logger,
        txt: Translation,
        settings: dict[str, Any] | None = None,
    ):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.txt = txt
        self.logging = logging
        # Share the main window's settings so a later full save cannot drop
        # the gamma value written by this tab.
        self.settings = settings if settings is not None else load_settings(logging)
        self.update_timeout_id = None
        self.update_interval = 1000
        self.is_visible = False
        self._brightness_timeout_id = None
        self._bluelight_timeout_id = None
        self._updating = False

        self.set_margin_start(15)
        self.set_margin_end(15)
        self.set_margin_top(15)
        self.set_margin_bottom(15)
        self.set_hexpand(True)
        self.set_vexpand(True)
        # Create header box with title
        header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        header_box.set_hexpand(True)

        # Create title box with icon and label
        title_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

        # Add display icon with hover animations
        display_icon = Gtk.Image.new_from_icon_name(
            "video-display-symbolic", Gtk.IconSize.DIALOG
        )
        ctx = display_icon.get_style_context()
        ctx.add_class("display-icon")
        
        def on_enter(widget, event):
            ctx.add_class("display-icon-animate")
        
        def on_leave(widget, event):
            ctx.remove_class("display-icon-animate")
        
        # Wrap in event box for hover detection
        icon_event_box = Gtk.EventBox()
        icon_event_box.add(display_icon)
        icon_event_box.connect("enter-notify-event", on_enter)
        icon_event_box.connect("leave-notify-event", on_leave)
        
        title_box.pack_start(icon_event_box, False, False, 0)

        # Add title
        display_label = Gtk.Label()
        display_label.set_markup(
            f"<span weight='bold' size='large'>{self.txt.display_title}</span>"
        )
        display_label.set_halign(Gtk.Align.START)
        title_box.pack_start(display_label, False, False, 0)

        header_box.pack_start(title_box, True, True, 0)

        self.pack_start(header_box, False, False, 0)

        # Create scrollable content
        scroll_window = Gtk.ScrolledWindow()
        scroll_window.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll_window.set_vexpand(True)

        # Create main content box
        content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        content_box.set_margin_top(10)
        content_box.set_margin_bottom(10)
        content_box.set_margin_start(10)
        content_box.set_margin_end(10)
        
        # Brightness section
        brightness_label = Gtk.Label()
        brightness_label.set_markup(f"<b>{self.txt.display_brightness}</b>")
        brightness_label.set_halign(Gtk.Align.START)
        content_box.pack_start(brightness_label, False, True, 0)

        # Brightness control
        brightness_frame = Gtk.Frame()
        brightness_frame.set_shadow_type(Gtk.ShadowType.IN)
        brightness_frame.set_margin_top(5)
        brightness_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        brightness_box.set_margin_start(10)
        brightness_box.set_margin_end(10)
        brightness_box.set_margin_top(10)
        brightness_box.set_margin_bottom(10)

        # Brightness scale
        self.brightness_scale = Gtk.Scale.new_with_range(
            Gtk.Orientation.HORIZONTAL, 0, 100, 1
        )
        self.brightness_scale.set_value(get_brightness(self.logging))
        self.brightness_scale.set_value_pos(Gtk.PositionType.RIGHT)
        self.brightness_scale.connect("value-changed", self.on_brightness_changed)
        brightness_box.pack_start(self.brightness_scale, True, True, 0)

        # Quick brightness buttons
        brightness_buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)

        for value in [0, 25, 50, 75, 100]:
            button = Gtk.Button(label=f"{value}%")
            button.connect("clicked", self.on_brightness_button_clicked, value)
            brightness_buttons.pack_start(button, True, True, 0)

        brightness_box.pack_start(brightness_buttons, False, False, 0)
        brightness_frame.add(brightness_box)
        content_box.pack_start(brightness_frame, False, True, 0)

        # Blue light section
        bluelight_label = Gtk.Label()
        bluelight_label.set_markup(f"<b>{self.txt.display_blue_light}</b>")
        bluelight_label.set_halign(Gtk.Align.START)
        bluelight_label.set_margin_top(15)
        content_box.pack_start(bluelight_label, False, True, 0)

        # Blue light control
        bluelight_frame = Gtk.Frame()
        bluelight_frame.set_shadow_type(Gtk.ShadowType.IN)
        bluelight_frame.set_margin_top(5)
        bluelight_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        bluelight_box.set_margin_start(10)
        bluelight_box.set_margin_end(10)
        bluelight_box.set_margin_top(10)
        bluelight_box.set_margin_bottom(10)

        # Blue light scale
        self.bluelight_scale = Gtk.Scale.new_with_range(
            Gtk.Orientation.HORIZONTAL, 0, 100, 1
        )
        saved_gamma = self.settings.get("gamma", 6500)
        self._saved_gamma = saved_gamma
        # Convert temperature to percentage
        percentage = (saved_gamma - 2500) / 40  # (6500-2500)/100 = 40
        self.bluelight_scale.set_value(percentage)
        self.bluelight_scale.set_value_pos(Gtk.PositionType.RIGHT)
        self.bluelight_scale.connect("value-changed", self.on_bluelight_changed)
        bluelight_box.pack_start(self.bluelight_scale, True, True, 0)

        # Quick blue light buttons
        bluelight_buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)

        # Map percentage to temperature values
        for value in [0, 25, 50, 75, 100]:
            button = Gtk.Button(label=f"{value}%")
            button.connect("clicked", self.on_bluelight_button_clicked, value)
            bluelight_buttons.pack_start(button, True, True, 0)

        bluelight_box.pack_start(bluelight_buttons, False, False, 0)
        bluelight_frame.add(bluelight_box)
        content_box.pack_start(bluelight_frame, False, True, 0)

        scroll_window.add(content_box)
        self.pack_start(scroll_window, True, True, 0)

        # Connect destroy signal to cleanup
        self.connect("destroy", self.on_destroy)

        # Connect visibility signals
        self.connect("map", self.on_mapped)
        self.connect("unmap", self.on_unmapped)

        # Only start auto-refresh when the tab becomes visible
        if self.get_mapped():
            self.is_visible = True
            self.start_auto_update()
        
        self.previous_orientation = "normal"
    
    def on_brightness_changed(self, scale):
        if self._updating:
            return
        self._schedule_brightness()

    def _schedule_brightness(self):
        if self._brightness_timeout_id is not None:
            GLib.source_remove(self._brightness_timeout_id)
        self._brightness_timeout_id = GLib.timeout_add(150, self._apply_brightness)

    def _apply_brightness(self):
        self._brightness_timeout_id = None
        set_brightness(int(self.brightness_scale.get_value()), self.logging)
        return False

    def on_brightness_button_clicked(self, button, value):
        self.brightness_scale.set_value(value)

    def on_bluelight_changed(self, scale):
        if self._updating:
            return
        self._schedule_bluelight()

    def _schedule_bluelight(self):
        if self._bluelight_timeout_id is not None:
            GLib.source_remove(self._bluelight_timeout_id)
        self._bluelight_timeout_id = GLib.timeout_add(400, self._apply_bluelight)

    def _apply_bluelight(self):
        self._bluelight_timeout_id = None
        temperature = 2500 + int(self.bluelight_scale.get_value()) * 40
        if self._saved_gamma != temperature:
            self.settings["gamma"] = temperature
            save_settings(self.settings, self.logging)
            self._saved_gamma = temperature
        apply_blue_light(temperature, self.logging)
        return False

    def on_bluelight_button_clicked(self, button, value):
        self.bluelight_scale.set_value(value)

    def refresh_display_settings(self, *args):
        """Refresh display settings"""
        # Do not fight the user while a brightness write is pending.
        if self._brightness_timeout_id is not None:
            return True

        percentage = (self._saved_gamma - 2500) / 40

        self._updating = True
        try:
            self.brightness_scale.set_value(get_brightness(self.logging))
            self.bluelight_scale.set_value(percentage)
        finally:
            self._updating = False

        return True

    def on_mapped(self, widget):
        """Called when the widget becomes visible"""
        self.is_visible = True
        self._saved_gamma = self.settings.get("gamma", self._saved_gamma)
        self.refresh_display_settings()
        self.start_auto_update()
        self.logging.log(LogLevel.Info, "Display tab became visible, starting auto-update")

    def on_unmapped(self, widget):
        """Called when the widget is hidden"""
        self.is_visible = False
        self.stop_auto_update()
        self.logging.log(LogLevel.Info, "Display tab hidden, stopping auto-update")

    def start_auto_update(self):
        """Start auto-updating display settings"""
        if self.update_timeout_id is None and self.is_visible:
            self.update_timeout_id = GLib.timeout_add(
                self.update_interval, self.refresh_display_settings
            )
            self.logging.log(LogLevel.Info, f"Auto-update started with {self.update_interval}ms interval")

    def stop_auto_update(self):
        """Stop auto-updating display settings"""
        if self.update_timeout_id is not None:
            GLib.source_remove(self.update_timeout_id)
            self.update_timeout_id = None
            self.logging.log(LogLevel.Info, "Auto-update stopped")

    def on_destroy(self, widget):
        """Clean up resources when widget is destroyed."""
        self.stop_auto_update()
        for timeout_id in (self._brightness_timeout_id, self._bluelight_timeout_id):
            if timeout_id is not None:
                GLib.source_remove(timeout_id)
        self._brightness_timeout_id = None
        self._bluelight_timeout_id = None
