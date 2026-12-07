#!/usr/bin/env sh
#############################
# Run by the "grant permission" button in the USBGuard tab.
#############################

set -eu

echo "=== USBGuard Permission Setup ==="
echo "This will configure your system to allow USBGuard access."

if [ "$(id -u)" -ne 0 ]; then
    echo "Please run this script with sudo or as root." >&2
    exit 1
fi

# Determine the invoking user (pkexec, sudo, and plain root are supported).
if [ -n "${PKEXEC_UID:-}" ]; then
    USER_NAME="$(id -nu "$PKEXEC_UID")"
elif [ -n "${SUDO_USER:-}" ]; then
    USER_NAME="$SUDO_USER"
else
    USER_NAME="$(logname 2>/dev/null || id -un)"
fi

if [ -z "$USER_NAME" ] || [ "$USER_NAME" = "root" ]; then
    echo "Could not determine the invoking user." >&2
    echo "Run this through Better Control or with sudo from your user account." >&2
    exit 1
fi
echo "Configuring USBGuard for user: $USER_NAME"

if grep -q "^usbguard:" /etc/group; then
    echo "usbguard group already exists."
else
    echo "Creating usbguard group..."
    groupadd usbguard
fi

echo "Adding $USER_NAME to usbguard group..."
if command -v usermod >/dev/null 2>&1; then
    usermod -aG usbguard "$USER_NAME"
elif command -v adduser >/dev/null 2>&1; then
    adduser "$USER_NAME" usbguard
else
    echo "Neither usermod nor adduser is available; add the user to the usbguard group manually." >&2
fi

UDEV_RULE_FILE="/etc/udev/rules.d/99-usbguard.rules"
RULE='SUBSYSTEM=="usb", MODE="0660", TAG+="uaccess"'

if [ -f "$UDEV_RULE_FILE" ]; then
    if grep -Fxq "$RULE" "$UDEV_RULE_FILE"; then
        echo "udev rule already present."
    else
        echo "$RULE" >> "$UDEV_RULE_FILE"
    fi
else
    echo "$RULE" > "$UDEV_RULE_FILE"
fi

CONF_FILE="/etc/usbguard/usbguard-daemon.conf"
if [ ! -f "$CONF_FILE" ]; then
    echo "USBGuard configuration not found at $CONF_FILE" >&2
    exit 1
fi

modify_conf_entry() {
    key="$1"
    value="$2"
    if grep -q "^$key=" "$CONF_FILE"; then
        if grep -q "^$key=.*$value" "$CONF_FILE"; then
            echo "$key already includes $value."
        else
            sed -i "s/^$key=/&$value /" "$CONF_FILE"
        fi
    else
        echo "$key=$value" >> "$CONF_FILE"
    fi
}

modify_conf_entry "IPCAllowedUsers" "$USER_NAME"
modify_conf_entry "IPCAllowedGroups" "usbguard"

echo "Reloading udev rules..."
if command -v udevadm >/dev/null 2>&1; then
    udevadm control --reload-rules || true
fi

echo "Restarting USBGuard service..."
if command -v systemctl >/dev/null 2>&1; then
    systemctl restart usbguard
elif command -v rc-service >/dev/null 2>&1; then
    rc-service usbguard restart
fi

echo
echo "USBGuard setup complete for user '$USER_NAME'."
echo "Please log out and back in for group changes to take effect."
echo "You may need to reconnect USB devices after setup."
