#!/bin/sh
# Launch native Raspberry Pi Control Centre (Trixie `rpcc` or Bookworm `rc_gui`)
set -eu
for bin in rpcc rc_gui lxappearance nm-connection-editor; do
    if command -v "$bin" >/dev/null 2>&1; then
        exec "$bin" "$@"
    fi
done
