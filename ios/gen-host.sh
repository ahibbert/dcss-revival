#!/bin/bash
# Stage A: generate iOS headers and tile assets in an isolated source archive.
set -euo pipefail

SRC=$(cd "$(dirname "$0")/.." && pwd -P)
[ "$(basename "$SRC")" = src ] || { echo "Expected a dedicated WORK/src checkout" >&2; exit 2; }
LOCAL_WORK=$(dirname "$SRC")
[ "${WORK:-$LOCAL_WORK}" = "$LOCAL_WORK" ] || { echo "WORK does not match this checkout" >&2; exit 2; }
export WORK="$LOCAL_WORK"
GAME=$SRC/crawl-ref/source
IOSDIR=$SRC/ios

mkdir -p "$WORK/tmp" "$WORK/build-host" "$WORK/build-ios"
export TMPDIR=$WORK/tmp
LANE_LOCK="$WORK/build-ios/.ios-lane.lock"
OWN_LANE_LOCK=0
if [ "${FRESHNESS_LANE_LOCK_HELD:-0}" = 1 ]; then
  [ -d "$LANE_LOCK" ] || { echo "Inherited iOS lane lock is missing" >&2; exit 1; }
else
  if ! mkdir "$LANE_LOCK" 2>/dev/null; then
    echo "iOS build lane is already owned: $LANE_LOCK" >&2
    exit 1
  fi
  OWN_LANE_LOCK=1
  trap 'if [ "$OWN_LANE_LOCK" = 1 ]; then rmdir "$LANE_LOCK" 2>/dev/null || true; fi' EXIT
fi

git -C "$SRC" diff --quiet HEAD -- || { echo "Tracked source inputs are not clean" >&2; exit 1; }
for sub in crawl-ref/source/contrib/libpng crawl-ref/source/contrib/zlib; do
  expected=$(git -C "$SRC" ls-tree HEAD "$sub" | awk '{print $3}')
  actual=$(git -C "$SRC/$sub" rev-parse HEAD)
  [ -n "$expected" ] && [ "$actual" = "$expected" ] || { echo "Submodule revision mismatch: $sub" >&2; exit 1; }
  git -C "$SRC/$sub" diff --quiet HEAD -- || { echo "Tracked submodule inputs are not clean: $sub" >&2; exit 1; }
done

PYTHONPATH="$WORK/tools/pylibs" python3 -B -s -c 'import os,pathlib,yaml,sys; root=pathlib.Path(os.environ["PYTHONPATH"]).resolve(); module=pathlib.Path(yaml.__file__).resolve(); print("PyYAML", yaml.__version__, module); sys.exit(0 if yaml.__version__ == "6.0.3" and root in module.parents else 1)' || {
  echo "Expected local PyYAML 6.0.3 under $WORK/tools/pylibs" >&2
  exit 1
}

case "${DCSS_SDK:-iphoneos}" in
  iphoneos) SDK_NAME=iphoneos; TARGET_TRIPLE=arm64-apple-ios17.0 ;;
  iphonesimulator) SDK_NAME=iphonesimulator; TARGET_TRIPLE=arm64-apple-ios17.0-simulator ;;
  *) echo "DCSS_SDK must be iphoneos or iphonesimulator" >&2; exit 2 ;;
esac
SDK=$(xcrun --sdk "$SDK_NAME" --show-sdk-path) || { echo "Missing selected SDK: $SDK_NAME" >&2; exit 2; }
case "$SDK_NAME:$SDK" in
  iphoneos:*iPhoneOS*.sdk|iphonesimulator:*iPhoneSimulator*.sdk) ;;
  *) echo "Unexpected SDK path: $SDK" >&2; exit 2 ;;
esac

RUN=$(mktemp -d "$WORK/build-host/stage.XXXXXXXX")
LOG="$RUN/stage-a.log"
mkdir -p "$RUN/archive"
exec > >(tee -a "$LOG") 2>&1
echo "Stage A source=$SRC work=$WORK sdk=$SDK_NAME target=$TARGET_TRIPLE run=$RUN"

run_logged() {
  local label=$1
  shift
  echo "== $label =="
  if "$@" >>"$LOG" 2>&1; then
    return 0
  else
    local rc=$?
    tail -n 80 "$LOG" >&2
    return "$rc"
  fi
}

