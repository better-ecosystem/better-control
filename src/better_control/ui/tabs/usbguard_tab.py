#!/usr/bin/env python3
"""USBGuard device management tab."""

from __future__ import annotations

import threading

import gi  # type: ignore

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # type: ignore

from better_control.config.hidden_devices import HiddenDevices
from better_control.core.logger import LogLevel
from better_control.services.usbguard import (
    USBDevice,
    USBGuardError,
    allow_device,
    block_device,
    grant_permissions,
    installed,
    list_devices,
    policy_text,
    service_active,
    set_service_running,
)


def _escape(value: object) -> str:
    return GLib.markup_escape_text(str(value))


class USBGuardTab(Gtk.Box):
    def __init__(self, logging, txt):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.logging = logging
        self.txt = txt
        self.hidden_devices = HiddenDevices(logging)

        self.is_visible = False
        self._destroyed = False
        self._refresh_running = False
        self._operation_running = False
        self._service_busy = False
        self._refresh_source = None
        self._service_handler_id = None

        self.set_margin_start(10)
        self.set_margin_end(10)
        self.set_margin_top(10)
        self.set_margin_bottom(10)

        self._build_ui()
        self.connect("destroy", self.on_destroy)
        self.connect("map", self.on_mapped)
        self.connect("unmap", self.on_unmapped)
        self.connect("key-press-event", self.on_key_press)

        self._refresh_source = GLib.timeout_add_seconds(5, self._auto_refresh)
        self.refresh_devices()

    def _build_ui(self) -> None:
        header_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)

        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        usb_icon = Gtk.Image.new_from_icon_name(
            "drive-removable-media-symbolic", Gtk.IconSize.DIALOG
        )
        context = usb_icon.get_style_context()
        context.add_class("usb-icon")

        icon_event_box = Gtk.EventBox()
        icon_event_box.add(usb_icon)
        icon_event_box.connect(
            "enter-notify-event",
            lambda *_: context.add_class("usb-icon-animate"),
        )
        icon_event_box.connect(
            "leave-notify-event",
            lambda *_: context.remove_class("usb-icon-animate"),
        )
        top_row.pack_start(icon_event_box, False, False, 0)

        title = Gtk.Label()
        title.set_markup(
            f"<span weight='bold' size='large'>{_escape(getattr(self.txt, 'usbguard_title', 'USBGuard'))}</span>"
        )
        title.set_halign(Gtk.Align.START)
        top_row.pack_start(title, False, False, 0)

        self.status_indicator = Gtk.Label()
        self.status_indicator.set_margin_start(10)
        top_row.pack_start(self.status_indicator, False, False, 0)
        top_row.pack_start(Gtk.Box(), True, True, 0)

        self.refresh_button = Gtk.Button()
        self.refresh_button.set_valign(Gtk.Align.CENTER)
        self.refresh_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self.refresh_icon = Gtk.Image.new_from_icon_name(
            "view-refresh-symbolic", Gtk.IconSize.BUTTON
        )
        self.refresh_spinner = Gtk.Spinner()
        self.refresh_label = Gtk.Label(
            label=getattr(self.txt, "usbguard_refresh", "Refresh")
        )

        revealer = Gtk.Revealer()
        revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_RIGHT)
        revealer.set_transition_duration(150)
        revealer.add(self.refresh_label)
        revealer.set_reveal_child(False)

        self.refresh_box.pack_start(self.refresh_icon, False, False, 0)
        self.refresh_box.pack_start(self.refresh_spinner, False, False, 0)
        self.refresh_box.pack_start(revealer, False, False, 0)
        self.refresh_button.add(self.refresh_box)
        self.refresh_button.set_tooltip_text(
            getattr(self.txt, "refresh_tooltip", "Refresh and scan for devices")
        )
        self.refresh_button.connect("clicked", self.refresh_devices)
        self.refresh_button.set_events(
            Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK
        )
        self.refresh_button.connect(
            "enter-notify-event",
            lambda *_: revealer.set_reveal_child(True),
        )
        self.refresh_button.connect(
            "leave-notify-event",
            lambda *_: revealer.set_reveal_child(False),
        )
        top_row.pack_end(self.refresh_button, False, False, 0)
        header_box.pack_start(top_row, False, False, 0)

        bottom_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        bottom_row.set_margin_top(14)
        bottom_row.set_margin_start(3)
        bottom_row.set_margin_end(3)

        status_title = Gtk.Label()
        status_title.set_markup("<b>USBGuard Status</b>")
        status_title.set_halign(Gtk.Align.START)
        status_title.set_margin_start(10)
        bottom_row.pack_start(status_title, False, False, 0)
        bottom_row.pack_start(Gtk.Box(), True, True, 0)

        self.power_switch = Gtk.Switch()
        self.power_switch.set_margin_end(10)
        self._service_handler_id = self.power_switch.connect(
            "notify::active", self.on_power_switched
        )
        bottom_row.pack_end(self.power_switch, False, False, 0)
        header_box.pack_start(bottom_row, False, False, 0)
        self.pack_start(header_box, False, False, 0)

        self.status_label = Gtk.Label()
        self.status_label.set_line_wrap(True)
        self.status_label.set_xalign(0)
        self.pack_start(self.status_label, False, False, 0)

        self.device_list = Gtk.ListBox()
        self.device_list.set_selection_mode(Gtk.SelectionMode.NONE)
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.add(self.device_list)
        self.pack_start(scrolled, True, True, 0)

        button_box = Gtk.Box(spacing=10)
        self.manage_button = Gtk.Button(
            label=getattr(self.txt, "usbguard_manage", "Manage Devices")
        )
        self.manage_button.connect("clicked", self.show_manage_dialog)
        button_box.pack_start(self.manage_button, False, False, 0)

        self.policy_button = Gtk.Button(label=getattr(self.txt, "policy", "View Policy"))
        self.policy_button.connect("clicked", self.show_policy_dialog)
        button_box.pack_start(self.policy_button, False, False, 0)
        self.pack_end(button_box, False, False, 0)

    def on_mapped(self, widget) -> None:
        self.is_visible = True

    def on_unmapped(self, widget) -> None:
        self.is_visible = False

    def on_destroy(self, widget) -> None:
        self._destroyed = True
        if self._refresh_source is not None:
            GLib.source_remove(self._refresh_source)
            self._refresh_source = None

    def _auto_refresh(self):
        if self.is_visible and not self._refresh_running:
            self.refresh_devices()
        return True

    def on_key_press(self, widget, event):
        blocked = (
            Gdk.ModifierType.CONTROL_MASK
            | Gdk.ModifierType.MOD1_MASK
            | Gdk.ModifierType.SUPER_MASK
        )
        if event.state & blocked:
            return False
        if event.keyval not in (Gdk.KEY_r, Gdk.KEY_R):
            return False
        if not self.power_switch.get_active():
            self.logging.log(LogLevel.Info, "USBGuard is not running, cannot refresh")
            return True
        self.refresh_devices()
        return True

    def refresh_devices(self, widget=None) -> None:
        if self._refresh_running or self._destroyed:
            return
        self._refresh_running = True
        if widget is not None:
            self._set_refreshing(True)

        def worker() -> None:
            state = {
                "installed": installed(),
                "active": False,
                "devices": [],
                "error": None,
            }
            if state["installed"]:
                try:
                    state["active"] = service_active(self.logging)
                    if state["active"]:
                        state["devices"] = list_devices(self.logging)
                except USBGuardError as error:
                    state["error"] = str(error)
            GLib.idle_add(self._apply_refresh, state, widget is not None)

        threading.Thread(target=worker, daemon=True).start()

    def _set_refreshing(self, refreshing: bool) -> None:
        self.refresh_icon.set_visible(not refreshing)
        self.refresh_spinner.set_visible(refreshing)
        if refreshing:
            self.refresh_spinner.start()
        else:
            self.refresh_spinner.stop()

    def _apply_refresh(self, state: dict, manual: bool):
        if self._destroyed:
            return False
        self._refresh_running = False
        if manual:
            self._set_refreshing(False)

        self._set_switch(state["active"])
        if state["active"]:
            self.status_indicator.set_markup(
                f"<span foreground='green'>● {_escape(getattr(self.txt, 'usbguard_active', 'Active'))}</span>"
            )
        else:
            color = "red" if state["installed"] else "orange"
            label = getattr(self.txt, "usbguard_inactive", "Inactive")
            self.status_indicator.set_markup(
                f"<span foreground='{color}'>○ {_escape(label)}</span>"
            )

        self.status_label.set_text("")
        if not state["installed"]:
            self.show_error(_escape(getattr(self.txt, "usbguard_not_installed", "USBGuard not installed")))
            return False
        if state["error"]:
            self._show_query_error(state["error"])
            return False
        if not state["active"]:
            self.show_error(_escape(getattr(self.txt, "usbguard_not_running", "USBGuard service not running")))
            return False

        visible = [device for device in state["devices"] if not self.hidden_devices.contains(device.id)]
        if not visible:
            self.show_error(_escape(getattr(self.txt, "no_devices", "No USB devices connected")))
            return False

        self._render_devices(visible)
        return False

    def _set_switch(self, active: bool) -> None:
        if self._service_handler_id is not None:
            self.power_switch.handler_block(self._service_handler_id)
        self.power_switch.set_active(active)
        if self._service_handler_id is not None:
            self.power_switch.handler_unblock(self._service_handler_id)

    def _show_query_error(self, error: str) -> None:
        self.logging.log(LogLevel.Error, f"USBGuard query failed: {error}")
        lowered = error.lower()
        if "permission" in lowered or "not permitted" in lowered or "access denied" in lowered:
            self.show_error_with_permission_button()
        else:
            self.show_error(
                f"{_escape(getattr(self.txt, 'usbguard_error', 'Error accessing USBGuard'))}\n\n{_escape(error)}"
            )

    def _render_devices(self, devices: list[USBDevice]) -> None:
        self._clear_list()
        for device in devices:
            self.device_list.add(self._device_row(device))
        self.device_list.show_all()

    def _device_row(self, device: USBDevice) -> Gtk.ListBoxRow:
        row = Gtk.ListBoxRow()
        row.set_margin_start(5)
        row.set_margin_end(5)
        row.set_margin_top(2)
        row.set_margin_bottom(2)

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        box.set_margin_start(10)
        box.set_margin_end(10)
        box.set_margin_top(5)
        box.set_margin_bottom(5)

        icon = Gtk.Image.new_from_icon_name(
            self._device_icon(device.name), Gtk.IconSize.SMALL_TOOLBAR
        )
        icon.set_margin_end(10)
        box.pack_start(icon, False, False, 0)

        info_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        name_label = Gtk.Label()
        name_label.set_markup(f"<b>{_escape(device.name)}</b>")
        name_label.set_halign(Gtk.Align.START)
        name_label.set_xalign(0)
        info_box.pack_start(name_label, False, False, 0)

        status_colors = {"allow": "green", "block": "red", "reject": "orange"}
        status_labels = {
            "allow": getattr(self.txt, "allowed", "Allowed"),
            "block": getattr(self.txt, "blocked", "Blocked"),
            "reject": getattr(self.txt, "rejected", "Rejected"),
        }
        status = device.status.lower()
        status_label = Gtk.Label()
        status_label.set_markup(
            f"<span foreground='{status_colors.get(status, 'gray')}'>"
            f"{_escape(status_labels.get(status, device.status))}</span>"
        )
        status_label.set_halign(Gtk.Align.START)
        status_label.set_xalign(0)
        info_box.pack_start(status_label, False, False, 0)

        details = f"ID: {device.id}"
        if device.serial:
            details += f"  •  Serial: {device.serial}"
        details_label = Gtk.Label()
        details_label.set_markup(f"<small>{_escape(details)}</small>")
        details_label.set_halign(Gtk.Align.START)
        details_label.set_xalign(0)
        details_label.set_selectable(True)
        info_box.pack_start(details_label, False, False, 0)
        box.pack_start(info_box, True, True, 0)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        if status == "block":
            actions.pack_start(
                self._action_button(
                    "emblem-ok-symbolic",
                    getattr(self.txt, "allow", "Allow"),
                    self.on_allow_device,
                    device.id,
                ),
                False,
                False,
                0,
            )
            actions.pack_start(
                self._action_button(
                    "emblem-default-symbolic",
                    getattr(self.txt, "permanent_allow", "Permanently Allow"),
                    self.on_permanent_allow_device,
                    device.id,
                    getattr(self.txt, "permanent_allow_tooltip", ""),
                ),
                False,
                False,
                0,
            )
        else:
            actions.pack_start(
                self._action_button(
                    "action-unavailable-symbolic",
                    getattr(self.txt, "block", "Block"),
                    self.on_block_device,
                    device.id,
                ),
                False,
                False,
                0,
            )

        box.pack_end(actions, False, False, 0)
        row.add(box)
        return row

    @staticmethod
    def _device_icon(name: str) -> str:
        lowered = name.lower()
        if "keyboard" in lowered:
            return "input-keyboard-symbolic"
        if "mouse" in lowered:
            return "input-mouse-symbolic"
        if "storage" in lowered or "disk" in lowered:
            return "drive-harddisk-symbolic"
        if "audio" in lowered or "headphone" in lowered:
            return "audio-headphones-symbolic"
        if "network" in lowered:
            return "network-wired-symbolic"
        if "printer" in lowered:
            return "printer-symbolic"
        if "camera" in lowered:
            return "camera-web-symbolic"
        return "drive-removable-media-symbolic"

    def _action_button(
        self,
        icon_name: str,
        label: str,
        callback,
        device_id: str,
        tooltip: str = "",
    ) -> Gtk.Button:
        button = Gtk.Button()
        content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        content.pack_start(
            Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.SMALL_TOOLBAR),
            False,
            False,
            0,
        )
        revealer = Gtk.Revealer()
        revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_RIGHT)
        revealer.set_transition_duration(150)
        revealer.add(Gtk.Label(label=label))
        revealer.set_reveal_child(False)
        content.pack_start(revealer, False, False, 0)
        button.add(content)
        button.set_tooltip_text(tooltip or label)
        button.set_events(
            Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK
        )
        button.connect(
            "enter-notify-event",
            lambda *_: revealer.set_reveal_child(True),
        )
        button.connect(
            "leave-notify-event",
            lambda *_: revealer.set_reveal_child(False),
        )
        button.connect("clicked", callback, device_id)
        return button

    def _run_device_operation(self, operation, device_id: str, success_message: str) -> None:
        if self._operation_running:
            return
        self._operation_running = True
        self.status_label.set_markup(
            f"<i>{_escape(getattr(self.txt, 'usbguard_working', 'Working…'))}</i>"
        )

        def worker() -> None:
            success = operation(device_id, self.logging)
            GLib.idle_add(self._finish_device_operation, success, success_message)

        threading.Thread(target=worker, daemon=True).start()

    def _finish_device_operation(self, success: bool, message: str):
        if self._destroyed:
            return False
        self._operation_running = False
        if success:
            self.logging.log(LogLevel.Info, message)
            self.refresh_devices()
        else:
            self.show_error(_escape(getattr(self.txt, "operation_failed", "Operation failed")))
        return False

    def on_allow_device(self, widget, device_id: str) -> None:
        self._run_device_operation(
            lambda value, logger: allow_device(value, logger, permanent=False),
            device_id,
            f"Temporarily allowed USB device {device_id}",
        )

    def on_permanent_allow_device(self, widget, device_id: str) -> None:
        self._run_device_operation(
            lambda value, logger: allow_device(value, logger, permanent=True),
            device_id,
            f"Permanently allowed USB device {device_id}",
        )

    def on_block_device(self, widget, device_id: str) -> None:
        def operation(value: str, logger) -> bool:
            success = block_device(value, logger, permanent=True)
            if success:
                self.hidden_devices.remove(value)
            return success

        self._run_device_operation(
            operation,
            device_id,
            f"Permanently blocked USB device {device_id}",
        )

    def show_manage_dialog(self, widget) -> None:
        try:
            devices = list_devices(self.logging)
        except USBGuardError as error:
            self.show_error(f"{_escape(getattr(self.txt, 'policy_error', 'Failed to load devices'))}\n\n{_escape(error)}")
            return

        missing = [
            device_id
            for device_id in self.hidden_devices
            if not any(device.id == device_id for device in devices)
        ]
        for device_id in missing:
            devices.append(USBDevice(device_id, "hidden", "hidden (disconnected)"))

        if not devices:
            self.show_error(_escape(getattr(self.txt, "no_devices", "No USB devices connected")))
            return

        dialog = Gtk.Dialog(
            title=getattr(self.txt, "usbguard_manage_title", "Manage Device Visibility"),
            parent=self.get_toplevel(),
            flags=Gtk.DialogFlags.MODAL,
        )
        dialog.add_button(
            getattr(self.txt, "usbguard_done", "Done"), Gtk.ResponseType.OK
        )

        content = dialog.get_content_area()
        content.set_spacing(10)
        content.set_margin_start(10)
        content.set_margin_end(10)
        content.set_margin_top(10)
        content.set_margin_bottom(10)

        help_label = Gtk.Label(
            label=getattr(
                self.txt,
                "usbguard_manage_help",
                "Uncheck a device to hide it from the main list.",
            )
        )
        help_label.set_xalign(0)
        content.pack_start(help_label, False, False, 0)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        listbox = Gtk.ListBox()
        listbox.set_selection_mode(Gtk.SelectionMode.NONE)

        for device in devices:
            row = Gtk.ListBoxRow()
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            box.set_margin_start(10)
            box.set_margin_end(10)
            box.set_margin_top(5)
            box.set_margin_bottom(5)

            check = Gtk.CheckButton()
            check.set_active(not self.hidden_devices.contains(device.id))
            check.connect(
                "toggled",
                lambda button, device_id=device.id: self.on_device_toggled(
                    button, not button.get_active(), device_id
                ),
            )
            box.pack_start(check, False, False, 0)

            label = Gtk.Label(label=device.name)
            label.set_halign(Gtk.Align.START)
            box.pack_start(label, True, True, 0)

            row.add(box)
            listbox.add(row)

        scrolled.add(listbox)
        content.pack_start(scrolled, True, True, 0)
        dialog.set_default_size(500, 400)
        dialog.show_all()
        dialog.run()
        dialog.destroy()
        self.refresh_devices()

    def on_device_toggled(self, button, should_hide: bool, device_id: str) -> None:
        if should_hide:
            if self.hidden_devices.add(device_id):
                self.logging.log(LogLevel.Info, f"Hidden USB device {device_id}")
            else:
                self.logging.log(LogLevel.Error, f"Could not hide USB device {device_id}")
        else:
            if self.hidden_devices.remove(device_id):
                self.logging.log(LogLevel.Info, f"Unhid USB device {device_id}")
            else:
                self.logging.log(LogLevel.Error, f"Could not unhide USB device {device_id}")

    def show_policy_dialog(self, widget) -> None:
        try:
            text = policy_text(self.logging)
        except USBGuardError as error:
            self.show_error(
                f"{_escape(getattr(self.txt, 'policy_error', 'Failed to load policy'))}\n\n{_escape(error)}"
            )
            return

        dialog = Gtk.Dialog(
            title=getattr(self.txt, "usbguard_policy_title", "USBGuard Policy"),
            parent=self.get_toplevel(),
            flags=Gtk.DialogFlags.MODAL,
        )
        dialog.add_button(
            getattr(self.txt, "usbguard_close", "Close"), Gtk.ResponseType.CLOSE
        )

        textview = Gtk.TextView()
        textview.set_editable(False)
        textview.set_cursor_visible(False)
        textview.set_monospace(True)
        textview.get_buffer().set_text(text)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scrolled.add(textview)

        content = dialog.get_content_area()
        content.pack_start(scrolled, True, True, 0)
        content.set_margin_start(10)
        content.set_margin_end(10)
        content.set_margin_top(10)
        content.set_margin_bottom(10)
        dialog.set_default_size(600, 400)
        dialog.show_all()
        dialog.run()
        dialog.destroy()

    def show_error(self, message: str) -> None:
        self._clear_list()
        label = Gtk.Label()
        label.set_markup(message)
        label.set_line_wrap(True)
        label.set_selectable(True)
        label.set_use_markup(True)
        label.set_halign(Gtk.Align.START)
        label.set_valign(Gtk.Align.START)
        label.set_xalign(0)
        label.set_yalign(0)
        label.set_margin_top(10)
        label.set_margin_bottom(10)
        label.set_margin_start(10)
        label.set_margin_end(10)
        label.set_max_width_chars(80)
        label.set_track_visited_links(True)
        self.device_list.add(label)
        self.device_list.show_all()

    def show_error_with_permission_button(self) -> None:
        self._clear_list()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_margin_top(10)
        box.set_margin_bottom(10)
        box.set_margin_start(10)
        box.set_margin_end(10)

        label = Gtk.Label()
        label.set_markup(
            "<b>USBGuard permission required</b>\n\n"
            "Better Control needs access to the USBGuard IPC interface. "
            "The bundled helper adds your user to the <tt>usbguard</tt> group "
            "and updates the daemon configuration.\n\n"
            "You will need to log out and back in afterwards."
        )
        label.set_line_wrap(True)
        label.set_selectable(True)
        label.set_use_markup(True)
        label.set_halign(Gtk.Align.START)
        label.set_xalign(0)
        label.set_max_width_chars(80)
        box.pack_start(label, False, False, 0)

        button = Gtk.Button(
            label=getattr(
                self.txt, "usbguard_grant_permission", "Grant permission"
            )
        )
        button.connect("clicked", self.on_grant_permissions)
        box.pack_start(button, False, False, 0)

        self.device_list.add(box)
        self.device_list.show_all()

    def on_grant_permissions(self, widget) -> None:
        if self._operation_running:
            return
        self._operation_running = True
        self.status_label.set_markup(
            f"<i>{_escape(getattr(self.txt, 'usbguard_working', 'Working…'))}</i>"
        )

        def worker() -> None:
            success = grant_permissions(self.logging)
            GLib.idle_add(self._finish_permission_grant, success)

        threading.Thread(target=worker, daemon=True).start()

    def _finish_permission_grant(self, success: bool):
        if self._destroyed:
            return False
        self._operation_running = False
        self.status_label.set_text("")
        if success:
            self.show_error(
                _escape(
                    getattr(
                        self.txt,
                        "usbguard_permission_granted",
                        "Permission granted. Log out and back in to apply the group change.",
                    )
                )
            )
        else:
            self.show_error_with_permission_button()
        return False

    def on_power_switched(self, switch, gparam) -> None:
        if self._service_busy:
            return
        running = switch.get_active()
        self._service_busy = True
        switch.set_sensitive(False)

        def worker() -> None:
            success = set_service_running(running, self.logging)
            GLib.idle_add(self._finish_service_change, success)

        threading.Thread(target=worker, daemon=True).start()

    def _finish_service_change(self, success: bool):
        if self._destroyed:
            return False
        self._service_busy = False
        self.power_switch.set_sensitive(True)
        if not success:
            self.logging.log(LogLevel.Error, "Could not change USBGuard service state")
        self.refresh_devices()
        return False

    def _clear_list(self) -> None:
        for child in self.device_list.get_children():
            self.device_list.remove(child)
