#!/bin/bash
# GUI-session-only signing and single-device install for the prebuilt uitests app.
set -euo pipefail
SRC=$(cd "$(dirname "$0")/.." && pwd -P)
APP_SOURCE="$SRC/dist-uitests/StoneSoupRevival.app"
HOME_STAGE="$HOME/dcss-uitests-stage/StoneSoupRevival.app"
PROFILE=/tmp/dcss-revival-uitests-dev.mobileprovision
BUNDLE_ID=com.pebblerocket.dcssrevival.uitests
PLAYER_BUNDLE_ID=com.pebblerocket.dcssrevival
IDENTITY=1D3FBBD2762DE7B0157CDEF3344AC6DA12B50755

if [[ $# -gt 2 || ( $# -eq 1 && "$1" != "--sign-only" ) || ( $# -eq 2 && "$1" != "--install" ) ]]; then
  echo "usage: $0 --sign-only | --install DEVICE_IDENTIFIER" >&2
  exit 2
fi
if [[ $# -eq 2 && -z "$2" ]]; then
  echo "refusing empty device identifier" >&2
  exit 2
fi

if [[ "$1" == "--sign-only" ]]; then
  [[ -d "$APP_SOURCE" && ! -L "$APP_SOURCE" ]] || { echo "missing unsigned uitests build: $APP_SOURCE" >&2; exit 1; }
  [[ ! -e "$HOME_STAGE" && ! -L "$HOME_STAGE" ]] || { echo "refusing to replace existing GUI stage: $HOME_STAGE" >&2; exit 1; }
  [[ -f "$PROFILE" ]] || { echo "missing uitests provisioning profile: $PROFILE" >&2; exit 1; }
  [[ "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$APP_SOURCE/Info.plist")" == "$BUNDLE_ID" ]] || { echo "refusing wrong bundle ID in host build" >&2; exit 1; }
  [[ "$BUNDLE_ID" != "$PLAYER_BUNDLE_ID" ]] || { echo "refusing player bundle ID" >&2; exit 1; }
  mkdir -p "$(dirname "$HOME_STAGE")"
  cp -R "$APP_SOURCE" "$HOME_STAGE"
  mkdir -p "$HOME/dcss-uitests-stage/metadata"
  security cms -D -i "$PROFILE" -o "$HOME/dcss-uitests-stage/metadata/profile.plist"
  PROFILE_APP=$(/usr/libexec/PlistBuddy -c 'Print :Entitlements:application-identifier' "$HOME/dcss-uitests-stage/metadata/profile.plist")
  TEAM=$(/usr/libexec/PlistBuddy -c 'Print :Entitlements:com.apple.developer.team-identifier' "$HOME/dcss-uitests-stage/metadata/profile.plist")
  [[ "$PROFILE_APP" == "$TEAM.$BUNDLE_ID" ]] || { echo "profile bundle mismatch: $PROFILE_APP" >&2; exit 1; }
  python3 - "$HOME/dcss-uitests-stage/metadata/profile.plist" "$HOME/dcss-uitests-stage/metadata/entitlements.plist" <<'PY'
import plistlib, sys
with open(sys.argv[1], 'rb') as f: profile = plistlib.load(f)
with open(sys.argv[2], 'wb') as f: plistlib.dump(profile['Entitlements'], f)
PY
  cp "$PROFILE" "$HOME_STAGE/embedded.mobileprovision"
  /usr/bin/codesign -f -s "$IDENTITY" --entitlements "$HOME/dcss-uitests-stage/metadata/entitlements.plist" --timestamp=none "$HOME_STAGE"
  [[ "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$HOME_STAGE/Info.plist")" == "$BUNDLE_ID" ]] || { echo "bundle ID changed during signing" >&2; exit 1; }
  /usr/bin/codesign --verify --deep --strict --verbose=2 "$HOME_STAGE"
  security cms -D -i "$HOME_STAGE/embedded.mobileprovision" -o "$HOME/dcss-uitests-stage/metadata/embedded-profile.plist"
  EMBEDDED_UUID=$(/usr/libexec/PlistBuddy -c 'Print :UUID' "$HOME/dcss-uitests-stage/metadata/embedded-profile.plist")
  EXPECTED_UUID=$(/usr/libexec/PlistBuddy -c 'Print :UUID' "$HOME/dcss-uitests-stage/metadata/profile.plist")
  [[ "$EMBEDDED_UUID" == "$EXPECTED_UUID" ]] || { echo "embedded profile UUID mismatch" >&2; exit 1; }
  /usr/bin/codesign -dv --verbose=4 "$HOME_STAGE" 2> "$HOME/dcss-uitests-stage/metadata/codesign-display.txt"
  grep -Fxq "Identifier=$BUNDLE_ID" "$HOME/dcss-uitests-stage/metadata/codesign-display.txt" || { echo "signature identifier mismatch" >&2; exit 1; }
  echo "GUI_SIGN_OK bundle=$BUNDLE_ID profile_uuid=$EMBEDDED_UUID app=$HOME_STAGE"
  exit 0
fi

[[ -d "$HOME_STAGE" && ! -L "$HOME_STAGE" ]] || { echo "missing signed GUI-stage app" >&2; exit 1; }
[[ "$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$HOME_STAGE/Info.plist")" == "$BUNDLE_ID" ]] || { echo "refusing install: wrong bundle ID" >&2; exit 1; }
[[ "$BUNDLE_ID" != "$PLAYER_BUNDLE_ID" ]] || { echo "refusing player bundle ID" >&2; exit 1; }
/usr/bin/codesign --verify --deep --strict --verbose=2 "$HOME_STAGE"
/usr/bin/xcrun devicectl device install app --device "$2" "$HOME_STAGE"
echo "UITESTS_INSTALL_OK device=$2 bundle=$BUNDLE_ID"
