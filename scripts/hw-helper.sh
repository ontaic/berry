#!/bin/sh
# Berry OS — Hardened PolicyKit Root Helper
# Allowlisted operations only: Pi hardware buses, Wi-Fi powersave fix, and 1-click system updates.

set -eu
umask 022

if [ "$(id -u)" -ne 0 ]; then
    echo "Must be executed as root via PolicyKit (pkexec)." >&2
    exit 1
fi

CMD="${1:-}"
ARG="${2:-}"

CONFIG_TXT="/boot/firmware/config.txt"
if [ ! -f "$CONFIG_TXT" ] && [ -f "/boot/config.txt" ]; then
    CONFIG_TXT="/boot/config.txt"
fi

update_config_atomic() {
    MATCH_REGEX="$1"
    NEW_LINE="$2"
    if [ ! -f "$CONFIG_TXT" ] || [ -L "$CONFIG_TXT" ]; then
        echo "Missing $CONFIG_TXT" >&2
        exit 1
    fi
    TMP_FILE="$(mktemp "${CONFIG_TXT}.berry.XXXXXX")"
    trap 'rm -f "$TMP_FILE"' EXIT
    grep -v -E "$MATCH_REGEX" "$CONFIG_TXT" > "$TMP_FILE" || true
    if [ -n "$NEW_LINE" ]; then
        printf '%s\n' "$NEW_LINE" >> "$TMP_FILE"
    fi
    chmod 0644 "$TMP_FILE"
    mv "$TMP_FILE" "$CONFIG_TXT"
    trap - EXIT
}

case "$CMD" in
    ssh)
        [ "$ARG" = "enable" ] && systemctl enable --now ssh.service || systemctl disable --now ssh.service
        ;;
    vnc)
        [ "$ARG" = "enable" ] && systemctl enable --now wayvnc.service || systemctl disable --now wayvnc.service
        ;;
    spi)
        LINE="dtparam=spi=off"
        [ "$ARG" = "enable" ] && LINE="dtparam=spi=on"
        update_config_atomic "^[[:space:]]*dtparam=spi(=.*)?$" "$LINE"
        ;;
    i2c)
        LINE="dtparam=i2c_arm=off"
        [ "$ARG" = "enable" ] && LINE="dtparam=i2c_arm=on"
        update_config_atomic "^[[:space:]]*dtparam=i2c_arm(=.*)?$" "$LINE"
        [ "$ARG" = "enable" ] && (modprobe i2c-dev 2>/dev/null || true)
        ;;
    uart)
        LINE="enable_uart=0"
        [ "$ARG" = "enable" ] && LINE="enable_uart=1"
        update_config_atomic "^[[:space:]]*enable_uart(=.*)?$" "$LINE"
        ;;
    camera)
        LINE="camera_auto_detect=0"
        [ "$ARG" = "enable" ] && LINE="camera_auto_detect=1"
        update_config_atomic "^[[:space:]]*camera_auto_detect(=.*)?$" "$LINE"
        ;;
    w1)
        LINE=""
        [ "$ARG" = "enable" ] && LINE="dtoverlay=w1-gpio"
        update_config_atomic "^[[:space:]]*dtoverlay=w1-gpio(,.*)?$" "$LINE"
        ;;
    pcie)
        LINE="dtparam=pciex1=off"
        [ "$ARG" = "enable" ] && LINE="dtparam=pciex1=on"
        update_config_atomic "^[[:space:]]*dtparam=pciex1(=.*)?$" "$LINE"
        ;;
    fan)
        case "$ARG" in
            60|70|80) update_config_atomic "^[[:space:]]*dtparam=fan_temp0(=.*)?$" "dtparam=fan_temp0=${ARG}000" ;;
            *) echo "Invalid fan threshold: $ARG" >&2; exit 2 ;;
        esac
        ;;
    wifi-powersave)
        install -d /etc/NetworkManager/conf.d
        if [ "$ARG" = "off" ]; then
            # 2 = disable Wi-Fi power saving permanently in NetworkManager
            printf '[connection]\nwifi.powersave = 2\n' > /etc/NetworkManager/conf.d/99-berry-wifi-powersave.conf
            iw dev wlan0 set power_save off 2>/dev/null || true
        else
            # 3 = enable default Wi-Fi power saving
            printf '[connection]\nwifi.powersave = 3\n' > /etc/NetworkManager/conf.d/99-berry-wifi-powersave.conf
            iw dev wlan0 set power_save on 2>/dev/null || true
        fi
        systemctl reload NetworkManager.service 2>/dev/null || true
        ;;
    sys-update)
        export DEBIAN_FRONTEND=noninteractive
        echo "=== [1/2] Updating APT repositories & Debian/Pi packages ==="
        apt-get update
        apt-get -y -o Dpkg::Options::="--force-confdef" -o Dpkg::Options::="--force-confold" upgrade
        if command -v flatpak >/dev/null 2>&1; then
            echo "=== [2/2] Updating Flatpak applications ==="
            flatpak update -y --noninteractive || true
        fi
        echo "=== Update complete ==="
        ;;
    sys-clean)
        export DEBIAN_FRONTEND=noninteractive
        echo "=== Removing unused dependencies & cleaning APT package cache ==="
        apt-get autoremove -y
        apt-get clean
        if command -v flatpak >/dev/null 2>&1; then
            flatpak uninstall --unused -y --noninteractive || true
        fi
        echo "=== Cleanup complete ==="
        ;;
    *)
        echo "Unsupported helper command: $CMD" >&2
        exit 2
        ;;
esac
