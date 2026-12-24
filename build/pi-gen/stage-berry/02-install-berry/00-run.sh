#!/bin/bash -e
# pi-gen stage-berry installer: deploys modular Berry repo into /etc/berry/repo

BERRY_SRC="${BERRY_REPO_ROOT:-/berry-src}"

install -d "${ROOTFS_DIR}/etc/berry/repo"
install -d "${ROOTFS_DIR}/etc/greetd"
install -d "${ROOTFS_DIR}/usr/local/bin"
install -d "${ROOTFS_DIR}/usr/local/libexec"
install -d "${ROOTFS_DIR}/usr/share/polkit-1/actions"
install -d "${ROOTFS_DIR}/usr/share/themes/BerryDark/openbox-3"
install -d "${ROOTFS_DIR}/usr/share/icons/hicolor/scalable/apps"
install -d "${ROOTFS_DIR}/usr/share/applications"

cp -r "${BERRY_SRC}/theme" "${BERRY_SRC}/config" "${BERRY_SRC}/apps" "${BERRY_SRC}/scripts" "${BERRY_SRC}/install.sh" \
    "${ROOTFS_DIR}/etc/berry/repo/"
chmod 0755 "${ROOTFS_DIR}/etc/berry/repo/config/labwc/autostart" "${ROOTFS_DIR}/etc/berry/repo/install.sh"

cp "${BERRY_SRC}/config/labwc/themerc" "${ROOTFS_DIR}/usr/share/themes/BerryDark/openbox-3/themerc"
cp "${BERRY_SRC}/scripts/icons/"*.svg "${ROOTFS_DIR}/usr/share/icons/hicolor/scalable/apps/"
cp "${BERRY_SRC}/scripts/applications/"*.desktop "${ROOTFS_DIR}/usr/share/applications/"

install -m 0755 "${BERRY_SRC}/scripts/berry-session.sh" "${ROOTFS_DIR}/usr/local/bin/berry-session"
install -m 0755 "${BERRY_SRC}/scripts/telemetry.py"     "${ROOTFS_DIR}/usr/local/bin/berry-telemetry"
install -m 0755 "${BERRY_SRC}/scripts/workspace.sh"     "${ROOTFS_DIR}/usr/local/bin/berry-workspace"
install -m 0755 "${BERRY_SRC}/scripts/osk-toggle.sh"    "${ROOTFS_DIR}/usr/local/bin/berry-osk"
install -m 0755 "${BERRY_SRC}/scripts/theme-apply.py"   "${ROOTFS_DIR}/usr/local/bin/berry-theme-apply"
install -m 0755 "${BERRY_SRC}/scripts/hw-helper.sh"     "${ROOTFS_DIR}/usr/local/libexec/berry-hw-helper"
install -m 0644 "${BERRY_SRC}/scripts/polkit/com.ontaic.berry.hardware.policy" \
    "${ROOTFS_DIR}/usr/share/polkit-1/actions/com.ontaic.berry.hardware.policy"

on_chroot << 'EOF'
for opt_pkg in wvkbd fonts-manrope wireplumber pipewire-pulse firefox-esr; do
    if apt-cache show "$opt_pkg" >/dev/null 2>&1; then
        apt-get install -y "$opt_pkg" || true
    fi
done
pip3 install --break-system-packages --root-user-action=ignore --no-build-isolation --no-deps \
    /etc/berry/repo/apps/control-center \
    /etc/berry/repo/apps/app-store
flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo 2>/dev/null || true
gtk-update-icon-cache -f -t /usr/share/icons/hicolor 2>/dev/null || true
update-desktop-database /usr/share/applications 2>/dev/null || true

AGREETY_BIN="$(command -v agreety || echo /usr/sbin/agreety)"
cat <<GREET > /etc/greetd/config.toml
[terminal]
vt = 7

[default_session]
command = "${AGREETY_BIN} --cmd /usr/local/bin/berry-session"
user = "_greetd"
GREET

systemctl enable --force greetd.service
systemctl set-default graphical.target
systemctl enable NetworkManager.service
EOF
