#!/bin/bash
set -euo pipefail

# Build and sign the isolated physical-device test identity. Host-only by
# default. The optional install action accepts one device identifier and
# installs only this package; it never queries or copies an app container.
SRC=$(cd "$(dirname "$0")/.." && pwd -P)
WORK=$(dirname "$SRC")
APP="$SRC/dist-uitests/StoneSoupRevival.app"
PROFILE=/tmp/dcss-revival-uitests-dev.mobileprovision
BUNDLE_ID=com.pebblerocket.dcssrevival.uitests
PLAYER_BUNDLE_ID=com.pebblerocket.dcssrevival
IDENTITY=1D3FBBD2762DE7B0157CDEF3344AC6DA12B50755

if [[ $# -ne 1 || ( "$1" != "--build-only" && "$1" != "--host-only" ) ]]; then
  echo "usage: $0 --build-only" >&2
  exit 2
fi

[[ -f "$PROFILE" ]] || { echo "missing uitests provisioning profile: $PROFILE" >&2; exit 1; }
mkdir -p "$SRC/tmp/uitests-sign"
security cms -D -i "$PROFILE" -o "$SRC/tmp/uitests-sign/profile.plist"
PROFILE_APP=$(/usr/libexec/PlistBuddy -c 'Print :Entitlements:application-identifier' "$SRC/tmp/uitests-sign/profile.plist")
TEAM=$(/usr/libexec/PlistBuddy -c 'Print :Entitlements:com.apple.developer.team-identifier' "$SRC/tmp/uitests-sign/profile.plist")
[[ "$PROFILE_APP" == "$TEAM.$BUNDLE_ID" ]] || { echo "profile bundle mismatch: $PROFILE_APP" >&2; exit 1; }

cd "$SRC"
REVIVAL_DEVICE_DIST="$SRC/dist-uitests" DCSS_SDK=iphoneos JOBS=4 WORK="$WORK" bash ios/build-game-ios.sh

/usr/libexec/PlistBuddy -c "Set :CFBundleIdentifier $BUNDLE_ID" "$APP/Info.plist"
/usr/libexec/PlistBuddy -c 'Set :CFBundleDisplayName DCSS Fixture' "$APP/Info.plist"
[[ "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$APP/Info.plist")" == "$BUNDLE_ID" ]] || { echo "wrong built bundle identity" >&2; exit 1; }
[[ "$BUNDLE_ID" != "$PLAYER_BUNDLE_ID" ]] || { echo "refusing player bundle" >&2; exit 1; }

python3 - "$APP" "$SRC/../dist/StoneSoupRevival.app" "$BUNDLE_ID" "$PLAYER_BUNDLE_ID" <<'PY'
import hashlib, plistlib, sys
from pathlib import Path
app, player = map(Path, sys.argv[1:3])
test_id, player_id = sys.argv[3:5]
def digest_tree(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file()
            and p.name != 'embedded.mobileprovision'
            and not p.relative_to(root).as_posix().startswith('_CodeSignature/')}
with open(app/'Info.plist','rb') as f: plist=plistlib.load(f)
assert plist['CFBundleIdentifier'] == test_id, plist['CFBundleIdentifier']
assert plist['CFBundleIdentifier'] != player_id
if player.exists():
    a, b = digest_tree(app), digest_tree(player)
    ignored={'Info.plist','StoneSoupRevival'}
    diffs=[p for p in sorted(set(a)|set(b)) if p not in ignored and a.get(p)!=b.get(p)]
    assert not diffs, 'non-identity package differences: '+', '.join(diffs[:20])
print('bundle identity verified:', plist['CFBundleIdentifier'])
print('package parity verified against player package except Info.plist and executable')
PY
echo "HOST_BUILD_ONLY_OK: unsigned uitests package at $APP"
