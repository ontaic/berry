#!/bin/sh
# Berry OS — Wayland session wrapper for greetd (Raspberry Pi OS Lite installs)

set -eu

export XDG_CURRENT_DESKTOP="labwc:wlroots"
export XDG_SESSION_TYPE="wayland"
export MOZ_ENABLE_WAYLAND=1
export QT_QPA_PLATFORM="wayland;xcb"
export GTK_THEME="Adwaita:dark"

CACHE_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/berry"
mkdir -p "$CACHE_DIR" "$HOME/.config/berry"

if [ ! -e "$HOME/.config/labwc" ] && [ -d /etc/berry/repo ]; then
    ln -sf /etc/berry/repo/theme/tokens.css     "$HOME/.config/berry/tokens.css"
    ln -sf /etc/berry/repo/theme/wallpaper.png  "$HOME/.config/berry/wallpaper.png"
    ln -sf /etc/berry/repo/config/labwc         "$HOME/.config/labwc"
    ln -sf /etc/berry/repo/config/waybar        "$HOME/.config/waybar"
    ln -sf /etc/berry/repo/config/wofi          "$HOME/.config/wofi"
    ln -sf /etc/berry/repo/config/nwg-panel     "$HOME/.config/nwg-panel"
    ln -sf /etc/berry/repo/config/mako          "$HOME/.config/mako"
    ln -sf /etc/berry/repo/config/foot          "$HOME/.config/foot"
    ln -sf /etc/berry/repo/config/gtk-3.0       "$HOME/.config/gtk-3.0"
    ln -sf /etc/berry/repo/config/gtk-4.0       "$HOME/.config/gtk-4.0"
    mkdir -p "$HOME/.local/share/themes/BerryDark/openbox-3" "$HOME/.local/share/themes/BerryDark/labwc"
    ln -sf /etc/berry/repo/config/labwc/themerc "$HOME/.local/share/themes/BerryDark/openbox-3/themerc"
    ln -sf /etc/berry/repo/config/labwc/themerc "$HOME/.local/share/themes/BerryDark/labwc/themerc"
fi

gsettings set org.gnome.desktop.interface color-scheme 'prefer-dark' 2>/dev/null || true
gsettings set org.gnome.desktop.interface gtk-theme 'Adwaita-dark' 2>/dev/null || true
gsettings set org.gnome.desktop.interface icon-theme 'Papirus-Dark' 2>/dev/null || true
gsettings set org.gnome.desktop.interface font-name 'Inter 10' 2>/dev/null || true
gsettings set org.gnome.desktop.interface monospace-font-name 'JetBrains Mono 10' 2>/dev/null || true
gsettings set org.gnome.desktop.interface enable-animations false 2>/dev/null || true

if [ -z "${DBUS_SESSION_BUS_ADDRESS:-}" ] && command -v dbus-run-session >/dev/null 2>&1; then
    exec dbus-run-session -- labwc >"$CACHE_DIR/labwc.log" 2>&1
fi

exec labwc >"$CACHE_DIR/labwc.log" 2>&1
