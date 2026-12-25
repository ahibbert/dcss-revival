#!/bin/bash
set -euo pipefail
ROOT=/Volumes/Mac-Development/MacMini/dcss-revival/src
LOG="$ROOT/ios/evidence/gui-sign-uitests-20261225.log"
exec >>"$LOG" 2>&1
echo "=== uitests GUI sign run $(date) ==="
cd "$ROOT"
exec "$ROOT/ios/build-sign-install-uitests.sh" --host-only