GIT_VERSION=$(git -C "$SRC" describe)
echo "== archive committed crawl-ref =="
git -C "$SRC" archive --format=tar HEAD crawl-ref | tar -x -C "$RUN/archive"
STAGED_ROOT="$RUN/archive/crawl-ref"
STAGED_SRC="$STAGED_ROOT/source"
mkdir -p "$STAGED_SRC/contrib/libpng" "$STAGED_SRC/contrib/zlib"
git -C "$GAME/contrib/libpng" archive --format=tar HEAD | tar -x -C "$STAGED_SRC/contrib/libpng"
git -C "$GAME/contrib/zlib" archive --format=tar HEAD | tar -x -C "$STAGED_SRC/contrib/zlib"
printf '%s\n' "$GIT_VERSION" > "$STAGED_SRC/util/release_ver"

PROBE="$RUN/probe.cc"
printf 'int main() { return 0; }\n' > "$PROBE"
run_logged "probe $SDK_NAME C++ target" clang++ -fsyntax-only -target "$TARGET_TRIPLE" -isysroot "$SDK" -std=c++14 "$PROBE"

PYTHONPATH="$WORK/tools/pylibs"
export PYTHONPATH
# Species flags are joined from Python sets. Stabilize source order for rebuilds.
export PYTHONHASHSEED=0
cd "$STAGED_SRC"
echo "== perl generators =="
run_logged "art-data" perl util/art-data.pl
run_logged "cmd-name" perl util/cmd-name.pl
run_logged "gen-luatags" perl util/gen-luatags.pl
run_logged "gen-mi-enum" perl util/gen-mi-enum

echo "== python generators =="
run_logged "mon-gen" python3 -B -s util/mon-gen.py dat/mons/ util/mon-gen/ mon-data.h
run_logged "gen-mst" perl util/gen-mst.pl
run_logged "form-gen" python3 -B -s util/form-gen.py dat/forms/ util/form-gen/ transformation.h form-data.h
run_logged "species-gen" python3 -B -s util/species-gen.py dat/species/ util/species-gen/ species-data.h aptitudes.h species-groups.h species-type.h
run_logged "job-gen" python3 -B -s util/job-gen.py dat/jobs/ util/job-gen/ job-data.h job-groups.h job-type.h
run_logged "status-icon-sizes-gen" python3 -B -s util/status-icon-sizes-gen.py rltiles/icon-sizes.txt

echo "== version / compile-flag headers =="
printf '0.35.0\n' > .ver
run_logged "build.h" perl util/gen_ver.pl build.h
grep -Fq "#define CRAWL_VERSION_LONG \"$GIT_VERSION\"" build.h || { echo "Generated build.h version mismatch" >&2; exit 1; }
run_logged "compflag.h" perl util/gen-cflg.pl compflag.h "-DUSE_TILE -DUSE_TILE_LOCAL -DUSE_SDL -DUSE_GL -DUSE_GLES -DUSE_FT (iOS cross build)" "" "iOS" "arm64"
run_logged "config.h" python3 -B -s util/configure.py "clang++ -target $TARGET_TRIPLE -isysroot $SDK -std=c++14"

echo "== fresh host libpng and zlib =="
PNG_SRC="$STAGED_SRC/contrib/libpng"
ZLIB_SRC="$STAGED_SRC/contrib/zlib"
HOST="$RUN/host"
mkdir -p "$HOST/libpng/obj" "$HOST/tilegen"
cp "$PNG_SRC/scripts/pnglibconf.h.prebuilt" "$PNG_SRC/pnglibconf.h"
zlib_sources=(adler32 compress crc32 deflate infback inffast inflate inftrees trees uncompr zutil)
png_sources=(png pngerror pngget pngmem pngpread pngread pngrio pngrutil pngset pngtrans pngwio pngwrite pngwtran pngwutil pngrtran)
objects=()
for source in "${zlib_sources[@]}"; do
  obj="$HOST/libpng/obj/z-$source.o"
  run_logged "compile host zlib $source" clang -O2 -I"$ZLIB_SRC" -c "$ZLIB_SRC/$source.c" -o "$obj"
  objects+=("$obj")
done
for source in "${png_sources[@]}"; do
  obj="$HOST/libpng/obj/p-$source.o"
  run_logged "compile host libpng $source" clang -O2 -I"$PNG_SRC" -I"$ZLIB_SRC" -c "$PNG_SRC/$source.c" -o "$obj"
  objects+=("$obj")
