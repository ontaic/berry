#!/usr/bin/env bash
# Raspberry Pi OS — Windows-Familiar Modern Redesign Installer
# Idempotent: installs verified Debian/Pi OS ARM64 packages, disables Wi-Fi powersave,
# configures Flathub + Pi-Apps, backs up old configs, and symlinks ~/.config/.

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
    echo "ERROR: Cannot resolve home directory for '$TARGET_USER'" >&2
    exit 1
fi

run_as_user() {
    if [ "$(id -u)" -eq 0 ] && [ "$TARGET_USER" != "root" ]; then
        sudo -u "$TARGET_USER" -H "$@"
    else
        "$@"
    fi
}

echo "[1/6] Installing verified native Wayland & desktop packages via apt..."
$SUDO apt-get update

VERIFIED_PACKAGES=(
    labwc
    waybar
    wofi
    mako-notifier
    libnotify-bin
    pcmanfm
    network-manager
    network-manager-gnome
    blueman
    bluez
    pavucontrol
    pulseaudio-utils
    gnome-software
    gnome-software-plugin-flatpak
    flatpak
    papirus-icon-theme
    adwaita-icon-theme
    fonts-inter
    fonts-jetbrains-mono
    fonts-font-awesome
    wlr-randr
    squeekboard
    swaybg
    swaylock
    greetd
    lxpolkit
    lxtask
    btop
    foot
    grim
    slurp
    wl-clipboard
    wtype
    brightnessctl
    python3
    python3-gi
    gir1.2-gtk-4.0
)
$SUDO apt-get install -y "${VERIFIED_PACKAGES[@]}"

# Install native Raspberry Pi Control Centre plugins & optional packages when available in repo
for opt_pkg in rpcc rc-gui pipanel raindrop rasputin nwg-menu wvkbd firefox-esr chromium wireplumber pipewire-pulse greetd; do
    if apt-cache show "$opt_pkg" >/dev/null 2>&1; then
        $SUDO apt-get install -y "$opt_pkg" || true
    fi
done

echo "[2/6] Applying system-level networking fix (Disable Wi-Fi Power Saving permanently)..."
$SUDO install -d /etc/NetworkManager/conf.d
$SUDO tee /etc/NetworkManager/conf.d/wifi-powersave-off.conf >/dev/null <<'EOF'
[connection]
wifi.powersave = 2
EOF
$SUDO systemctl enable NetworkManager.service 2>/dev/null || true
$SUDO systemctl reload NetworkManager.service 2>/dev/null || true
$SUDO systemctl enable bluetooth.service 2>/dev/null || true

echo "[3/6] Syncing theme/tokens.css and backing up + symlinking ${TARGET_HOME}/.config..."
python3 "${REPO_ROOT}/scripts/theme-apply.py" --sync-only

TIMESTAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP_DIR="${TARGET_HOME}/.config/berry-backup-${TIMESTAMP}"
BACKUP_CREATED=0

run_as_user mkdir -p "${TARGET_HOME}/.config/berry" \
                     "${TARGET_HOME}/.local/share/themes/BerryDark/openbox-3" \
                     "${TARGET_HOME}/.local/share/themes/BerryDark/labwc" \
                     "${TARGET_HOME}/.cache/berry" \
                     "${TARGET_HOME}/Pictures/Screenshots"

