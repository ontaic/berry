#!/bin/sh
# Toggle Wayland On-Screen Keyboard (wvkbd / squeekboard)

set -eu

if pgrep -x wvkbd-mobintl >/dev/null 2>&1; then
    pkill -x wvkbd-mobintl
    exit 0
fi
if pgrep -x squeekboard >/dev/null 2>&1; then
    pkill -x squeekboard
    exit 0
fi

if command -v wvkbd-mobintl >/dev/null 2>&1; then
    wvkbd-mobintl -L 220 --bg 121212ff --fg 181818ff --fg-sp 222222ff \
        --press ff3600ff --press-sp ff3600ff --text f1f1f1ff --text-sp f1f1f1ff &
    exit 0
fi

if command -v squeekboard >/dev/null 2>&1; then
    squeekboard &
    exit 0
fi

notify-send "On-Screen Keyboard" "Install 'wvkbd' via App Store or apt." 2>/dev/null || true
