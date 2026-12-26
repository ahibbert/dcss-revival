#!/bin/bash
# Rebuild the pinned SDL 2.32.10 static iOS archive with scene adoption.
# Only libSDL2.a in the DCSS iPhoneOS triplet is replaced.
set -euo pipefail
SRC=$(cd "$(dirname "$0")/.." && pwd -P)
ROOT=$(dirname "$SRC")
OUT="$ROOT/build-sdl-scene"
TRIPLET="$ROOT/sim-vcpkg/installed/arm64-iphoneos-dcss17"
DEST="$TRIPLET/lib/libSDL2.a"
BACKUP="$ROOT/sdl-stock-backup/libSDL2.a-2.32.10-stock"
PATCH="$SRC/ios/patches/sdl2-0005-uiscene-lifecycle.patch"
URL="https://github.com/libsdl-org/SDL/archive/refs/tags/release-2.32.10.tar.gz"
SHA512=d5622d6bb7266f7942a7b8ad43e8a22524893bf0c2ea1af91204838d9b78d32768843f6faa248757427b8404b8c6443776d4afa6b672cd8571a4e0c03a829383
mkdir -p "$OUT" "$(dirname "$BACKUP")"
TARBALL="$OUT/SDL-release-2.32.10.tar.gz"
for candidate in \
  /Volumes/Mac-Development/MacMini/wesnoth-revival/vcpkg/downloads/libsdl-org-SDL-release-2.32.10.tar.gz \
  /Volumes/Mac-Development/MacMini/starward/tools/vcpkg/downloads/libsdl-org-SDL-release-2.32.10.tar.gz; do
  if [ -f "$candidate" ]; then cp "$candidate" "$TARBALL"; break; fi
done
if [ ! -f "$TARBALL" ]; then curl -fL "$URL" -o "$TARBALL"; fi
printf '%s  %s\n' "$SHA512" "$TARBALL" | shasum -a 512 -c -
rm -rf "$OUT/source" "$OUT/build" "$OUT/install"
mkdir -p "$OUT/source"
tar -xzf "$TARBALL" --strip-components=1 -C "$OUT/source"
patch -d "$OUT/source" -p1 < "$PATCH"
SDK=$(xcrun --sdk iphoneos --show-sdk-path)
cmake -S "$OUT/source" -B "$OUT/build" -G "Unix Makefiles" \
  -DCMAKE_SYSTEM_NAME=iOS \
  -DCMAKE_OSX_SYSROOT="$SDK" \
  -DCMAKE_OSX_ARCHITECTURES=arm64 \
  -DCMAKE_OSX_DEPLOYMENT_TARGET=17.0 \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$OUT/install" \
  -DSDL_STATIC=ON -DSDL_SHARED=OFF -DSDL_LIBC=ON -DSDL_TEST=OFF
cmake --build "$OUT/build" --target SDL2-static --parallel "${JOBS:-4}"
NEW=$(find "$OUT/build" -type f -name libSDL2.a -print -quit)
[ -n "$NEW" ] || { echo "rebuilt libSDL2.a not found" >&2; exit 1; }
if [ ! -f "$BACKUP" ]; then cp -p "$DEST" "$BACKUP"; fi
cp "$NEW" "$DEST"
VERIFY="$OUT/archive-verification.txt"
mkdir -p "$OUT/verify"
(cd "$OUT/verify" && ar -x "$DEST" SDL_uikitappdelegate.m.o SDL_uikitwindow.m.o)
{
  echo "archive=$DEST"
  echo "SDLUIKitSceneDelegate implementation symbols (SDL_uikitappdelegate.m.o):"
  nm -gU "$OUT/verify/SDL_uikitappdelegate.m.o" | grep -E 'SDLUIKitSceneDelegate|SDL_UIKitGetConnectedScene' | head -20
  echo "scene adoption call (SDL_uikitwindow.m.o):"
  nm -m "$OUT/verify/SDL_uikitwindow.m.o" | grep SDL_UIKitGetConnectedScene
  echo "windowScene source reference:"
  grep -n 'windowScene' "$OUT/source/src/video/uikit/SDL_uikitwindow.m"
} | tee "$VERIFY"
grep -q SDLUIKitSceneDelegate "$VERIFY"
grep -q 'SDL_UIKitGetConnectedScene' "$VERIFY"
grep -q 'windowScene' "$VERIFY"
echo "SCENE SDL ARCHIVE VERIFIED"
