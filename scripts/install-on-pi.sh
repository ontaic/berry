#!/usr/bin/env bash
# Berry Industrial Desktop v1.0 — Live Raspberry Pi Installer (Debian 13 Trixie & 12 Bookworm ARM64)

set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
    echo "Please run with sudo: sudo ./scripts/install-on-pi.sh" >&2
    exit 1
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "[1/6] Installing Wayland/labwc compositor, GTK4, VTE, OSK, and system tools..."
apt-get update
# shellcheck disable=SC2046
apt-get install -y $(grep -v -E '^\s*(#|$)' "${REPO_ROOT}/build/pi-gen/stage-berry/00-base-packages/00-packages")

for opt_pkg in wvkbd fonts-manrope; do
    if apt-cache show "$opt_pkg" >/dev/null 2>&1; then
        apt-get install -y "$opt_pkg" || true
    fi
done

echo "[2/6] Deploying flat matte tokens, 32px Waybar, 4-workspace labwc, and .desktop entries..."
install -d /etc/berry/labwc /etc/berry/waybar /etc/berry/fuzzel /etc/berry/mako \
           /etc/berry/foot /etc/berry/wallpaper /etc/berry/profiles /etc/berry/gtk4 \
           /etc/berry/store /etc/greetd \
           /usr/local/bin /usr/local/libexec \
           /usr/share/polkit-1/actions /usr/share/plymouth/themes/berry \
           /usr/share/themes/BerryDark/openbox-3 \
           /usr/share/icons/hicolor/scalable/apps \
           /usr/share/applications

rm -f /etc/berry/waybar/config-beginner.jsonc /etc/berry/waybar/config-maker.jsonc
cp -r "${REPO_ROOT}/os/labwc/"* /etc/berry/labwc/
chmod 0755 /etc/berry/labwc/autostart
cp "${REPO_ROOT}/os/labwc/themerc" /usr/share/themes/BerryDark/openbox-3/themerc
cp -r "${REPO_ROOT}/os/waybar/"* /etc/berry/waybar/
cp -r "${REPO_ROOT}/os/fuzzel/"* /etc/berry/fuzzel/
cp -r "${REPO_ROOT}/os/mako/"* /etc/berry/mako/
cp -r "${REPO_ROOT}/os/foot/"* /etc/berry/foot/
cp -r "${REPO_ROOT}/os/wallpaper/"* /etc/berry/wallpaper/
cp -r "${REPO_ROOT}/os/profiles/"* /etc/berry/profiles/
cp -r "${REPO_ROOT}/os/theme/gtk4/"* /etc/berry/gtk4/
cp "${REPO_ROOT}/apps/berry-store/catalog/apps.json" /etc/berry/store/apps.json
cp -r "${REPO_ROOT}/os/plymouth/berry/"* /usr/share/plymouth/themes/berry/
cp -r "${REPO_ROOT}/os/icons/"*.svg /usr/share/icons/hicolor/scalable/apps/
cp -r "${REPO_ROOT}/os/applications/"*.desktop /usr/share/applications/

gtk-update-icon-cache -f -t /usr/share/icons/hicolor 2>/dev/null || true
update-desktop-database /usr/share/applications 2>/dev/null || true

install -m 0644 "${REPO_ROOT}/os/greetd/config.toml" /etc/greetd/config.toml
AGREETY_BIN="$(command -v agreety || echo /usr/sbin/agreety)"
sed -i "s|/usr/sbin/agreety|${AGREETY_BIN}|g" /etc/greetd/config.toml

if [ -n "${SUDO_USER:-}" ] && [ "${SUDO_USER}" != "root" ]; then
    cat <<EOF > /etc/greetd/config.toml
[terminal]
vt = 7

[initial_session]
command = "/usr/local/bin/berry-session"
user = "${SUDO_USER}"

[default_session]
command = "${AGREETY_BIN} --cmd /usr/local/bin/berry-session"
user = "_greetd"
EOF
    for grp in video render input audio plugdev netdev gpio i2c spi dialout; do
        if getent group "$grp" >/dev/null 2>&1; then
            usermod -aG "$grp" "${SUDO_USER}" 2>/dev/null || true
        fi
    done

    USER_HOME="$(getent passwd "${SUDO_USER}" | cut -d: -f6)"
    if [ -n "$USER_HOME" ] && [ -d "$USER_HOME/.config/berry" ]; then
        rm -f "$USER_HOME/.config/berry/.config-version"
    fi
fi

echo "[3/6] Installing telemetry daemons, workspace switcher, OSK helper, and PolicyKit rules..."
install -m 0755 "${REPO_ROOT}/os/session/berry-session" /usr/local/bin/berry-session
install -m 0755 "${REPO_ROOT}/os/services/berry-autoscale.py" /usr/local/bin/berry-autoscale.py
install -m 0755 "${REPO_ROOT}/os/services/berry-telemetry.py" /usr/local/bin/berry-telemetry.py
install -m 0755 "${REPO_ROOT}/os/services/berry-ws.sh" /usr/local/bin/berry-ws.sh
install -m 0755 "${REPO_ROOT}/os/services/berry-osk-toggle.sh" /usr/local/bin/berry-osk-toggle.sh
install -m 0755 "${REPO_ROOT}/os/services/berry-perf-profile.sh" /usr/local/bin/berry-perf-profile.sh
install -m 0755 "${REPO_ROOT}/os/services/berry-hw-helper" /usr/local/libexec/berry-hw-helper
install -m 0644 "${REPO_ROOT}/apps/berry-settings/polkit/com.ontaic.berry.hardware.policy" \
    /usr/share/polkit-1/actions/com.ontaic.berry.hardware.policy

echo "[4/6] Building & installing pure-GTK4 system apps (term, files, monitor, settings, launcher, drawer, store)..."
pip3 install --break-system-packages --root-user-action=ignore --no-build-isolation --no-deps --force-reinstall \
    "${REPO_ROOT}/apps/berry-settings" \
    "${REPO_ROOT}/apps/berry-firstboot" \
    "${REPO_ROOT}/apps/berry-store"

echo "[5/6] Registering Flathub remote..."
flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo 2>/dev/null || true

echo "[6/6] Enabling graphical boot on VT7..."
for dm in lightdm gdm3 sddm; do
    systemctl disable "${dm}.service" 2>/dev/null || true
done
systemctl enable --force greetd.service
systemctl set-default graphical.target
systemctl enable NetworkManager.service 2>/dev/null || true
plymouth-set-default-theme -R berry || true

echo "Berry v1.0 installed cleanly. Run 'sudo reboot' to enter the desktop."
