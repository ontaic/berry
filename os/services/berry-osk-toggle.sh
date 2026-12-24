#!/bin/sh
# Toggle Wayland On-Screen Keyboard (wvkbd) for 1024x600 capacitive touchscreens

set -eu

if pgrep -x wvkbd-mobintl >/dev/null 2>&1; then
    pkill -x wvkbd-mobintl
    exit 0
fi

for bin in wvkbd-mobintl squeekboard matchbox-keyboard; do
    if command -v "$bin" >/dev/null 2>&1; then
        if [ "$bin" = "wvkbd-mobintl" ]; then
            wvkbd-mobintl -L 210 --bg 121212ff --fg 181818ff --fg-sp 222222ff \
                --press ff3600ff --press-sp ff3600ff --text f1f1f1ff --text-sp f1f1f1ff &
        else
            "$bin" &
        fi
        exit 0
    fi
done
