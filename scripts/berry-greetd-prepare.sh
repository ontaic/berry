#!/bin/sh
# Berry OS — Boot-time Auto-Login & Symlink Preparation Service (runs Before=greetd.service)
# Guarantees the system ALWAYS boots straight into the Berry Wayland desktop without a stuck login screen.

set -eu

# 1. Detect primary human user (UID 1000); create default 'berry' user if flashed raw with no user
TARGET_USER="$(id -nu 1000 2>/dev/null || true)"
if [ -z "$TARGET_USER" ]; then
    useradd -m -u 1000 -s /bin/bash berry
    echo "berry:berry" | chpasswd
    TARGET_USER="berry"
fi

# Ensure user belongs to standard desktop & Raspberry Pi hardware groups + passwordless sudo
for grp in sudo adm video render input audio bluetooth plugdev netdev gpio i2c spi dialout; do
    if getent group "$grp" >/dev/null 2>&1; then
        usermod -aG "$grp" "$TARGET_USER" 2>/dev/null || true
    fi
done

if [ ! -f "/etc/sudoers.d/010_${TARGET_USER}-nopasswd" ]; then
    install -d /etc/sudoers.d
    printf '%s ALL=(ALL) NOPASSWD: ALL\n' "$TARGET_USER" > "/etc/sudoers.d/010_${TARGET_USER}-nopasswd"
    chmod 0440 "/etc/sudoers.d/010_${TARGET_USER}-nopasswd"
fi

# 2. Ensure user ~/.config symlinks point to /etc/berry/repo if not linked yet
TARGET_HOME="$(getent passwd "$TARGET_USER" | cut -d: -f6)"
if [ -n "$TARGET_HOME" ] && [ -d "$TARGET_HOME" ] && [ -d /etc/berry/repo ]; then
    if [ ! -L "$TARGET_HOME/.config/waybar" ]; then
        sudo -u "$TARGET_USER" -H mkdir -p "$TARGET_HOME/.config/berry" \
            "$TARGET_HOME/.local/share/themes/BerryDark/openbox-3" \
            "$TARGET_HOME/.local/share/themes/BerryDark/labwc" \
            "$TARGET_HOME/.cache/berry"
        for sub in labwc waybar wofi nwg-panel mako foot gtk-3.0 gtk-4.0; do
            rm -rf "${TARGET_HOME:?}/.config/${sub}"
            sudo -u "$TARGET_USER" -H ln -sf "/etc/berry/repo/config/${sub}" "$TARGET_HOME/.config/${sub}"
        done
        sudo -u "$TARGET_USER" -H ln -sf /etc/berry/repo/theme/tokens.css "$TARGET_HOME/.config/berry/tokens.css"
        sudo -u "$TARGET_USER" -H ln -sf /etc/berry/repo/theme/wallpaper.png "$TARGET_HOME/.config/berry/wallpaper.png"
        sudo -u "$TARGET_USER" -H ln -sf /etc/berry/repo/config/labwc/themerc "$TARGET_HOME/.local/share/themes/BerryDark/openbox-3/themerc"
        sudo -u "$TARGET_USER" -H ln -sf /etc/berry/repo/config/labwc/themerc "$TARGET_HOME/.local/share/themes/BerryDark/labwc/themerc"
    fi
fi

# 3. Write greetd config with [initial_session] auto-login into Berry Wayland desktop
AGREETY_BIN="$(command -v agreety || echo /usr/sbin/agreety)"
install -d /etc/greetd
cat <<EOF > /etc/greetd/config.toml
[terminal]
vt = 7

[initial_session]
command = "/usr/local/bin/berry-session"
user = "${TARGET_USER}"

[default_session]
command = "${AGREETY_BIN} --cmd /usr/local/bin/berry-session"
user = "_greetd"
EOF
