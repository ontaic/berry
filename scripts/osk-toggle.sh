#!/bin/sh
# Toggle Wayland On-Screen Keyboard (squeekboard or wvkbd)
set -eu
for proc in squeekboard wvkbd-mobintl; do
    if pgrep -x "$proc" >/dev/null 2>&1; then
        pkill -x "$proc"
        exit 0
    fi
done

if command -v wvkbd-mobintl >/dev/null 2>&1; then
    wvkbd-mobintl -L 220 --bg 14161aff --fg 1b1e24ff --fg-sp 232730ff \
        --press 3b82f6ff --press-sp 3b82f6ff --text f1f3f5ff --text-sp f1f3f5ff &
    exit 0
fi

if command -v squeekboard >/dev/null 2>&1; then
    squeekboard &
    exit 0
fi
