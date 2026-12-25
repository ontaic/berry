#!/bin/sh
# Toggle Windows-Style Bottom-Left Start Menu (nwg-menu if present, else wofi)

set -eu

for proc in nwg-menu wofi; do
    if pgrep -x "$proc" >/dev/null 2>&1; then
        pkill -x "$proc"
        exit 0
    fi
done

if command -v nwg-menu >/dev/null 2>&1; then
    exec nwg-menu \
        -va bottom -ha left -mb 4 -ml 4 \
        -is 24 -cats \
        -s menu-start.css \
        -fm pcmanfm \
        -term /usr/local/bin/berry-open-terminal \
        -cmd-lock "swaylock -f -c 0F1115" \
        -cmd-logout "labwc --exit" \
        -cmd-restart "systemctl reboot" \
        -cmd-shutdown "systemctl poweroff"
fi

exec wofi --conf "$HOME/.config/wofi/config" --style "$HOME/.config/wofi/style.css"
