#!/bin/sh
# Launch preferred installed Wayland browser
set -eu
for bin in firefox-esr firefox chromium chromium-browser; do
    if command -v "$bin" >/dev/null 2>&1; then
        exec "$bin" "$@"
    fi
done
