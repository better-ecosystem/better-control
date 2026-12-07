#!/usr/bin/env sh
# Install, update, or uninstall Better Control.
clear
printf '\033[32mBetter Control Manager\033[0m\n'
printf 'your version : \033[34m7.0.0\033[0m\n'
echo " "
printf 'This script is still under development. If you find an error, open an issue at \033[31m\033[1mhttps://github.com/better-ecosystem/better-control/issues\033[0m\n'
echo " "

set -eu

REPO_URL="https://github.com/better-ecosystem/better-control.git"
PREFIX="${PREFIX:-/usr}"
TMP_DIR=""

cleanup() {
  if [ -n "$TMP_DIR" ] && [ -d "$TMP_DIR" ]; then
    rm -rf "$TMP_DIR"
  fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM

install_from_source() {
  TMP_DIR="$(mktemp -d)"
  git clone --depth 1 "$REPO_URL" "$TMP_DIR/better-control"
  (cd "$TMP_DIR/better-control" && sudo make install)
  cleanup
  TMP_DIR=""
  printf '\033[1m\033[4m✅ Installation complete. Run Better Control with '\''better-control'\'' or from your app launcher.\033[0m\n'
}

uninstall_from_source() {
  sudo rm -rf "${PREFIX}/share/better-control"
  sudo rm -f "${PREFIX}/bin/better-control" "${PREFIX}/bin/control" "${PREFIX}/bin/betterctl"
  sudo rm -f "${PREFIX}/share/applications/better-control.desktop"
  printf '\033[1m\033[4m✅ Uninstallation complete.\033[0m\n'
}

install_arch() {
  TMP_DIR="$(mktemp -d)"
  git clone --depth 1 https://aur.archlinux.org/better-control-git.git "$TMP_DIR/better-control-git"
  (cd "$TMP_DIR/better-control-git" && makepkg -si --noconfirm)
  cleanup
  TMP_DIR=""
  printf '\033[1m\033[4m✅ Installation complete. Run Better Control with '\''better-control'\'' or from your app launcher.\033[0m\n'
}

install_debian() {
  echo "⬇️ Installing dependencies for Debian-based systems..."
  sudo apt update
  sudo apt install -y libgtk-3-dev network-manager bluez bluez-tools pulseaudio-utils \
    brightnessctl python3-gi python3-dbus python3 power-profiles-daemon gammastep \
    python3-qrcode python3-setproctitle python3-pil usbguard
  clear
  install_from_source
}

install_fedora() {
  echo "⬇️ Installing dependencies for Fedora-based systems..."
  sudo dnf install -y gtk3 NetworkManager bluez pulseaudio-utils \
    python3-gobject python3-dbus python3 power-profiles-daemon \
    gammastep python3-qrcode python3-setproctitle python3-pillow \
    usbguard brightnessctl make --allowerasing
  clear
  install_from_source
}

install_void() {
  echo "⬇️ Installing dependencies for Void Linux..."
  sudo xbps-install -Sy NetworkManager pulseaudio-utils brightnessctl \
    python3-gobject python3-dbus python3 power-profiles-daemon gammastep \
    python3-qrcode gtk+3 bluez python3-Pillow usbguard python3-setproctitle
  clear
  install_from_source
}

install_alpine() {
  echo "⬇️ Installing dependencies for Alpine Linux..."
  sudo apk add gtk3 networkmanager bluez bluez-utils pulseaudio-utils brightnessctl \
    py3-gobject py3-dbus python3 power-profiles-daemon gammastep py3-qrcode \
    py3-setproctitle py3-setuptools gcc musl-dev python3-dev py3-pillow
  clear
  install_from_source
}

install_opensuse() {
  echo "⬇️ Installing dependencies for openSUSE Tumbleweed..."
  sudo zypper --non-interactive install -y gtk3-devel NetworkManager bluez \
    pulseaudio-utils brightnessctl python3-gobject python3-dbus-python python3 \
    power-profiles-daemon gammastep python3-qrcode python3-setproctitle \
    python3-Pillow usbguard make
  clear
  install_from_source
}

uninstall_arch() {
  echo "Uninstalling better-control-git on Arch Linux..."
  sudo pacman -R --noconfirm better-control-git
  printf '\033[1m\033[4m✅ Uninstallation complete.\033[0m\n'
}

detect_os() {
  if [ -f /etc/os-release ]; then
    . /etc/os-release
    echo "$ID"
  else
    echo "unknown"
  fi
}

confirm() {
  while true; do
    printf '%s [y/n]: ' "$1"
    read -r yn
    case $yn in
    [Yy]*) return 0 ;;
    [Nn]*) return 1 ;;
    *) echo "Please answer yes or no." ;;
    esac
  done
}

printf '\033[1mDo you want to install, uninstall, or update Better Control?\033[0m\n'
printf '\033[32m 0) Install\033[0m\n'
printf '\033[32m 1) Uninstall\033[0m\n'
printf '\033[32m 2) Update\033[0m\n'
printf '\033[3myour answer:\033[0m\n'
read -r choice

detect_os_id="$(detect_os)"

case "$choice" in
0 | i | I | install)
  echo "Starting installation..."
  case "$detect_os_id" in
  arch | endeavouros | manjaro | garuda | cachyos | archarm | omarchy) install_arch ;;
  debian | ubuntu | linuxmint | pop) install_debian ;;
  fedora | rhel) install_fedora ;;
  void) install_void ;;
  alpine) install_alpine ;;
  opensuse-tumbleweed | opensuse | opensuse-leap | suse | sles) install_opensuse ;;
  nixos)
    echo "❄️ Detected NixOS. Use the community flake:"
    echo "https://github.com/Rishabh5321/better-control-flake"
    ;;
  *)
    echo "❌ Unsupported distro: $detect_os_id. Please open an issue on GitHub."
    exit 1
    ;;
  esac
  ;;
1 | u | U | uninstall)
  echo "You chose to uninstall Better Control."
  if confirm "Are you sure you want to uninstall?"; then
    case "$detect_os_id" in
    arch | endeavouros | manjaro | garuda) uninstall_arch ;;
    *) uninstall_from_source ;;
    esac
  else
    echo "❌ Uninstallation cancelled."
  fi
  ;;
2 | update | Update)
  echo "Starting update..."
  case "$detect_os_id" in
  arch | endeavouros | manjaro | garuda)
    uninstall_arch
    install_arch
    ;;
  debian | ubuntu | linuxmint | pop)
    uninstall_from_source
    install_debian
    ;;
  fedora | rhel)
    uninstall_from_source
    install_fedora
    ;;
  void)
    uninstall_from_source
    install_void
    ;;
  alpine)
    uninstall_from_source
    install_alpine
    ;;
  opensuse-tumbleweed | opensuse | opensuse-leap | suse | sles)
    uninstall_from_source
    install_opensuse
    ;;
  nixos)
    echo "❄️ Detected NixOS. Use the community flake:"
    echo "https://github.com/Rishabh5321/better-control-flake"
    ;;
  *)
    echo "❌ Unsupported distro: $detect_os_id. Please open an issue on GitHub."
    exit 1
    ;;
  esac
  echo "✅ Update complete."
  ;;
*)
  echo "Invalid choice. Please run the script again."
  exit 1
  ;;
esac
