#!/usr/bin/env bash
# Berry by Ontaic — Live Raspberry Pi OS Lite installer
# Run this on a fresh Raspberry Pi OS Lite (64-bit) install for fast testing.

set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
    echo "Please run with sudo: sudo ./scripts/install-on-pi.sh" >&2
    exit 1
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "[1/5] Installing Wayland, labwc, greetd, and GTK4 packages..."
apt-get update
# shellcheck disable=SC2046
apt-get install -y $(grep -v -E '^\s*(#|$)' "${REPO_ROOT}/build/pi-gen/stage-berry/00-base-packages/00-packages")

echo "[2/5] Installing Berry configs, themes, and Plymouth splash..."
install -d /etc/berry/labwc /etc/berry/waybar /etc/berry/fuzzel /etc/berry/mako \
           /etc/berry/profiles /etc/berry/gtk4 /etc/berry/store /etc/greetd \
           /usr/local/bin /usr/local/libexec \
           /usr/share/polkit-1/actions /usr/share/plymouth/themes/berry \
           /usr/share/themes/BerryDark/openbox-3

cp -r "${REPO_ROOT}/os/labwc/"* /etc/berry/labwc/
cp "${REPO_ROOT}/os/labwc/themerc" /usr/share/themes/BerryDark/openbox-3/themerc
cp -r "${REPO_ROOT}/os/waybar/"* /etc/berry/waybar/
cp -r "${REPO_ROOT}/os/fuzzel/"* /etc/berry/fuzzel/
cp -r "${REPO_ROOT}/os/mako/"* /etc/berry/mako/
cp -r "${REPO_ROOT}/os/profiles/"* /etc/berry/profiles/
cp -r "${REPO_ROOT}/os/theme/gtk4/"* /etc/berry/gtk4/
cp "${REPO_ROOT}/apps/berry-store/catalog/apps.json" /etc/berry/store/apps.json
cp -r "${REPO_ROOT}/os/plymouth/berry/"* /usr/share/plymouth/themes/berry/
install -m 0644 "${REPO_ROOT}/os/greetd/config.toml" /etc/greetd/config.toml
AGREETY_BIN="$(command -v agreety || echo /usr/sbin/agreety)"
sed -i "s|/usr/sbin/agreety|${AGREETY_BIN}|g" /etc/greetd/config.toml

# Boot straight into Berry for the installing user (no TTY1 login fight)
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
fi

echo "[3/5] Installing session launcher and hardened hardware services..."
install -m 0755 "${REPO_ROOT}/os/session/berry-session" /usr/local/bin/berry-session
install -m 0755 "${REPO_ROOT}/os/services/berry-autoscale.py" /usr/local/bin/berry-autoscale.py
install -m 0755 "${REPO_ROOT}/os/services/berry-perf-profile.sh" /usr/local/bin/berry-perf-profile.sh
install -m 0755 "${REPO_ROOT}/os/services/berry-hw-helper" /usr/local/libexec/berry-hw-helper
install -m 0644 "${REPO_ROOT}/apps/berry-settings/polkit/com.ontaic.berry.hardware.policy" \
    /usr/share/polkit-1/actions/com.ontaic.berry.hardware.policy

echo "[4/5] Installing Berry apps (berry-settings, berry-firstboot, berry-store)..."
pip3 install --break-system-packages --root-user-action=ignore --no-build-isolation --no-deps --force-reinstall \
    "${REPO_ROOT}/apps/berry-settings" \
    "${REPO_ROOT}/apps/berry-firstboot" \
    "${REPO_ROOT}/apps/berry-store"

echo "[5/5] Enabling greetd, NetworkManager, and Plymouth boot theme..."
for dm in lightdm gdm3 sddm; do
    systemctl disable "${dm}.service" 2>/dev/null || true
done
systemctl enable --force greetd.service
systemctl set-default graphical.target
systemctl enable NetworkManager.service 2>/dev/null || true
plymouth-set-default-theme -R berry || true

echo "Done. Reboot your Raspberry Pi to enter Berry by Ontaic."
