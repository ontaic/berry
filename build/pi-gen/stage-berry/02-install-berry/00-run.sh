#!/bin/bash -e
# Install Berry v1.0 Industrial Desktop configs, telemetry daemons, icons, and pure-GTK4 apps

BERRY_SRC="${BERRY_REPO_ROOT:-/berry-src}"

install -d "${ROOTFS_DIR}/etc/berry/labwc"
install -d "${ROOTFS_DIR}/etc/berry/waybar"
install -d "${ROOTFS_DIR}/etc/berry/fuzzel"
install -d "${ROOTFS_DIR}/etc/berry/mako"
install -d "${ROOTFS_DIR}/etc/berry/foot"
install -d "${ROOTFS_DIR}/etc/berry/wallpaper"
install -d "${ROOTFS_DIR}/etc/berry/profiles"
install -d "${ROOTFS_DIR}/etc/berry/gtk4"
install -d "${ROOTFS_DIR}/etc/berry/store"
install -d "${ROOTFS_DIR}/etc/greetd"
install -d "${ROOTFS_DIR}/usr/local/bin"
install -d "${ROOTFS_DIR}/usr/local/libexec"
install -d "${ROOTFS_DIR}/usr/share/polkit-1/actions"
install -d "${ROOTFS_DIR}/usr/share/plymouth/themes/berry"
install -d "${ROOTFS_DIR}/usr/share/themes/BerryDark/openbox-3"
install -d "${ROOTFS_DIR}/usr/share/icons/hicolor/scalable/apps"
install -d "${ROOTFS_DIR}/usr/share/applications"

cp -r "${BERRY_SRC}/os/labwc/"* "${ROOTFS_DIR}/etc/berry/labwc/"
chmod 0755 "${ROOTFS_DIR}/etc/berry/labwc/autostart"
cp "${BERRY_SRC}/os/labwc/themerc" "${ROOTFS_DIR}/usr/share/themes/BerryDark/openbox-3/themerc"
cp -r "${BERRY_SRC}/os/waybar/"* "${ROOTFS_DIR}/etc/berry/waybar/"
cp -r "${BERRY_SRC}/os/fuzzel/"* "${ROOTFS_DIR}/etc/berry/fuzzel/"
cp -r "${BERRY_SRC}/os/mako/"* "${ROOTFS_DIR}/etc/berry/mako/"
cp -r "${BERRY_SRC}/os/foot/"* "${ROOTFS_DIR}/etc/berry/foot/"
cp -r "${BERRY_SRC}/os/wallpaper/"* "${ROOTFS_DIR}/etc/berry/wallpaper/"
cp -r "${BERRY_SRC}/os/profiles/"* "${ROOTFS_DIR}/etc/berry/profiles/"
cp -r "${BERRY_SRC}/os/theme/gtk4/"* "${ROOTFS_DIR}/etc/berry/gtk4/"
cp "${BERRY_SRC}/apps/berry-store/catalog/apps.json" "${ROOTFS_DIR}/etc/berry/store/apps.json"
cp -r "${BERRY_SRC}/os/plymouth/berry/"* "${ROOTFS_DIR}/usr/share/plymouth/themes/berry/"
cp -r "${BERRY_SRC}/os/icons/"*.svg "${ROOTFS_DIR}/usr/share/icons/hicolor/scalable/apps/"
cp -r "${BERRY_SRC}/os/applications/"*.desktop "${ROOTFS_DIR}/usr/share/applications/"
install -m 0644 "${BERRY_SRC}/os/greetd/config.toml" "${ROOTFS_DIR}/etc/greetd/config.toml"

install -m 0755 "${BERRY_SRC}/os/session/berry-session" "${ROOTFS_DIR}/usr/local/bin/berry-session"
install -m 0755 "${BERRY_SRC}/os/services/berry-autoscale.py" "${ROOTFS_DIR}/usr/local/bin/berry-autoscale.py"
install -m 0755 "${BERRY_SRC}/os/services/berry-telemetry.py" "${ROOTFS_DIR}/usr/local/bin/berry-telemetry.py"
install -m 0755 "${BERRY_SRC}/os/services/berry-ws.sh" "${ROOTFS_DIR}/usr/local/bin/berry-ws.sh"
install -m 0755 "${BERRY_SRC}/os/services/berry-osk-toggle.sh" "${ROOTFS_DIR}/usr/local/bin/berry-osk-toggle.sh"
install -m 0755 "${BERRY_SRC}/os/services/berry-perf-profile.sh" "${ROOTFS_DIR}/usr/local/bin/berry-perf-profile.sh"
install -m 0755 "${BERRY_SRC}/os/services/berry-hw-helper" "${ROOTFS_DIR}/usr/local/libexec/berry-hw-helper"
install -m 0644 "${BERRY_SRC}/apps/berry-settings/polkit/com.ontaic.berry.hardware.policy" \
    "${ROOTFS_DIR}/usr/share/polkit-1/actions/com.ontaic.berry.hardware.policy"

rm -rf "${ROOTFS_DIR}/opt/berry-apps"
cp -r "${BERRY_SRC}/apps" "${ROOTFS_DIR}/opt/berry-apps"
on_chroot << 'EOF'
for opt_pkg in wvkbd fonts-manrope; do
    if apt-cache show "$opt_pkg" >/dev/null 2>&1; then
        apt-get install -y "$opt_pkg" || true
    fi
done
pip3 install --break-system-packages --root-user-action=ignore --no-build-isolation --no-deps /opt/berry-apps/berry-settings
pip3 install --break-system-packages --root-user-action=ignore --no-build-isolation --no-deps /opt/berry-apps/berry-firstboot
pip3 install --break-system-packages --root-user-action=ignore --no-build-isolation --no-deps /opt/berry-apps/berry-store
flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo 2>/dev/null || true
gtk-update-icon-cache -f -t /usr/share/icons/hicolor 2>/dev/null || true
update-desktop-database /usr/share/applications 2>/dev/null || true
systemctl enable --force greetd.service
systemctl set-default graphical.target
systemctl enable NetworkManager.service
AGREETY_BIN="$(command -v agreety || echo /usr/sbin/agreety)"
sed -i "s|/usr/sbin/agreety|${AGREETY_BIN}|g" /etc/greetd/config.toml
plymouth-set-default-theme berry || true
EOF
