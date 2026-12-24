#!/bin/sh
# Berry by Ontaic — Hardware-aware performance profile selector
# Enables subtle compositor polish on Pi 4/5 (>= 2 GB RAM) and auto-disables
# animations/shadows on older or memory-constrained boards (Pi 3, Zero 2 W).

set -eu

MODEL_FILE="/proc/device-tree/model"
MODEL="unknown"
if [ -r "$MODEL_FILE" ]; then
    MODEL="$(tr -d '\0' < "$MODEL_FILE")"
fi

TOTAL_RAM_KB="$(awk '/MemTotal/ {print $2}' /proc/meminfo 2>/dev/null || echo 0)"
TOTAL_RAM_MB=$((TOTAL_RAM_KB / 1024))

PERF_TIER="low"
case "$MODEL" in
    *"Pi 5"*|*"Pi 500"*|*"Pi 4"*|*"Pi 400"*)
        if [ "$TOTAL_RAM_MB" -ge 1800 ]; then
            PERF_TIER="high"
        fi
        ;;
esac

mkdir -p "${XDG_RUNTIME_DIR:-/tmp}/berry"
cat <<EOF > "${XDG_RUNTIME_DIR:-/tmp}/berry/perf-tier.env"
BERRY_BOARD_MODEL="$MODEL"
BERRY_RAM_MB="$TOTAL_RAM_MB"
BERRY_PERF_TIER="$PERF_TIER"
EOF

if [ "$PERF_TIER" = "low" ]; then
    # Disable GTK animations globally on low-power boards
    gsettings set org.gnome.desktop.interface enable-animations false 2>/dev/null || true
else
    gsettings set org.gnome.desktop.interface enable-animations true 2>/dev/null || true
fi