done
run_logged "archive host libpng" ar rcs "$HOST/libpng/libpng.a" "${objects[@]}"

echo "== fresh tilegen =="
tile_objects=()
for source in tile tile_colour tile_page tile_list_processor main; do
  obj="$HOST/tilegen/$source.o"
  run_logged "compile tilegen $source" clang++ -O2 -std=c++14 -DUSE_TILE -I"$PNG_SRC" -I"$ZLIB_SRC" -I"$STAGED_SRC/rltiles" -c "$STAGED_SRC/rltiles/tool/$source.cc" -o "$obj"
  tile_objects+=("$obj")
done
run_logged "link tilegen" clang++ "${tile_objects[@]}" "$HOST/libpng/libpng.a" -o "$HOST/tilegen/tilegen.elf"

echo "== tile sheets and tiledef sources =="
for name in main dngn floor wall feat player gui icons; do
  (cd "$STAGED_SRC/rltiles" && run_logged "tilegen image $name" "$HOST/tilegen/tilegen.elf" -i "dc-$name.txt")
  (cd "$STAGED_SRC/rltiles" && run_logged "tilegen source $name" "$HOST/tilegen/tilegen.elf" -c "dc-$name.txt")
  cp "$STAGED_SRC/rltiles/$name.png" "$STAGED_SRC/dat/tiles/$name.png"
done

outputs=(
  .ver build.h compflag.h config.h art-data.h art-enum.h mon-data.h mon-mst.h cmd-name.h mi-enum.h
  form-data.h species-data.h aptitudes.h species-groups.h species-type.h
  job-data.h job-groups.h job-type.h dat/dlua/tags.lua rltiles/status-icon-sizes.h
  rltiles/dc-unrand.txt rltiles/tiledef-unrand.cc
)
for name in main dngn floor wall feat player gui icons; do
  outputs+=("rltiles/tiledef-$name.cc" "rltiles/tiledef-$name.h" "rltiles/$name.png" "dat/tiles/$name.png")
done
required=("${outputs[@]}" transformation.h rltiles/tiledef-unrand.h)
for rel in "${required[@]}"; do
  file="$STAGED_SRC/$rel"
  [ -f "$file" ] && [ ! -L "$file" ] || { echo "Missing generated output: $rel" >&2; exit 1; }
  case "$rel" in *dngn.png) ;; *) [ -s "$file" ] || { echo "Empty generated output: $rel" >&2; exit 1; } ;; esac
done
[ "$(cat "$STAGED_SRC/util/release_ver")" = "$GIT_VERSION" ] || { echo "Staged release version mismatch" >&2; exit 1; }

[ "$(git -C "$SRC" describe)" = "$GIT_VERSION" ] && git -C "$SRC" diff --quiet HEAD -- || {
  echo "Source changed during generation" >&2; exit 1;
}
echo "== publish generated outputs =="
mkdir -p "$RUN/backups"
for rel in "${outputs[@]}"; do
  dest="$GAME/$rel"
  if git -C "$SRC" ls-files --error-unmatch -- "crawl-ref/source/$rel" >/dev/null 2>&1; then
    echo "Refusing tracked generated destination: $rel" >&2
    exit 1
  fi
  git -C "$SRC" check-ignore -q -- "crawl-ref/source/$rel" || { echo "Generated destination is not ignored: $rel" >&2; exit 1; }
  parent=$(cd "$(dirname "$dest")" && pwd -P)
  [ "$parent" = "$(dirname "$dest")" ] || { echo "Refusing linked ancestor for $rel" >&2; exit 1; }
  [ ! -L "$dest" ] || { echo "Refusing symlink destination: $rel" >&2; exit 1; }
  if [ -e "$dest" ]; then
    [ -f "$dest" ] || { echo "Refusing non-file destination: $rel" >&2; exit 1; }
    mkdir -p "$RUN/backups/$(dirname "$rel")"
    cp -p "$dest" "$RUN/backups/$rel"
  fi
done
for rel in "${outputs[@]}"; do
  mkdir -p "$GAME/$(dirname "$rel")"
  cp -p "$STAGED_SRC/$rel" "$GAME/$rel"
done
echo "STAGE A DONE; staging and backups retained at $RUN"
