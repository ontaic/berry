#!/usr/bin/env bash
# Backwards-compatible wrapper forwarding to top-level ./install.sh
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec "${REPO_ROOT}/install.sh" "$@"
