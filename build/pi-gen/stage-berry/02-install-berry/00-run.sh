#!/bin/bash -e
# Install Berry configs, themes, persona profiles, services, greetd, and core GTK4 apps

BERRY_SRC="${BERRY_REPO_ROOT:-/berry-src}"

install -d "${ROOTFS_DIR}/etc/berry/labwc"
install -d "${ROOTFS_DIR}/etc/berry/waybar"
install -d "${ROOTFS_DIR}/etc/berry/fuzzel"
install -d "${ROOTFS_DIR}/etc/berry/mako"
install -d "${ROOTFS_DIR}/etc/berry/profiles"
install -d "${ROOTFS_DIR}/etc/berry/gtk4"
install -d "${ROOTFS_DIR}/etc/berry/store"
install -d "${ROOTFS_DIR}/etc/greetd"
install -d "${ROOTFS_DIR}/usr/local/bin"
install -d "${ROOTFS_DIR}/usr/local/libexec"
install -d "${ROOTFS_DIR}/usr/share/polkit-1/actions"
install -d "${ROOTFS_DIR}/usr/share/plymouth/themes/berry"
install -d "${ROOTFS_DIR}/usr/share/themes/BerryDark/openbox-3"

cp -r "${BERRY_SRC}/os/labwc/"* "${ROOTFS_DIR}/etc/berry/labwc/"
cp "${BERRY_SRC}/os/labwc/themerc" "${ROOTFS_DIR}/usr/share/themes/BerryDark/openbox-3/themerc"
cp -r "${BERRY_SRC}/os/waybar/"* "${ROOTFS_DIR}/etc/berry/waybar/"
cp -r "${BERRY_SRC}/os/fuzzel/"* "${ROOTFS_DIR}/etc/berry/fuzzel/"
cp -r "${BERRY_SRC}/os/mako/"* "${ROOTFS_DIR}/etc/berry/mako/"
cp -r "${BERRY_SRC}/os/profiles/"* "${ROOTFS_DIR}/etc/berry/profiles/"
cp -r "${BERRY_SRC}/os/theme/gtk4/"* "${ROOTFS_DIR}/etc/berry/gtk4/"
cp "${BERRY_SRC}/apps/berry-store/catalog/apps.json" "${ROOTFS_DIR}/etc/berry/store/apps.json"
cp -r "${BERRY_SRC}/os/plymouth/berry/"* "${ROOTFS_DIR}/usr/share/plymouth/themes/berry/"
install -m 0644 "${BERRY_SRC}/os/greetd/config.toml" "${ROOTFS_DIR}/etc/greetd/config.toml"

install -m 0755 "${BERRY_SRC}/os/session/berry-session" "${ROOTFS_DIR}/usr/local/bin/berry-session"
install -m 0755 "${BERRY_SRC}/os/services/berry-autoscale.py" "${ROOTFS_DIR}/usr/local/bin/berry-autoscale.py"
install -m 0755 "${BERRY_SRC}/os/services/berry-perf-profile.sh" "${ROOTFS_DIR}/usr/local/bin/berry-perf-profile.sh"
install -m 0755 "${BERRY_SRC}/os/services/berry-hw-helper" "${ROOTFS_DIR}/usr/local/libexec/berry-hw-helper"
install -m 0644 "${BERRY_SRC}/apps/berry-settings/polkit/com.ontaic.berry.hardware.policy" \
    "${ROOTFS_DIR}/usr/share/polkit-1/actions/com.ontaic.berry.hardware.policy"

cp -r "${BERRY_SRC}/apps" "${ROOTFS_DIR}/opt/berry-apps"
on_chroot << 'EOF'
pip3 install --break-system-packages --root-user-action=ignore --no-build-isolation --no-deps /opt/berry-apps/berry-settings
pip3 install --break-system-packages --root-user-action=ignore --no-build-isolation --no-deps /opt/berry-apps/berry-firstboot
pip3 install --break-system-packages --root-user-action=ignore --no-build-isolation --no-deps /opt/berry-apps/berry-store
systemctl enable --force greetd.service
systemctl set-default graphical.target
systemctl enable NetworkManager.service
AGREETY_BIN="$(command -v agreety || echo /usr/sbin/agreety)"
sed -i "s|/usr/sbin/agreety|${AGREETY_BIN}|g" /etc/greetd/config.toml
plymouth-set-default-theme berry || true
EOF
