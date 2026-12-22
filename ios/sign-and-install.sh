#!/bin/bash
# Stone Soup Revival — sign the packaged app and install it on the two
# test devices, then launch it on each with console capture.
#
# MUST run in the GUI session (LaunchAgent): SSH sessions cannot use
# the signing keychain on this machine. Modelled directly on the
# Wesnoth Revival script of the same name. Output goes to the log named
# in the LaunchAgent's StandardOutPath.
export HOME=/Users/aydinsareff-hibbert
W=/Volumes/Mac-Development/MacMini/dcss-revival
APP=$W/dist/StoneSoupRevival.app
PROFILE=/tmp/dcss-revival-dev.mobileprovision
IDENTITY=1D3FBBD2762DE7B0157CDEF3344AC6DA12B50755
BUNDLE_ID=com.pebblerocket.dcssrevival
IPAD=00008122-001848C43A9A801C
IPHONE=00008140-000C31683A01801C

echo "=== SIGN+INSTALL START $(date) ==="

# Stage the app onto the internal disk: processes in this GUI agent
# cannot write to the external work volume (TCC), and codesign must
# write into the bundle.
STAGE=$HOME/dcss-stage
rm -rf "$STAGE"
mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/StoneSoupRevival.app"
APP=$STAGE/StoneSoupRevival.app
echo "staged at $APP"

# Entitlements derived from the provisioning profile.
security cms -D -i "$PROFILE" > /tmp/dcss-profile.plist 2>/dev/null
python3 - <<'PYEOF'
import plistlib
with open("/tmp/dcss-profile.plist", "rb") as f:
    prof = plistlib.load(f)
ent_src = prof["Entitlements"]
ent = {
    "application-identifier": ent_src["application-identifier"],
    "com.apple.developer.team-identifier": ent_src["com.apple.developer.team-identifier"],
    "get-task-allow": True,
    "keychain-access-groups": ent_src.get("keychain-access-groups", []),
}
with open("/tmp/dcss-entitlements.plist", "wb") as f:
    plistlib.dump(ent, f)
import hashlib
certs = prof.get("DeveloperCertificates", [])
hashes = [hashlib.sha1(c).hexdigest().upper() for c in certs]
print("profile certs:", len(certs))
print("identity in profile:", "1D3FBBD2762DE7B0157CDEF3344AC6DA12B50755" in hashes)
PYEOF

cp "$PROFILE" "$APP/embedded.mobileprovision"
/usr/bin/codesign -f -s $IDENTITY --entitlements /tmp/dcss-entitlements.plist --timestamp=none "$APP"
echo "CODESIGN_EXIT=$?"
/usr/bin/codesign -v "$APP" && echo "VERIFY_OK"

for DEV in $IPHONE $IPAD; do
  echo "=== DEVICE $DEV ==="
  /usr/bin/xcrun devicectl device install app --device $DEV "$APP"
  echo "INSTALL_EXIT=$?"
  /usr/bin/xcrun devicectl device info apps --device $DEV 2>/dev/null | grep -i -A1 "stonesoup\|dcss\|crawl"
  echo "--- launch with console (45s) ---"
  /usr/bin/xcrun devicectl device process launch --device $DEV --terminate-existing --console $BUNDLE_ID > /tmp/dcss-console-$DEV.log 2>&1 &
  LPID=$!
  sleep 45
  kill $LPID 2>/dev/null
  wait $LPID 2>/dev/null
  tail -60 /tmp/dcss-console-$DEV.log
  echo "--- processes ---"
  /usr/bin/xcrun devicectl device info processes --device $DEV 2>/dev/null | grep -i "stonesoup\|crawl"
  echo "--- screenshot ---"
  /usr/bin/xcrun devicectl device capture screenshot --device $DEV /tmp/dcss-shot-$DEV.png 2>&1 | tail -1
  ls -la /tmp/dcss-shot-$DEV.png 2>/dev/null
  echo "--- app data container ---"
  rm -rf /tmp/dcss-container-$DEV
  /usr/bin/xcrun devicectl device copy from --device $DEV --domain-type appDataContainer --domain-identifier $BUNDLE_ID --source . --destination /tmp/dcss-container-$DEV 2>&1 | tail -2
  find /tmp/dcss-container-$DEV -maxdepth 5 2>/dev/null | head -40
done

echo "=== SIGN+INSTALL DONE $(date) ==="
