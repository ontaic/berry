#!/bin/bash -e
# pi-gen stage-berry: deploys Windows-familiar native Wayland Raspberry Pi OS configuration

BERRY_SRC="${BERRY_REPO_ROOT:-/berry-src}"

install -d "${ROOTFS_DIR}/etc/berry/repo"
install -d "${ROOTFS_DIR}/etc/greetd"
install -d "${ROOTFS_DIR}/etc/NetworkManager/conf.d"
install -d "${ROOTFS_DIR}/usr/local/bin"
install -d "${ROOTFS_DIR}/usr/share/themes/BerryDark/openbox-3"
install -d "${ROOTFS_DIR}/usr/share/applications"

cat <<'EOF' > "${ROOTFS_DIR}/etc/NetworkManager/conf.d/wifi-powersave-off.conf"
[connection]
wifi.powersave = 2
EOF

cp -r "${BERRY_SRC}/theme" "${BERRY_SRC}/config" "${BERRY_SRC}/scripts" "${BERRY_SRC}/install.sh" \
    "${ROOTFS_DIR}/etc/berry/repo/"
chmod 0755 "${ROOTFS_DIR}/etc/berry/repo/config/labwc/autostart" "${ROOTFS_DIR}/etc/berry/repo/install.sh"

cp "${BERRY_SRC}/config/labwc/themerc" "${ROOTFS_DIR}/usr/share/themes/BerryDark/openbox-3/themerc"
cp "${BERRY_SRC}/scripts/applications/"*.desktop "${ROOTFS_DIR}/usr/share/applications/"

install -m 0755 "${BERRY_SRC}/scripts/berry-session.sh"         "${ROOTFS_DIR}/usr/local/bin/berry-session"
install -m 0755 "${BERRY_SRC}/scripts/berry-greetd-prepare.sh"  "${ROOTFS_DIR}/usr/local/bin/berry-greetd-prepare"
install -m 0644 "${BERRY_SRC}/scripts/berry-greetd-prepare.service" "${ROOTFS_DIR}/etc/systemd/system/berry-greetd-prepare.service"
install -m 0755 "${BERRY_SRC}/scripts/toggle-start-menu.sh" "${ROOTFS_DIR}/usr/local/bin/berry-start-menu"
install -m 0755 "${BERRY_SRC}/scripts/hw-health.py"         "${ROOTFS_DIR}/usr/local/bin/berry-hw-health"
install -m 0755 "${BERRY_SRC}/scripts/open-settings.sh"     "${ROOTFS_DIR}/usr/local/bin/berry-open-settings"
install -m 0755 "${BERRY_SRC}/scripts/open-browser.sh"      "${ROOTFS_DIR}/usr/local/bin/berry-open-browser"
install -m 0755 "${BERRY_SRC}/scripts/open-terminal.sh"     "${ROOTFS_DIR}/usr/local/bin/berry-open-terminal"
install -m 0755 "${BERRY_SRC}/scripts/open-taskmgr.sh"      "${ROOTFS_DIR}/usr/local/bin/berry-open-taskmgr"
install -m 0755 "${BERRY_SRC}/scripts/show-desktop.sh"      "${ROOTFS_DIR}/usr/local/bin/berry-show-desktop"
install -m 0755 "${BERRY_SRC}/scripts/osk-toggle.sh"        "${ROOTFS_DIR}/usr/local/bin/berry-osk"
install -m 0755 "${BERRY_SRC}/scripts/screenshot.sh"        "${ROOTFS_DIR}/usr/local/bin/berry-screenshot"
install -m 0755 "${BERRY_SRC}/scripts/theme-apply.py"       "${ROOTFS_DIR}/usr/local/bin/berry-customize"

on_chroot << 'EOF'
for opt_pkg in rpcc rc-gui pipanel raindrop rasputin firefox-esr chromium wireplumber pipewire-pulse; do
    if apt-cache show "$opt_pkg" >/dev/null 2>&1; then
        apt-get install -y "$opt_pkg" || true
    fi
done
flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo 2>/dev/null || true
update-desktop-database /usr/share/applications 2>/dev/null || true

AGREETY_BIN="$(command -v agreety || echo /usr/sbin/agreety)"
cat <<GREET > /etc/greetd/config.toml
[terminal]
vt = 7

[default_session]
command = "${AGREETY_BIN} --cmd /usr/local/bin/berry-session"
user = "_greetd"
GREET

for dm in lightdm gdm3 sddm lxdm; do
    systemctl disable "${dm}.service" 2>/dev/null || true
done
systemctl enable berry-greetd-prepare.service
systemctl enable --force greetd.service
systemctl set-default graphical.target
systemctl enable NetworkManager.service
systemctl enable bluetooth.service || true
EOF
