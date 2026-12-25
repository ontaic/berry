#!/usr/bin/env bash
# Berry by Ontaic — OS image build entrypoint (pi-gen wrapper)
# Run on a Debian/Ubuntu Linux host or via Docker.
# Note: No default password is set; configure user via Raspberry Pi Imager or first boot.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PIGEN_DIR="${REPO_ROOT}/build/pi-gen/upstream"

if [ ! -d "$PIGEN_DIR" ]; then
    echo "Cloning official pi-gen (arm64 branch) into ${PIGEN_DIR}..."
    git clone --depth 1 --branch arm64 https://github.com/RPi-Distro/pi-gen.git "$PIGEN_DIR"
fi

cat <<EOF > "${PIGEN_DIR}/config"
IMG_NAME="berry-by-ontaic"
RELEASE="bookworm"
DEPLOY_COMPRESSION="xz"
LOCALE_DEFAULT="en_US.UTF-8"
KEYBOARD_KEYMAP="us"
KEYBOARD_LAYOUT="English (US)"
TIMEZONE_DEFAULT="UTC"
FIRST_USER_NAME="berry"
FIRST_USER_PASS="berry"
DISABLE_FIRST_BOOT_USER_RENAME=1
ENABLE_SSH=0
STAGE_LIST="stage0 stage1 stage2 ${REPO_ROOT}/build/pi-gen/stage-berry"
EOF

touch "${PIGEN_DIR}/stage2/SKIP_IMAGES"
touch "${REPO_ROOT}/build/pi-gen/stage-berry/EXPORT_IMAGE"

echo "Starting pi-gen Docker build for Berry by Ontaic..."
BERRY_REPO_ROOT="${REPO_ROOT}" "${PIGEN_DIR}/build-docker.sh"
