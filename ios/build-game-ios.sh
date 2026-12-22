#!/bin/bash
# Stone Soup Revival — Stage C: compile the game for iOS arm64, link,
# and package an UNSIGNED .app (signing/install is sign-and-install.sh,
# which must run in the GUI session).
#
# Source list comes from upstream's own Android build
# (android-project/jni/src/Android.mk) — the reference mobile build of
# this exact tiles client — minus the Android SDL entry, which is
# replaced by ios/ios_main.mm.
set -eu
WORK=/Volumes/Mac-Development/MacMini/dcss-revival
SRC=$WORK/src
GAME=$SRC/crawl-ref/source
IOSDIR=$SRC/ios
BUILD=$WORK/build-ios
OBJ=$BUILD/obj
DIST=$WORK/dist
APP=$DIST/StoneSoupRevival.app
VCPKG=/Volumes/Mac-Development/MacMini/wesnoth-revival/vcpkg-installed-ios/arm64-ios-revival
export TMPDIR=$WORK/tmp
mkdir -p "$TMPDIR" "$OBJ" "$DIST"

SDK=$(xcrun --sdk iphoneos --show-sdk-path)
JOBS=$(sysctl -n hw.ncpu)

echo "== verify reusable vcpkg libs =="
for lib in libSDL2.a libSDL2main.a libSDL2_image.a libfreetype.a libz.a; do
  [ -f "$VCPKG/lib/$lib" ] || { echo "MISSING $VCPKG/lib/$lib"; exit 1; }
done
PNG_LIB="$VCPKG/lib/libpng16.a"; [ -f "$PNG_LIB" ] || PNG_LIB="$VCPKG/lib/libpng.a"
echo "png: $PNG_LIB"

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
echo "$(wc -l < "$LIST") game sources"

DEFINES="-DUSE_TILE -DUSE_TILE_LOCAL -DUSE_SDL -DUSE_GL -DUSE_GLES -DUSE_FT"
INCLUDES="-I$GAME -I$GAME/rltiles -I$VCPKG/include -I$VCPKG/include/SDL2 -I$VCPKG/include/freetype2 -I$VCPKG/include/libpng16 -I$GAME/contrib/lua/src -I$GAME/contrib/sqlite -I$SHIM"
export GAME OBJ DEFINES INCLUDES SDK IOSDIR

compile_one() {
  local rel="$1"
  local obj="$OBJ/$(echo "$rel" | tr '/' '_').o"
  local src="$GAME/$rel"
  if [ -f "$obj" ] && [ "$obj" -nt "$src" ]; then return 0; fi
  local extra=""
  if [ "$rel" = "main.cc" ]; then
    # The game's main() becomes crawl_main; ios_main.mm owns SDL_main.
    extra="-Dmain=crawl_main -DSDL_MAIN_HANDLED"
  fi
  clang++ -target arm64-apple-ios17.0 -isysroot "$SDK" -std=c++14 -O2 \
    $DEFINES $INCLUDES $extra -include "$IOSDIR/ios-prefix.h" -c "$src" -o "$obj" 2> "$obj.err" || {
      echo "FAILED: $rel"; sed -n '1,25p' "$obj.err"; return 1; }
}
export -f compile_one

echo "== compile game (parallel, $JOBS jobs) =="
xargs -P "$JOBS" -I FILE bash -c 'compile_one "$@"' _ FILE < "$LIST"
find "$OBJ" -name "*.err" -size +0c | head -5 || true

echo "== compile iOS entry shim =="
clang++ -target arm64-apple-ios17.0 -isysroot "$SDK" -std=c++14 -O2 \
  $INCLUDES -c "$IOSDIR/ios_main.mm" -o "$OBJ/ios_main.o"

echo "== compile iOS touch controls =="
clang++ -target arm64-apple-ios17.0 -isysroot "$SDK" -std=c++14 -O2 \
  $INCLUDES -c "$IOSDIR/ios_controls.mm" -o "$OBJ/ios_controls.o"

echo "== link =="
clang++ -target arm64-apple-ios17.0 -isysroot "$SDK" -O2 \
  "$OBJ"/*.o \
  "$BUILD/libs/liblua.a" "$BUILD/libs/libsqlite3.a" \
  "$VCPKG/lib/libSDL2_image.a" "$VCPKG/lib/libSDL2main.a" "$VCPKG/lib/libSDL2.a" \
  "$VCPKG/lib/libfreetype.a" "$VCPKG/lib/libbz2.a" "$VCPKG/lib/libbrotlidec.a" "$VCPKG/lib/libbrotlicommon.a" "$PNG_LIB" \
  "$VCPKG/lib/libjpeg.a" "$VCPKG/lib/libwebp.a" "$VCPKG/lib/libwebpdemux.a" "$VCPKG/lib/libwebpdecoder.a" \
  "$VCPKG/lib/libz.a" \
  -framework CoreVideo -framework CoreAudio -framework AudioToolbox \
  -framework AVFoundation -framework CoreBluetooth -framework CoreGraphics \
  -framework CoreMotion -framework Foundation -weak_framework GameController \
  -framework Metal -framework OpenGLES -framework QuartzCore -framework UIKit \
  -weak_framework CoreHaptics -framework ImageIO -framework CoreImage \
  -liconv -lm -ldl \
  -o "$BUILD/StoneSoupRevival"

echo "== package .app =="
rm -rf "$APP"
mkdir -p "$APP/crawldata"
cp "$BUILD/StoneSoupRevival" "$APP/StoneSoupRevival"
chmod +x "$APP/StoneSoupRevival"
cp "$IOSDIR/Info.plist" "$APP/Info.plist"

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

ICON="$GAME/dat/tiles/stone_soup_icon-512x512.png"
sips -z 120 120 "$ICON" --out "$APP/AppIcon60x60@2x.png" >/dev/null
sips -z 152 152 "$ICON" --out "$APP/AppIcon76x76@2x.png" >/dev/null
sips -z 167 167 "$ICON" --out "$APP/AppIcon83.5x83.5@2x.png" >/dev/null
sips -z 1024 1024 "$ICON" --out "$APP/AppIcon1024.png" >/dev/null

echo "Bundle size: $(du -sh "$APP" | cut -f1)"
echo "STAGE C DONE: $APP (unsigned)"
