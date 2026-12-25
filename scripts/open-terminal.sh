#!/bin/sh
# Launch native Wayland terminal
set -eu
for bin in foot lxterminal x-terminal-emulator; do
    if command -v "$bin" >/dev/null 2>&1; then
        exec "$bin" "$@"
    fi
done
