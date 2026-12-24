#!/usr/bin/env bash
# Berry OS — Idempotent Wayland Desktop Installer & Config Symlinker
# Supports Raspberry Pi OS / Debian ARM64 (Bookworm & Trixie).
# Safe to run as `sudo ./install.sh` or `./install.sh`.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ "$(id -u)" -eq 0 ]; then
    SUDO=""
    TARGET_USER="${SUDO_USER:-$(logname 2>/dev/null || echo root)}"
else
    SUDO="sudo"
    TARGET_USER="$USER"
fi

TARGET_HOME="$(getent passwd "$TARGET_USER" | cut -d: -f6)"
if [ -z "$TARGET_HOME" ] || [ ! -d "$TARGET_HOME" ]; then
    echo "ERROR: Could not resolve home directory for user '$TARGET_USER'" >&2
    exit 1
fi

run_as_user() {
    if [ "$(id -u)" -eq 0 ] && [ "$TARGET_USER" != "root" ]; then
        sudo -u "$TARGET_USER" -H "$@"
    else
        "$@"
    fi
}

echo "[1/6] Installing native Wayland stack & system backends (zero X11/Snap bloat)..."
$SUDO apt-get update

CORE_PACKAGES=(
    labwc
    greetd
    waybar
    fuzzel
    mako-notifier
    foot
    swaybg
    wlr-randr
    kanshi
    wayvnc
    thunar
    thunar-volman
    gvfs-backends
    udisks2
    lxpolkit
    xwayland
    dbus-user-session
    network-manager
    wireless-tools
    rfkill
    bluez
    pulseaudio-utils
    brightnessctl
    wl-clipboard
    grim
    slurp
    wtype
    flatpak
    polkitd
    papirus-icon-theme
    adwaita-icon-theme
    fonts-inter
    fonts-jetbrains-mono
    python3
    python3-gi
    python3-pip
    python3-setuptools
    python3-wheel
    gir1.2-gtk-4.0
    gpiod
)
$SUDO apt-get install -y "${CORE_PACKAGES[@]}"

# Optional packages that vary between Debian Bookworm and Trixie
for opt_pkg in wvkbd fonts-manrope wireplumber pipewire-pulse chromium firefox-esr; do
    if apt-cache show "$opt_pkg" >/dev/null 2>&1; then
        $SUDO apt-get install -y "$opt_pkg" || true
    fi
done

echo "[2/6] Backing up existing user configs and creating modular symlinks in ${TARGET_HOME}/.config..."
TIMESTAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP_DIR="${TARGET_HOME}/.config/berry-backup-${TIMESTAMP}"
BACKUP_CREATED=0

run_as_user mkdir -p "${TARGET_HOME}/.config" \
                     "${TARGET_HOME}/.config/berry" \
                     "${TARGET_HOME}/.local/share/themes/BerryDark/openbox-3" \
                     "${TARGET_HOME}/.cache/berry"

link_config() {
    local src="$1"
    local dst="$2"
    if [ -L "$dst" ]; then
        local cur
        cur="$(readlink "$dst" || true)"
        if [ "$cur" = "$src" ]; then
            return 0
        fi
        run_as_user rm -f "$dst"
    elif [ -e "$dst" ]; then
        if [ "$BACKUP_CREATED" -eq 0 ]; then
            run_as_user mkdir -p "$BACKUP_DIR"
            BACKUP_CREATED=1
        fi
        run_as_user mv "$dst" "${BACKUP_DIR}/$(basename "$dst")"
    fi
    run_as_user ln -s "$src" "$dst"
}

link_config "${REPO_ROOT}/theme/tokens.css"      "${TARGET_HOME}/.config/berry/tokens.css"
link_config "${REPO_ROOT}/theme/wallpaper.png"   "${TARGET_HOME}/.config/berry/wallpaper.png"
link_config "${REPO_ROOT}/config/labwc"          "${TARGET_HOME}/.config/labwc"
link_config "${REPO_ROOT}/config/waybar"         "${TARGET_HOME}/.config/waybar"
link_config "${REPO_ROOT}/config/fuzzel"         "${TARGET_HOME}/.config/fuzzel"
link_config "${REPO_ROOT}/config/mako"           "${TARGET_HOME}/.config/mako"
link_config "${REPO_ROOT}/config/foot"           "${TARGET_HOME}/.config/foot"
link_config "${REPO_ROOT}/config/gtk-3.0"        "${TARGET_HOME}/.config/gtk-3.0"
link_config "${REPO_ROOT}/config/gtk-4.0"        "${TARGET_HOME}/.config/gtk-4.0"
link_config "${REPO_ROOT}/config/labwc/themerc"  "${TARGET_HOME}/.local/share/themes/BerryDark/openbox-3/themerc"

