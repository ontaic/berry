#!/bin/sh
# Launch Task Manager (lxtask or btop in foot)
set -eu
if command -v lxtask >/dev/null 2>&1; then
    exec lxtask
fi
if command -v btop >/dev/null 2>&1 && command -v foot >/dev/null 2>&1; then
    exec foot -T "Task Manager" btop
fi
exec foot
