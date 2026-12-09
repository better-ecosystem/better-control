#!/usr/bin/env python3

import gi

from better_control.core.translations import English, Spanish  # type: ignore
gi.require_version('Gtk', '3.0')
import threading
from datetime import datetime
from gi.repository import Gtk, GLib, Gdk  # type: ignore
from better_control.core.logger import LogLevel, Logger
from better_control.services.battery import (
    Battery,
    current_power_profile,
    read_batteries,
    set_power_profile,
)


class BatteryTab(Gtk.Box):
    def __init__(self, logging: Logger, txt: English|Spanish, parent=None):
        Gtk.Box.__init__(self, orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.txt = txt
        self.logging = logging

        self.last_refresh_time = datetime.now()
        # Dictionary to track expanded state of battery cards
        self.expanded_batteries = {}

        self.__load_gui(parent)

        self.power_mode_dropdown = Gtk.ComboBoxText()
        self.power_modes = {
            self.txt.battery_power_saving: "power-saver",
            self.txt.battery_balanced: "balanced",
            self.txt.battery_performance: "performance",
        }

        for mode in self.power_modes.keys():
            self.power_mode_dropdown.append_text(mode)

        current_profile = current_power_profile(self.logging)
        matching_label = next(
            (label for label, value in self.power_modes.items() if value == current_profile),
            self.txt.battery_balanced,
        )
        labels = list(self.power_modes)
        if matching_label in labels:
            self.power_mode_dropdown.set_active(labels.index(matching_label))
        else:
            self.logging.log(
                LogLevel.Warn,
                f"Unknown power mode '{current_profile}', defaulting to Balanced",
            )
            fallback = self.txt.battery_balanced
            self.power_mode_dropdown.set_active(labels.index(fallback) if fallback in labels else 0)

        # Add dropdown to the UI
        self.dropdown_box.pack_start(self.power_mode_dropdown, True, True, 0)
        self.power_mode_box.pack_start(self.dropdown_box, False, False, 0)

        self.scroll_window.add(self.content_box)
        self.pack_start(self.scroll_window, True, True, 0)

        self._power_mode_handler_id = self.power_mode_dropdown.connect("changed", self.set_power_mode)
        
        self.connect('key-press-event', self.on_key_press)

        self._battery_signature = None
        self._refresh_timer = None
        self.is_visible = False
        self._power_mode_index = self.power_mode_dropdown.get_active()

        self.refresh_battery_info()
        self.connect("map", self.on_map)
        self.connect("unmap", self.on_unmap)
        self.connect("destroy", self.on_destroy)

    def on_map(self, widget):
        self.is_visible = True
        self.refresh_battery_info()
        if self._refresh_timer is None:
            self._refresh_timer = GLib.timeout_add_seconds(10, self._periodic_refresh)

    def on_unmap(self, widget):
        self.is_visible = False
        if self._refresh_timer is not None:
            GLib.source_remove(self._refresh_timer)
            self._refresh_timer = None

    def on_destroy(self, widget):
        if self._refresh_timer is not None:
            GLib.source_remove(self._refresh_timer)
            self._refresh_timer = None

    def _periodic_refresh(self):
        if not self.is_visible:
            self._refresh_timer = None
            return False
        self.refresh_battery_info()
        return True
        
    # keybinds for battery tab
    def on_key_press(self, widget, event):
        keyval = event.keyval
        
        if keyval in (114, 82):
            self.logging.log(LogLevel.Info, "Refreshing battery info via keybind")
            self.refresh_battery_info()
            return True

    def set_power_mode(self, widget):
        """Handle power mode change using powerprofilesctl."""
        selected_mode = widget.get_active_text()
        if selected_mode in self.power_modes:
            mode_value = self.power_modes[selected_mode]

            # Disable dropdown while processing
            self.power_mode_dropdown.set_sensitive(False)

            def run_power_change():
                success = set_power_profile(mode_value, self.logging)

                def update_ui():
                    self.power_mode_dropdown.set_sensitive(True)
                    if success:
                        self._power_mode_index = self.power_mode_dropdown.get_active()
                        self.logging.log(
                            LogLevel.Info,
                            f"Power mode changed to: {selected_mode} ({mode_value})",
                        )
                    else:
                        # Revert the dropdown; otherwise it keeps showing a
                        # profile that was never applied and the mode buttons
                        # stay disabled.
                        self.power_mode_dropdown.handler_block(self._power_mode_handler_id)
                        try:
                            if self._power_mode_index is not None:
                                self.power_mode_dropdown.set_active(self._power_mode_index)
                        finally:
                            self.power_mode_dropdown.handler_unblock(self._power_mode_handler_id)
                        error_message = "Could not set the power profile. Is power-profiles-daemon installed?"
                        self.logging.log(LogLevel.Error, error_message)
                        if self.parent:
                            self.parent.show_error_dialog(error_message)
                    self.refresh_battery_info(force=True)
                    return False

                GLib.idle_add(update_ui)

            threading.Thread(target=run_power_change, daemon=True).start()

    def create_battery_card(self, battery: Battery):
        """Create a modern card-style widget for battery information."""
        battery_info = battery.fields
        charge_percentage = battery.percentage
        state_text = battery.state
        icon_name = self._get_battery_icon(charge_percentage, state_text)
        title = battery.title

        # Main card container
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        card.set_margin_top(10)
        card.set_margin_bottom(10)
        card.set_margin_start(10)
        card.set_margin_end(10)

        # Create header for expander
        header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

        # Battery icon in header
        battery_icon = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.BUTTON)
        header_box.pack_start(battery_icon, False, False, 0)

        # Battery name & percentage
        header_label = Gtk.Label(xalign=0)
        header_label.set_markup(f"<b>{GLib.markup_escape_text(title)}</b> - {charge_percentage}%")
        header_box.pack_start(header_label, True, True, 5)

        # Create the expander widget
        expander = Gtk.Expander()
        expander.set_label_widget(header_box)

        # Set expander state based on previous state
        device_id = battery.device_id
        expander.set_expanded(self.expanded_batteries.get(device_id, False))

        expander.set_margin_top(10)
        expander.set_margin_bottom(5)
        expander.set_margin_start(15)
        expander.set_margin_end(15)

        # Container for expanded content
        content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        content_box.set_margin_top(10)
        content_box.set_margin_bottom(10)
        content_box.set_margin_start(15)
        content_box.set_margin_end(15)

        # Manufacturer info
        manufacturer = battery_info.get("Manufacturer", "Unknown")
        manufacturer_label = Gtk.Label(xalign=0)
        manufacturer_label.set_markup(f"<span size='small'>Manufacturer: {GLib.markup_escape_text(manufacturer)}</span>")
        content_box.pack_start(manufacturer_label, False, False, 0)

        # Battery detailed status
        status_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=15)
        status_box.set_margin_top(10)

        # Detailed percentage
        charge_label = Gtk.Label()
        charge_label.set_markup(f"<span size='x-large'><b>{charge_percentage}%</b></span>")
        status_box.pack_start(charge_label, False, False, 0)

        # State label
        state_label = Gtk.Label()
        state_label.set_markup(f"<span size='large'>{GLib.markup_escape_text(state_text.capitalize())}</span>")
        status_box.pack_start(state_label, False, False, 15)

        # Time estimates
        if "Time to Empty" in battery_info and "discharging" in state_text.lower():
            time_label = Gtk.Label(xalign=0)
            time_label.set_markup(f"<span weight='bold'>Time remaining:</span> {GLib.markup_escape_text(battery_info['Time to Empty'])}")
            status_box.pack_end(time_label, False, False, 0)
        elif "Time to Full" in battery_info and "charging" in state_text.lower():
            time_label = Gtk.Label(xalign=0)
            time_label.set_markup(f"<span weight='bold'>Full in:</span> {GLib.markup_escape_text(battery_info['Time to Full'])}")
            status_box.pack_end(time_label, False, False, 0)

        content_box.pack_start(status_box, False, False, 0)

        # Battery level bar
        level_bar = Gtk.LevelBar()
        level_bar.set_min_value(0.0)
        level_bar.set_max_value(100.0)
        level_bar.set_value(charge_percentage)
        level_bar.set_size_request(-1, 15)
        level_bar.set_hexpand(True)

        # Set custom level bar colors
        level_bar.add_offset_value("low", 20.0)
        level_bar.add_offset_value("high", 50.0)
        level_bar.add_offset_value("full", 90.0)

        # Style the level bar based on state
        level_bar_context = level_bar.get_style_context()
        if "charging" in state_text.lower():
            level_bar_context.add_class("charging")
        elif "fully-charged" in state_text.lower():
            level_bar_context.add_class("full")
        elif charge_percentage <= 20:
            level_bar_context.add_class("critical")

        content_box.pack_start(level_bar, False, False, 10)

        # Add separator before detailed tabs
        separator = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        separator.set_margin_top(5)
        separator.set_margin_bottom(15)
        content_box.pack_start(separator, False, False, 0)

        # Notebook with tabs
        notebook = Gtk.Notebook()

        # Create tabs for different categories
        self.add_info_tab(notebook, self.txt.battery_overview, battery_info, [
            "Charge", "State", "Capacity", "Technology",
            "Energy Rate", "Voltage"
        ])

        self.add_info_tab(notebook, self.txt.battery_details, battery_info, [
            "Energy", "Energy Empty", "Energy Full",
            "Energy Full Design", "Warning Level"
        ])

        content_box.pack_start(notebook, True, True, 0)

        # Add content to expander
        expander.add(content_box)

        # Log expand/collapse events
        def on_expander_toggled(widget, param):
            is_expanded = widget.get_expanded()
            # Store expanded state for this device
            device_id = battery.device_id
            self.expanded_batteries[device_id] = is_expanded

            if is_expanded:
                self.logging.log(LogLevel.Info, f"Expanded details for {title}")
            else:
                self.logging.log(LogLevel.Info, f"Collapsed details for {title}")

        expander.connect("notify::expanded", on_expander_toggled)

        # Add the expander to the card
        card.pack_start(expander, True, True, 0)

        return card

    def _get_battery_icon(self, charge_percentage, state_text):
        """Get appropriate battery icon based on charge and state."""
        icon_name = "battery-empty-symbolic"
        if charge_percentage > 10:
            icon_name = "battery-low-symbolic"
        if charge_percentage > 30:
            icon_name = "battery-good-symbolic"
        if charge_percentage > 60:
            icon_name = "battery-full-symbolic"

        if "charging" in state_text.lower():
            icon_name = "battery-good-charging-symbolic"

        return icon_name

    def add_info_tab(self, notebook, title, battery_info, fields):
        """Add a tab with styled grid of battery information."""
        grid = Gtk.Grid()
        grid.set_column_spacing(20)
        grid.set_row_spacing(12)
        grid.set_margin_top(15)
        grid.set_margin_bottom(15)
        grid.set_margin_start(15)
        grid.set_margin_end(15)

        row = 0
        for key in fields:
            if key in battery_info:
                key_label = Gtk.Label(xalign=0)
                key_label.set_markup(f"<b>{key}:</b>")
                grid.attach(key_label, 0, row, 1, 1)

                value_label = Gtk.Label(xalign=0)
                value_label.set_text(battery_info[key])
                value_label.set_hexpand(True)
                grid.attach(value_label, 1, row, 1, 1)
                row += 1

        # If there are no fields with data, show a message
        if row == 0:
            no_data_label = Gtk.Label()
            no_data_label.set_text("No data available")
            no_data_label.set_margin_top(20)
            no_data_label.set_margin_bottom(20)
            grid.attach(no_data_label, 0, 0, 2, 1)

        # Add tab
        tab_label = Gtk.Label(title)
        notebook.append_page(grid, tab_label)

    def refresh_battery_info(self, button=None, force: bool = False):
        """Refresh battery information using UPower with improved visual representation."""
        if button:
            self.logging.log(
                LogLevel.Info, "Manual refresh of battery information requested"
            )
            force = True

        active_mode = self.power_mode_dropdown.get_active_text()
        batteries = read_batteries(self.logging)
        signature = (
            active_mode,
            tuple(
                (battery.path, tuple(sorted(battery.fields.items())))
                for battery in batteries
            ),
        )
        if (
            not force
            and signature == self._battery_signature
            and self.content_box.get_children()
        ):
            return True
        self._battery_signature = signature

        for child in self.content_box.get_children():
            self.content_box.remove(child)

        # Add power mode selector with simpler style suitable for dark themes
        mode_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        mode_container.set_margin_top(10)
        mode_container.set_margin_bottom(15)

        # Power mode selector with streamlined buttons
        mode_selector = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        mode_selector.set_homogeneous(True)  # Make all buttons equal width

        mode_icons = {
            self.txt.battery_power_saving: "power-profile-power-saver-symbolic",
            self.txt.battery_balanced: "power-profile-balanced-symbolic",
            self.txt.battery_performance: "power-profile-performance-symbolic"
        }

        for mode, profile in self.power_modes.items():
            mode_button = Gtk.Button()

            # Button content
            button_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
            button_box.set_margin_top(8)
            button_box.set_margin_bottom(8)

            # Icon
            icon = Gtk.Image.new_from_icon_name(mode_icons.get(mode, "dialog-question-symbolic"), Gtk.IconSize.BUTTON)
            button_box.pack_start(icon, False, False, 0)

            # Label - only show text when there's enough space
            label = Gtk.Label(mode)
            button_box.pack_start(label, True, False, 0)

            mode_button.add(button_box)
            mode_button.connect("clicked", self.on_power_mode_button_clicked, mode)

            # First remove all style classes related to selection
            context = mode_button.get_style_context()
            context.remove_class("suggested-action")

            # Style active button
            if mode == active_mode:
                context.add_class("suggested-action")

            mode_selector.pack_start(mode_button, True, True, 0)

        mode_container.pack_start(mode_selector, False, False, 0)

        # Add power mode to content
        self.content_box.pack_start(mode_container, False, False, 0)

        # Add separator
        separator = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        self.content_box.pack_start(separator, False, False, 0)

        if not batteries:
            # Create styled "no battery" message
            no_battery_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            no_battery_box.set_halign(Gtk.Align.CENTER)
            no_battery_box.set_valign(Gtk.Align.CENTER)
            no_battery_box.set_margin_top(50)

            # Icon
            no_battery_icon = Gtk.Image.new_from_icon_name(
                "battery-missing-symbolic", Gtk.IconSize.DIALOG
            )
            no_battery_box.pack_start(no_battery_icon, False, False, 0)

            # Message
            no_battery_label = Gtk.Label()
            no_battery_label.set_markup(f"<span size='large'>{self.txt.battery_no_batteries}</span>")
            no_battery_box.pack_start(no_battery_label, False, False, 10)

            self.content_box.pack_start(no_battery_box, True, True, 0)
        else:
            # Create a container for battery cards
            batteries_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=15)
            batteries_container.set_halign(Gtk.Align.FILL)
            batteries_container.set_hexpand(True)

            # Title for batteries section
            batteries_title = Gtk.Label(xalign=0)
            batteries_title.set_markup(f"<span weight='bold' size='large'>{self.txt.battery_batteries}</span>")
            batteries_title.set_margin_top(5)
            batteries_title.set_margin_bottom(5)
            batteries_container.pack_start(batteries_title, False, False, 0)

            for battery in batteries:
                battery_card = self.create_battery_card(battery)
                batteries_container.pack_start(battery_card, False, False, 0)

            # Add battery container to the main content
            self.content_box.pack_start(batteries_container, False, False, 0)

        # Show all widgets
        self.content_box.show_all()

        # Update refresh time
        self.last_refresh_time = datetime.now()

        return True

    def on_power_mode_button_clicked(self, button, mode):
        """Handle click on power mode button."""
        # Disable all mode buttons while processing
        for child in button.get_parent().get_children():
            child.set_sensitive(False)

        # Find index of the selected mode
        if mode in self.power_modes:
            index = list(self.power_modes.keys()).index(mode)
            if index == self.power_mode_dropdown.get_active():
                # Selecting the current mode does not emit "changed", so
                # re-enable the buttons instead of leaving them disabled.
                for child in button.get_parent().get_children():
                    child.set_sensitive(True)
                return
            # Set the dropdown to this index (will trigger the "changed" signal)
            self.power_mode_dropdown.set_active(index)
        else:
            for child in button.get_parent().get_children():
                child.set_sensitive(True)

    def __load_gui(self, parent):
        self.set_margin_top(15)
        self.set_margin_bottom(15)
        self.set_margin_start(15)
        self.set_margin_end(15)
        self.set_hexpand(True)
        self.set_vexpand(True)

        self.parent = parent

        # Create header box with title and refresh button
        header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        header_box.set_hexpand(True)

        # Create title box with icon and label
        title_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

        # Add battery icon with hover animations
        battery_icon = Gtk.Image.new_from_icon_name(
            "battery-good-symbolic", Gtk.IconSize.DIALOG
        )
        ctx = battery_icon.get_style_context()
        ctx.add_class("battery-icon")

        def on_enter(widget, event):
            ctx.add_class("battery-icon-animate")

        def on_leave(widget, event):
            ctx.remove_class("battery-icon-animate")

        # Wrap in event box for hover detection
        icon_event_box = Gtk.EventBox()
        icon_event_box.add(battery_icon)
        icon_event_box.connect("enter-notify-event", on_enter)
        icon_event_box.connect("leave-notify-event", on_leave)

        title_box.pack_start(icon_event_box, False, False, 0)

        # Add title
        self.battery_label = Gtk.Label()
        self.battery_label.set_markup(
            f"<span weight='bold' size='large'>{self.txt.battery_title}</span>"
        )
        self.battery_label.set_halign(Gtk.Align.START)
        title_box.pack_start(self.battery_label, False, False, 0)

        header_box.pack_start(title_box, True, True, 0)

        # Add combined refresh/scan button with expandable animation
        self.refresh_button = Gtk.Button()
        self.refresh_button.set_valign(Gtk.Align.CENTER)
        self.refresh_btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.refresh_icon = Gtk.Image.new_from_icon_name("view-refresh-symbolic", Gtk.IconSize.BUTTON)
        self.refresh_label = Gtk.Label(label=getattr(self.txt, "refresh", "Refresh"))
        self.refresh_label.set_margin_start(5)
        self.refresh_btn_box.pack_start(self.refresh_icon, False, False, 0)
        
        # Animation controller
        self.refresh_revealer = Gtk.Revealer()
        self.refresh_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_RIGHT)
        self.refresh_revealer.set_transition_duration(150)
        self.refresh_revealer.add(self.refresh_label)
        self.refresh_revealer.set_reveal_child(False)
        self.refresh_btn_box.pack_start(self.refresh_revealer, False, False, 0)
        
        self.refresh_button.add(self.refresh_btn_box)
        refresh_tooltip = getattr(self.txt, "refresh_tooltip", "Refresh Info")
        self.refresh_button.set_tooltip_text(refresh_tooltip)
        self.refresh_button.connect("clicked", self.refresh_battery_info)
        
        # Hover behavior
        self.refresh_button.set_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.refresh_button.connect("enter-notify-event", self.on_refresh_enter)
        self.refresh_button.connect("leave-notify-event", self.on_refresh_leave)

        # Add refresh button to header
        header_box.pack_end(self.refresh_button, False, False, 0)
        self.pack_start(header_box, False, False, 0)


        # Create scrollable content
        self.scroll_window = Gtk.ScrolledWindow()
        self.scroll_window.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroll_window.set_vexpand(True)

        # Create main content box - store as instance variable to update later
        self.content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=15)
        self.content_box.set_margin_top(10)
        self.content_box.set_margin_bottom(10)
        self.content_box.set_margin_start(10)
        self.content_box.set_margin_end(10)
        self.content_box.set_hexpand(True)
        self.content_box.set_vexpand(True)

        # Power mode section (hidden as we'll create this dynamically)
        self.power_mode_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        self.power_mode_label = Gtk.Label(label="Select Power Mode:")
        self.power_mode_label.set_halign(Gtk.Align.START)
        self.power_mode_label.set_markup("<b>Select Power Mode:</b>")
        self.power_mode_box.pack_start(self.power_mode_label, False, False, 0)

        # Mode selection dropdown (hidden but functional for logic)
        self.dropdown_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self.dropdown_box.set_margin_top(5)
        # Note: The dropdown is not visible but set active in code to trigger mode change


    def on_refresh_enter(self, widget, event):
        alloc = widget.get_allocation()
        if (0 <= event.x <= alloc.width and 
            0 <= event.y <= alloc.height):
            self.refresh_revealer.set_reveal_child(True)
        return False
    
    def on_refresh_leave(self, widget, event):
        alloc = widget.get_allocation()
        if not (0 <= event.x <= alloc.width and 
               0 <= event.y <= alloc.height):
            self.refresh_revealer.set_reveal_child(False) 
        return False