if [ "$BACKUP_CREATED" -eq 1 ]; then
    echo "  Backed up previous configs to ${BACKUP_DIR}"
fi

echo "[3/6] Installing helper scripts, PolicyKit policy, icons, and .desktop launchers..."
$SUDO install -d /usr/local/bin /usr/local/libexec \
                 /usr/share/polkit-1/actions \
                 /usr/share/themes/BerryDark/openbox-3 \
                 /usr/share/icons/hicolor/scalable/apps \
                 /usr/share/applications \
                 /etc/berry

$SUDO ln -sf "${REPO_ROOT}" /etc/berry/repo
$SUDO cp "${REPO_ROOT}/config/labwc/themerc" /usr/share/themes/BerryDark/openbox-3/themerc

$SUDO install -m 0755 "${REPO_ROOT}/scripts/berry-session.sh" /usr/local/bin/berry-session
$SUDO install -m 0755 "${REPO_ROOT}/scripts/telemetry.py"     /usr/local/bin/berry-telemetry
$SUDO install -m 0755 "${REPO_ROOT}/scripts/workspace.sh"     /usr/local/bin/berry-workspace
$SUDO install -m 0755 "${REPO_ROOT}/scripts/osk-toggle.sh"    /usr/local/bin/berry-osk
$SUDO install -m 0755 "${REPO_ROOT}/scripts/theme-apply.py"   /usr/local/bin/berry-theme-apply
$SUDO install -m 0755 "${REPO_ROOT}/scripts/hw-helper.sh"     /usr/local/libexec/berry-hw-helper
$SUDO install -m 0644 "${REPO_ROOT}/scripts/polkit/com.ontaic.berry.hardware.policy" \
    /usr/share/polkit-1/actions/com.ontaic.berry.hardware.policy

$SUDO cp "${REPO_ROOT}/scripts/icons/"*.svg /usr/share/icons/hicolor/scalable/apps/
$SUDO cp "${REPO_ROOT}/scripts/applications/"*.desktop /usr/share/applications/
$SUDO gtk-update-icon-cache -f -t /usr/share/icons/hicolor 2>/dev/null || true
$SUDO update-desktop-database /usr/share/applications 2>/dev/null || true

echo "[4/6] Installing Berry Control Center & 1-Click App Store..."
$SUDO pip3 install --break-system-packages --root-user-action=ignore --no-build-isolation --no-deps --force-reinstall \
    "${REPO_ROOT}/apps/control-center" \
    "${REPO_ROOT}/apps/app-store"

echo "[5/6] Configuring Flathub ARM64 repository and user hardware permissions..."
$SUDO flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo 2>/dev/null || true

if [ "$TARGET_USER" != "root" ]; then
    for grp in video render input audio bluetooth plugdev netdev gpio i2c spi dialout; do
        if getent group "$grp" >/dev/null 2>&1; then
            $SUDO usermod -aG "$grp" "$TARGET_USER" 2>/dev/null || true
        fi
    done
fi

echo "[6/6] Configuring VT7 Wayland graphical boot (greetd) & NetworkManager..."
AGREETY_BIN="$(command -v agreety || echo /usr/sbin/agreety)"
$SUDO install -d /etc/greetd
if [ "$TARGET_USER" != "root" ]; then
    $SUDO tee /etc/greetd/config.toml >/dev/null <<EOF
[terminal]
vt = 7

[initial_session]
command = "/usr/local/bin/berry-session"
user = "${TARGET_USER}"

[default_session]
command = "${AGREETY_BIN} --cmd /usr/local/bin/berry-session"
user = "_greetd"
EOF
else
    $SUDO tee /etc/greetd/config.toml >/dev/null <<EOF
[terminal]
vt = 7

[default_session]
command = "${AGREETY_BIN} --cmd /usr/local/bin/berry-session"
user = "_greetd"
EOF
fi

for dm in lightdm gdm3 sddm; do
    $SUDO systemctl disable "${dm}.service" 2>/dev/null || true
done
$SUDO systemctl enable --force greetd.service
$SUDO systemctl set-default graphical.target
$SUDO systemctl enable NetworkManager.service 2>/dev/null || true
$SUDO systemctl enable bluetooth.service 2>/dev/null || true

chmod 0755 "${REPO_ROOT}/config/labwc/autostart"
echo "Berry OS installed and symlinked cleanly for user '${TARGET_USER}'. Run 'sudo reboot' to start."
