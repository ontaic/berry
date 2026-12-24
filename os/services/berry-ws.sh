#!/bin/sh
# Berry Workspace Switcher + Waybar Active Block Indicator (1..4)

set -eu

CACHE_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/berry"
mkdir -p "$CACHE_DIR"
WS_FILE="$CACHE_DIR/workspace"

if [ "${1:-}" = "--get" ]; then
    TARGET="${2:-1}"
    CUR="$(cat "$WS_FILE" 2>/dev/null || echo 1)"
    if [ "$CUR" = "$TARGET" ]; then
        printf '{"text":"%s","class":"active"}\n' "$TARGET"
    else
        printf '{"text":"%s","class":"inactive"}\n' "$TARGET"
    fi
    exit 0
fi

if [ "${1:-}" = "--set-only" ]; then
    printf '%s\n' "${2:-1}" > "$WS_FILE"
    pkill -RTMIN+8 waybar 2>/dev/null || true
    exit 0
fi

TARGET="${1:-1}"
case "$TARGET" in
    1|2|3|4)
        printf '%s\n' "$TARGET" > "$WS_FILE"
        if command -v wtype >/dev/null 2>&1; then
            wtype -M logo -k "$TARGET" -m logo 2>/dev/null || true
        fi
        pkill -RTMIN+8 waybar 2>/dev/null || true
        ;;
esac
