#!/bin/sh
# Trigger labwc native ToggleShowDesktop (Super+D)
set -eu
if command -v wtype >/dev/null 2>&1; then
    exec wtype -M logo -k d -m logo
fi
