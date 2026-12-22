#!/bin/bash
# Stone Soup Revival — Stage B: iOS arm64 static libraries that the
# Wesnoth vcpkg tree does not already provide (Lua, SQLite).
# SDL2 / SDL2_image / FreeType / libpng / zlib come from the Wesnoth
# Revival vcpkg install root (same machine, same arm64-ios target,
# built for iOS 17) — verified in build-game-ios.sh.
set -eu
WORK=/Volumes/Mac-Development/MacMini/dcss-revival
SRC=$WORK/src
GAME=$SRC/crawl-ref/source
OUT=$WORK/build-ios/libs
export TMPDIR=$WORK/tmp
mkdir -p "$TMPDIR" "$OUT/obj-lua" "$OUT/obj-sqlite"

SDK=$(xcrun --sdk iphoneos --show-sdk-path)
TARGET="-target arm64-apple-ios17.0 -isysroot $SDK"

echo "== Lua (plain, no JIT — LuaJIT is not viable on iOS) =="
if [ ! -f "$OUT/liblua.a" ]; then
  for f in "$GAME"/contrib/lua/src/*.c; do
    b=$(basename "$f" .c)
    case "$b" in lua|luac|print) continue;; esac
    clang $TARGET -O2 -DLUA_USE_IOS -I"$GAME/contrib/lua/src" -c "$f" -o "$OUT/obj-lua/$b.o"
  done
  ar rcs "$OUT/liblua.a" "$OUT"/obj-lua/*.o
fi

echo "== SQLite (amalgamation from contrib) =="
if [ ! -f "$OUT/libsqlite3.a" ]; then
  clang $TARGET -O2 -DSQLITE_THREADSAFE=1 -DSQLITE_ENABLE_FTS4 \
    -DSQLITE_DEFAULT_MEMSTATUS=0 -DSQLITE_OMIT_DEPRECATED \
    -I"$GAME/contrib/sqlite" -c "$GAME/contrib/sqlite/sqlite3.c" -o "$OUT/obj-sqlite/sqlite3.o"
  ar rcs "$OUT/libsqlite3.a" "$OUT/obj-sqlite/sqlite3.o"
fi

ls -la "$OUT"/*.a
echo "STAGE B DONE"
