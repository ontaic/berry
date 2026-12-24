#!/bin/bash -e
# pi-gen stage-berry prerun: copy rootfs from stage2 (Raspberry Pi OS Lite)
if [ ! -d "${ROOTFS_DIR}" ]; then
    copy_previous
fi
