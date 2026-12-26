#!/bin/bash
# Stone Soup Revival — Stage C: compile the game for iOS arm64, link,
# and package an UNSIGNED .app (signing/install is sign-and-install.sh,
# which must run in the GUI session).
#
# The source list comes from the committed Android.mk for this checkout;
# Stage A refreshes its ignored generated headers and tile assets before
# the iOS compile, replacing only Android's SDL entry with ios_main.mm.
set -euo pipefail
SRC=$(cd "$(dirname "$0")/.." && pwd -P)
[ "$(basename "$SRC")" = src ] || { echo "Expected a dedicated WORK/src checkout" >&2; exit 2; }
LOCAL_WORK=$(dirname "$SRC")
[ "${WORK:-$LOCAL_WORK}" = "$LOCAL_WORK" ] || { echo "WORK does not match this checkout" >&2; exit 2; }
export WORK="$LOCAL_WORK"
GAME=$SRC/crawl-ref/source
IOSDIR=$SRC/ios
source "$IOSDIR/build-platform.sh"
revival_configure_build_platform
APP=$DIST/StoneSoupRevival.app
export TMPDIR=$WORK/tmp
mkdir -p "$TMPDIR" "$BUILD" "$DIST"
SYMBOLS_DIR=$(mktemp -d "$BUILD/symbols.XXXXXXXX")
export SYMBOLS_DIR
LANE_LOCK="$WORK/build-ios/.ios-lane.lock"
mkdir -p "$(dirname "$LANE_LOCK")"
if ! mkdir "$LANE_LOCK" 2>/dev/null; then
  echo "iOS build lane is already owned: $LANE_LOCK" >&2
  exit 1
fi
trap 'rmdir "$LANE_LOCK" 2>/dev/null || true' EXIT

OBJ=$(mktemp -d "$BUILD/obj.XXXXXXXX")
JOBS=${JOBS:-$(sysctl -n hw.ncpu)}
[[ "$JOBS" =~ ^[1-9][0-9]*$ ]] || { echo "JOBS must be a positive integer" >&2; exit 2; }

echo "== verify reusable vcpkg archives for $DCSS_SDK =="
revival_verify_vcpkg_archives
echo "png: $PNG_LIB"

echo "== regenerate committed-source headers and tiles =="
FRESHNESS_LANE_LOCK_HELD=1 WORK="$WORK" DCSS_SDK="$DCSS_SDK" "$IOSDIR/gen-host.sh"

echo "== GLES shim includes (iOS has <OpenGLES/...>, the GL wrapper wants <GLES/...>) =="
SHIM=$IOSDIR/gles-shim
mkdir -p "$SHIM/GLES" "$SHIM/GLES2"
printf '#pragma once\n#include <OpenGLES/ES1/gl.h>\n' > "$SHIM/GLES/gl.h"
printf '#pragma once\n#include <OpenGLES/ES1/glext.h>\n' > "$SHIM/GLES/glext.h"
printf '#pragma once\n#include <OpenGLES/ES2/gl.h>\n' > "$SHIM/GLES2/gl.h"
printf '#pragma once\n#include <OpenGLES/ES2/glext.h>\n' > "$SHIM/GLES2/gl2ext.h"
# SDL 2.32 no longer ships SDL_gles.h (the 2.0.7-era contrib SDL did);
# glwrapper-ogl.cc includes it on the non-Android GLES path. ES1 names
# the framebuffer-error constant with the _OES suffix (same value,
# 0x0506); the game guards it out on Android for the same reason.
printf '#pragma once\n#include <OpenGLES/ES1/gl.h>\n#include <OpenGLES/ES1/glext.h>\n#ifndef GL_INVALID_FRAMEBUFFER_OPERATION\n#define GL_INVALID_FRAMEBUFFER_OPERATION GL_INVALID_FRAMEBUFFER_OPERATION_OES\n#endif\n' > "$SHIM/SDL_gles.h"

echo "== extract source list from Android.mk =="
LIST=$BUILD/sources.txt
grep -o '\$(CRAWL_PATH)/[A-Za-z0-9_/.-]*\.cc' "$GAME/android-project/jni/src/Android.mk" \
  | sed -e 's|\$(CRAWL_PATH)/||' | sort -u > "$LIST"
