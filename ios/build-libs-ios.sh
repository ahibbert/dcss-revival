#!/bin/bash
# Stone Soup Revival — Stage B: iOS arm64 static libraries that the
# Wesnoth vcpkg tree does not already provide (Lua, SQLite).
# SDL2 / SDL2_image / FreeType / libpng / zlib come from the Wesnoth
# Revival vcpkg install root (same machine, same arm64-ios target,
# built for iOS 17) — verified in build-game-ios.sh.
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
OUT=$BUILD/libs
export TMPDIR=$WORK/tmp
mkdir -p "$TMPDIR" "$BUILD" "$OUT"
SYMBOLS_DIR=${SYMBOLS_DIR:-$(mktemp -d "$BUILD/symbols.XXXXXXXX")}
export SYMBOLS_DIR
LANE_LOCK="$WORK/build-ios/.ios-lane.lock"
mkdir -p "$(dirname "$LANE_LOCK")"
OWN_LANE_LOCK=0
if [ "${FRESHNESS_LANE_LOCK_HELD:-0}" != 1 ]; then
  if ! mkdir "$LANE_LOCK" 2>/dev/null; then
    echo "iOS build lane is already owned: $LANE_LOCK" >&2
    exit 1
  fi
  OWN_LANE_LOCK=1
  trap 'if [ "$OWN_LANE_LOCK" = 1 ]; then rmdir "$LANE_LOCK" 2>/dev/null || true; fi' EXIT
fi

TARGET=(-target "$TARGET_TRIPLE" -isysroot "$SDK")
RUN=$(basename "$(mktemp -d "$OUT/run.XXXXXXXX")")
LUA_OBJ="$OUT/$RUN/obj-lua"
mkdir -p "$LUA_OBJ"

echo "== Lua (plain, no JIT - LuaJIT is not viable on iOS) =="
LUA_OBJS=()
shopt -s nullglob
LUA_SOURCES=("$GAME"/contrib/lua/src/*.c)
((${#LUA_SOURCES[@]} > 0)) || { echo "missing Lua C sources" >&2; exit 1; }
for f in "${LUA_SOURCES[@]}"; do
  b=$(basename "$f" .c)
  case "$b" in lua|luac|print) continue;; esac
  obj="$LUA_OBJ/$b.o"
  if ! clang "${TARGET[@]}" -O2 -g -DLUA_USE_IOS -I"$GAME/contrib/lua/src" -c "$f" -o "$obj" >"$SYMBOLS_DIR/lua-$b.log" 2>&1; then
    cat "$SYMBOLS_DIR/lua-$b.log"
    exit 1
  fi
  LUA_OBJS+=("$obj")
done
((${#LUA_OBJS[@]} > 0)) || { echo "empty Lua object set" >&2; exit 1; }
LUA_TMP="$OUT/$RUN/liblua.a"
ar rcs "$LUA_TMP" "${LUA_OBJS[@]}"
mv -f "$LUA_TMP" "$OUT/liblua.a"

ls -la "$OUT"/*.a >"$SYMBOLS_DIR/archives-list.log" 2>&1
revival_verify_built_archives "$OUT/liblua.a" >"$SYMBOLS_DIR/archive-audit.log" 2>&1 || {
  cat "$SYMBOLS_DIR/archive-audit.log"
  exit 1
}
echo "STAGE B DONE"
