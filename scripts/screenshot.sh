#!/bin/sh
# Interactive Screenshot saved to ~/Pictures/Screenshots (Print key)
set -eu
DIR="$HOME/Pictures/Screenshots"
mkdir -p "$DIR"
FILE="$DIR/Screenshot-$(date +%Y-%m-%d_%H-%M-%S).png"

if command -v slurp >/dev/null 2>&1 && command -v grim >/dev/null 2>&1; then
    GEOM="$(slurp 2>/dev/null || true)"
    if [ -n "$GEOM" ]; then
        grim -g "$GEOM" "$FILE"
    else
        grim "$FILE"
    fi
    notify-send "Screenshot Saved" "$FILE" 2>/dev/null || true
fi
