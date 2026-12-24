#!/bin/bash -e
# Ensure proprietary/non-free bundled apps are removed for clean open-source compliance

on_chroot << 'EOF'
apt-get purge -y wolfram-engine scratch3 realvnc-vnc-server realvnc-vnc-viewer 2>/dev/null || true
apt-get autoremove -y --purge
EOF