link_item() {
    local src="$1"
    local dst="$2"
    if [ -L "$dst" ]; then
        if [ "$(readlink "$dst" || true)" = "$src" ]; then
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

link_item "${REPO_ROOT}/theme/tokens.css"     "${TARGET_HOME}/.config/berry/tokens.css"
link_item "${REPO_ROOT}/theme/wallpaper.png"  "${TARGET_HOME}/.config/berry/wallpaper.png"
link_item "${REPO_ROOT}/config/labwc"         "${TARGET_HOME}/.config/labwc"
link_item "${REPO_ROOT}/config/waybar"        "${TARGET_HOME}/.config/waybar"
link_item "${REPO_ROOT}/config/wofi"          "${TARGET_HOME}/.config/wofi"
link_item "${REPO_ROOT}/config/nwg-panel"     "${TARGET_HOME}/.config/nwg-panel"
link_item "${REPO_ROOT}/config/mako"          "${TARGET_HOME}/.config/mako"
link_item "${REPO_ROOT}/config/foot"          "${TARGET_HOME}/.config/foot"
link_item "${REPO_ROOT}/config/gtk-3.0"       "${TARGET_HOME}/.config/gtk-3.0"
link_item "${REPO_ROOT}/config/gtk-4.0"       "${TARGET_HOME}/.config/gtk-4.0"
link_item "${REPO_ROOT}/config/labwc/themerc" "${TARGET_HOME}/.local/share/themes/BerryDark/openbox-3/themerc"
link_item "${REPO_ROOT}/config/labwc/themerc" "${TARGET_HOME}/.local/share/themes/BerryDark/labwc/themerc"

if [ "$BACKUP_CREATED" -eq 1 ]; then
    echo "  Backed up previous configs to ${BACKUP_DIR}"
fi

echo "[4/6] Installing launcher helpers and Start Menu actions..."
$SUDO install -d /usr/local/bin /usr/share/themes/BerryDark/openbox-3 /usr/share/applications /etc/berry
$SUDO ln -sf "${REPO_ROOT}" /etc/berry/repo
$SUDO cp "${REPO_ROOT}/config/labwc/themerc" /usr/share/themes/BerryDark/openbox-3/themerc

$SUDO install -m 0755 "${REPO_ROOT}/scripts/berry-session.sh"         /usr/local/bin/berry-session
$SUDO install -m 0755 "${REPO_ROOT}/scripts/berry-greetd-prepare.sh"  /usr/local/bin/berry-greetd-prepare
$SUDO install -m 0644 "${REPO_ROOT}/scripts/berry-greetd-prepare.service" /etc/systemd/system/berry-greetd-prepare.service
$SUDO install -m 0755 "${REPO_ROOT}/scripts/toggle-start-menu.sh" /usr/local/bin/berry-start-menu
$SUDO install -m 0755 "${REPO_ROOT}/scripts/hw-health.py"         /usr/local/bin/berry-hw-health
$SUDO install -m 0755 "${REPO_ROOT}/scripts/open-settings.sh"     /usr/local/bin/berry-open-settings
$SUDO install -m 0755 "${REPO_ROOT}/scripts/open-browser.sh"      /usr/local/bin/berry-open-browser
$SUDO install -m 0755 "${REPO_ROOT}/scripts/open-terminal.sh"     /usr/local/bin/berry-open-terminal
$SUDO install -m 0755 "${REPO_ROOT}/scripts/open-taskmgr.sh"      /usr/local/bin/berry-open-taskmgr
$SUDO install -m 0755 "${REPO_ROOT}/scripts/show-desktop.sh"      /usr/local/bin/berry-show-desktop
$SUDO install -m 0755 "${REPO_ROOT}/scripts/osk-toggle.sh"        /usr/local/bin/berry-osk
$SUDO install -m 0755 "${REPO_ROOT}/scripts/screenshot.sh"        /usr/local/bin/berry-screenshot
$SUDO install -m 0755 "${REPO_ROOT}/scripts/theme-apply.py"       /usr/local/bin/berry-customize

# Clean up any legacy custom app desktop entries
$SUDO rm -f /usr/share/applications/com.ontaic.berry.*.desktop
$SUDO cp "${REPO_ROOT}/scripts/applications/"*.desktop /usr/share/applications/
$SUDO update-desktop-database /usr/share/applications 2>/dev/null || true

echo "[5/6] Configuring Flathub ARM64 & Pi-Apps 1-Click Stores..."
$SUDO flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo 2>/dev/null || true

if [ "$TARGET_USER" != "root" ] && [ ! -d "${TARGET_HOME}/pi-apps" ]; then
    if command -v wget >/dev/null 2>&1 || command -v curl >/dev/null 2>&1; then
        echo "  Installing Pi-Apps for '${TARGET_USER}'..."
        run_as_user bash -c 'wget -qO- https://raw.githubusercontent.com/Botspot/pi-apps/master/install | bash' || true
    fi
fi

echo "[6/6] Enabling automatic boot into Berry Wayland desktop (disabling LightDM Debian greeter)..."
for dm in lightdm gdm3 sddm lxdm; do
    $SUDO systemctl disable "${dm}.service" 2>/dev/null || true
done
$SUDO /usr/local/bin/berry-greetd-prepare
$SUDO systemctl daemon-reload
$SUDO systemctl enable berry-greetd-prepare.service
$SUDO systemctl enable --force greetd.service
$SUDO systemctl set-default graphical.target

chmod 0755 "${REPO_ROOT}/config/labwc/autostart"
echo "Done. Reboot ('sudo reboot') to launch your Windows-familiar Wayland desktop."