[ -s "$LIST" ] || { echo "empty Android.mk source manifest: $LIST" >&2; exit 1; }
while IFS= read -r rel; do
  [[ "$rel" =~ ^[A-Za-z0-9_./-]+\.cc$ && "$rel" != /* && "/$rel/" != */../* ]] || { echo "invalid source path: $rel" >&2; exit 1; }
  [ -f "$GAME/$rel" ] || { echo "missing listed source: $GAME/$rel" >&2; exit 1; }
done < "$LIST"
echo "$(wc -l < "$LIST") game sources"

DEFINES="-DUSE_TILE -DUSE_TILE_LOCAL -DUSE_SDL -DUSE_GL -DUSE_GLES -DUSE_FT"
if [ "${STAGE1_TRACE:-0}" = "1" ]; then
  TRACE_REV=$(git -C "$SRC" rev-parse --short HEAD)
  DEFINES="$DEFINES -DREVIVAL_STAGE1_TRACE -DREVIVAL_STAGE1_TRACE_REV=$TRACE_REV"
fi
INCLUDES="-I$GAME -I$GAME/rltiles -I$VCPKG/include -I$VCPKG/include/SDL2 -I$VCPKG/include/freetype2 -I$VCPKG/include/libpng16 -I$GAME/contrib/lua/src -I$SHIM"
export GAME OBJ DEFINES INCLUDES IOSDIR TARGET_TRIPLE

compile_one() {
  local rel="$1"
  local obj="$OBJ/game/$rel.o"
  local src="$GAME/$rel"
  mkdir -p "$(dirname "$obj")"
  local extra=""
  if [ "$rel" = "main.cc" ]; then
    # The game's main() becomes crawl_main; ios_main.mm owns SDL_main.
    extra="-Dmain=crawl_main -DSDL_MAIN_HANDLED"
  fi
  local log="$SYMBOLS_DIR/game-${rel//\//_}.log"
  clang++ -target "$TARGET_TRIPLE" -isysroot "$SDK" -std=c++14 -O2 -g \
    $DEFINES $INCLUDES $extra -include "$IOSDIR/ios-prefix.h" -c "$src" -o "$obj" >"$log" 2>&1 || {
      echo "FAILED: $rel"; sed -n '1,25p' "$log"; return 1; }
}
export -f compile_one

echo "== rebuild Lua for this lane run =="
FRESHNESS_LANE_LOCK_HELD=1 WORK="$WORK" DCSS_SDK="$DCSS_SDK" VCPKG="$VCPKG" "$IOSDIR/build-libs-ios.sh"

mkdir -p "$OBJ/game"
echo "== compile game (parallel, $JOBS jobs) =="
xargs -P "$JOBS" -I FILE bash -c 'compile_one "$@"' _ FILE < "$LIST"
find "$OBJ" -name "*.err" -size +0c | head -5 || true

echo "== compile iOS entry shim =="
clang++ -target "$TARGET_TRIPLE" -isysroot "$SDK" -std=c++14 -O2 -g \
  $DEFINES $INCLUDES -c "$IOSDIR/ios_main.mm" -o "$OBJ/ios_main.o" >"$SYMBOLS_DIR/ios_main.log" 2>&1

echo "== compile iOS touch controls =="
clang++ -target "$TARGET_TRIPLE" -isysroot "$SDK" -std=c++14 -O2 -g \
  $DEFINES $INCLUDES -c "$IOSDIR/ios_controls.mm" -o "$OBJ/ios_controls.o" >"$SYMBOLS_DIR/ios_controls.log" 2>&1

LINK_OBJS=()
while IFS= read -r rel; do LINK_OBJS+=("$OBJ/game/$rel.o"); done < "$LIST"
LINK_OBJS+=("$OBJ/ios_main.o" "$OBJ/ios_controls.o")
echo "== link =="
clang++ -target "$TARGET_TRIPLE" -isysroot "$SDK" -O2 -g \
  "${LINK_OBJS[@]}" \
  "$BUILD/libs/liblua.a" \
  "$VCPKG/lib/libSDL2_image.a" "$VCPKG/lib/libSDL2main.a" "$VCPKG/lib/libSDL2.a" \
  "$VCPKG/lib/libfreetype.a" "$VCPKG/lib/libbz2.a" "$VCPKG/lib/libbrotlidec.a" "$VCPKG/lib/libbrotlicommon.a" "$PNG_LIB" \
  "$VCPKG/lib/libjpeg.a" "$VCPKG/lib/libwebp.a" "$VCPKG/lib/libwebpdemux.a" "$VCPKG/lib/libwebpdecoder.a" \
  "$VCPKG/lib/libz.a" -lsqlite3 \
  -framework CoreVideo -framework CoreAudio -framework AudioToolbox \
  -framework AVFoundation -framework CoreBluetooth -framework CoreGraphics \
  -framework CoreMotion -framework Foundation -weak_framework GameController \
  -framework Metal -framework OpenGLES -framework QuartzCore -framework UIKit \
  -weak_framework CoreHaptics -framework ImageIO -framework CoreImage \
  -liconv -lm -ldl \
  -o "$BUILD/StoneSoupRevival"

vtool -show-build "$BUILD/StoneSoupRevival" >"$SYMBOLS_DIR/vtool.log" 2>&1
BUILD_INFO=$(cat "$SYMBOLS_DIR/vtool.log")
if [ "$DCSS_SDK" = iphoneos ]; then EXPECTED_PLATFORM=IOS; else EXPECTED_PLATFORM=IOSSIMULATOR; fi
printf '%s\n' "$BUILD_INFO" | awk -v expected="$EXPECTED_PLATFORM" '$1 == "platform" { if ($2 != expected) bad=1; seen++ } END { exit !(seen && !bad) }' || { echo "Unexpected linked platform" >&2; exit 1; }
printf '%s\n' "$BUILD_INFO" | awk '$1 == "minos" { if ($2 != "17.0") bad=1; seen++ } END { exit !(seen && !bad) }' || { echo "Unexpected linked minimum OS" >&2; exit 1; }

DSYM="$SYMBOLS_DIR/StoneSoupRevival.dSYM"
xcrun dsymutil "$BUILD/StoneSoupRevival" -o "$DSYM" >"$SYMBOLS_DIR/dsymutil.log" 2>&1
DSYM_BINARY="$DSYM/Contents/Resources/DWARF/StoneSoupRevival"
xcrun dwarfdump --uuid "$BUILD/StoneSoupRevival" >"$SYMBOLS_DIR/executable-uuid.log" 2>&1
xcrun dwarfdump --uuid "$DSYM_BINARY" >"$SYMBOLS_DIR/dsym-uuid.log" 2>&1
awk '/^UUID:/ { print $2, $3 }' "$SYMBOLS_DIR/executable-uuid.log" >"$SYMBOLS_DIR/executable-uuid.txt"
awk '/^UUID:/ { print $2, $3 }' "$SYMBOLS_DIR/dsym-uuid.log" >"$SYMBOLS_DIR/dsym-uuid.txt"
[ -s "$SYMBOLS_DIR/executable-uuid.txt" ] && cmp -s "$SYMBOLS_DIR/executable-uuid.txt" "$SYMBOLS_DIR/dsym-uuid.txt" || { echo "Executable and dSYM UUIDs do not match" >&2; exit 1; }
xcrun lipo -archs "$BUILD/StoneSoupRevival" >"$SYMBOLS_DIR/executable-arch.log" 2>&1
xcrun lipo -archs "$DSYM_BINARY" >"$SYMBOLS_DIR/dsym-arch.log" 2>&1
cmp -s "$SYMBOLS_DIR/executable-arch.log" "$SYMBOLS_DIR/dsym-arch.log" && [ "$(cat "$SYMBOLS_DIR/executable-arch.log")" = arm64 ] || { echo "Executable and dSYM architectures do not match arm64" >&2; exit 1; }
xcrun dwarfdump --debug-line "$DSYM_BINARY" >"$SYMBOLS_DIR/debug-line.log" 2>&1
grep -Eq '^[[:space:]]*0x[[:xdigit:]]{8,}[[:space:]]+[0-9]+' "$SYMBOLS_DIR/debug-line.log" || { echo "dSYM has no debug line address rows" >&2; exit 1; }
grep -Fq 'ios_main.mm' "$SYMBOLS_DIR/debug-line.log" || { echo "dSYM line table is missing ios_main.mm" >&2; exit 1; }

echo "== package .app =="
if [ -e "$APP" ] || [ -L "$APP" ]; then
  PREVIOUS=$(mktemp -d "$DIST/previous.XXXXXXXX")
  mv "$APP" "$PREVIOUS/"
fi
mkdir -p "$APP/crawldata"
cp "$BUILD/StoneSoupRevival" "$APP/StoneSoupRevival"
chmod +x "$APP/StoneSoupRevival"
cp "$IOSDIR/Info.plist" "$APP/Info.plist"
cp "$IOSDIR/PrivacyInfo.xcprivacy" "$APP/PrivacyInfo.xcprivacy"
if [ "$DCSS_SDK" = iphoneos ]; then
  EXPECTED_PLATFORMS='["iPhoneOS"]'
else
  EXPECTED_PLATFORMS='["iPhoneSimulator"]'
fi
plutil -replace CFBundleSupportedPlatforms -json "$EXPECTED_PLATFORMS" "$APP/Info.plist"
[ "$(plutil -extract CFBundleSupportedPlatforms json -o - "$APP/Info.plist")" = "$EXPECTED_PLATFORMS" ] || { echo "Supported platforms plist readback failed" >&2; exit 1; }
if [ "$DCSS_SDK" = iphonesimulator ]; then
  plutil -replace CFBundleIdentifier -string com.pebblerocket.dcssrevival.uitests "$APP/Info.plist"
  plutil -replace CFBundleDisplayName -string 'DCSS Fixture' "$APP/Info.plist"
  [ "$(plutil -extract CFBundleIdentifier raw -o - "$APP/Info.plist")" = com.pebblerocket.dcssrevival.uitests ] || { echo "Simulator bundle identifier readback failed" >&2; exit 1; }
  [ "$(plutil -extract CFBundleDisplayName raw -o - "$APP/Info.plist")" = 'DCSS Fixture' ] || { echo "Simulator display name readback failed" >&2; exit 1; }
  [ "$(plutil -extract MinimumOSVersion raw -o - "$APP/Info.plist")" = 17.0 ] || { echo "Simulator minimum OS readback failed" >&2; exit 1; }
fi

# crawldata = the installed crawl_dir layout (see upstream install-data):
# the whole dat/ tree (incl. generated tile sheets + tags.lua), plus
# settings/, docs/, CREDITS, and the DejaVu fonts in dat/tiles.
cp -R "$GAME/dat" "$APP/crawldata/dat"
cp "$GAME/contrib/fonts/DejaVuSans.ttf" "$GAME/contrib/fonts/DejaVuSansMono.ttf" "$APP/crawldata/dat/tiles/"
cp -R "$SRC/crawl-ref/settings" "$APP/crawldata/settings"
mkdir -p "$APP/crawldata/docs"
cp "$SRC"/crawl-ref/docs/*.txt "$SRC"/crawl-ref/docs/*.md "$APP/crawldata/docs/" 2>/dev/null || true
cp -R "$SRC/crawl-ref/docs/develop" "$APP/crawldata/docs/develop" 2>/dev/null || true
cp -R "$SRC/crawl-ref/docs/license" "$APP/crawldata/docs/license" 2>/dev/null || true
cp "$SRC/crawl-ref/CREDITS.txt" "$APP/crawldata/docs/"
cp "$IOSDIR/init.txt" "$APP/crawldata/init.txt"
if [ ! -f "$APP/crawldata/dat/dlua/loadmaps.lua" ]; then
  { echo "-- Autogenerated list of maps to load and compile:"
    (cd "$GAME" && find dat -name '*.des' | LC_ALL=C sort | sed 's:dat/::' \
      | while read -r x; do echo "dgn.load_des_file('$x')"; done)
  } > "$APP/crawldata/dat/dlua/loadmaps.lua"
fi

NOTICES="$APP/crawldata/docs/notices"
python3 "$IOSDIR/package-notices.py" "$SRC" "$VCPKG" "$NOTICES"
[ -s "$APP/crawldata/docs/CREDITS.txt" ] || { echo "Missing or empty CREDITS" >&2; exit 1; }
[ -s "$SRC/LICENSE" ] || { echo "Missing or empty DCSS license" >&2; exit 1; }
[ -s "$APP/PrivacyInfo.xcprivacy" ] || { echo "Missing or empty privacy manifest" >&2; exit 1; }
notice_count=0
for notice in "$NOTICES"/*.txt; do
  [ -s "$notice" ] || { echo "Missing or empty notice: $notice" >&2; exit 1; }
  notice_count=$((notice_count + 1))
done
[ "$notice_count" -eq 14 ] || { echo "Expected 14 generated notices, found $notice_count" >&2; exit 1; }
[ -s "$NOTICES/SHA256.json" ] || { echo "Missing notice digest manifest" >&2; exit 1; }

ICON="$GAME/dat/tiles/stone_soup_icon-512x512.png"
sips -z 120 120 "$ICON" --out "$APP/AppIcon60x60@2x.png" >/dev/null
sips -z 152 152 "$ICON" --out "$APP/AppIcon76x76@2x.png" >/dev/null
sips -z 167 167 "$ICON" --out "$APP/AppIcon83.5x83.5@2x.png" >/dev/null
sips -z 1024 1024 "$ICON" --out "$APP/AppIcon1024.png" >/dev/null

echo "Bundle size: $(du -sh "$APP" | cut -f1)"
echo "STAGE C DONE: $APP (unsigned)"
