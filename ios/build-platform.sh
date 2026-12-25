#!/bin/bash

revival_configure_build_platform() {
  DCSS_SDK=${DCSS_SDK:-iphoneos}
  case "$DCSS_SDK" in
    iphoneos)
      SDK=$(xcrun --sdk iphoneos --show-sdk-path) || { echo "Missing iphoneos SDK" >&2; exit 2; }
      [[ "$(basename "$SDK")" == iPhoneOS*.sdk ]] || { echo "Unexpected iphoneos SDK: $SDK" >&2; exit 2; }
      TARGET_TRIPLE=arm64-apple-ios17.0
      BUILD=$WORK/build-ios
      DIST=$WORK/dist
      ;;
    iphonesimulator)
      SDK=$(xcrun --sdk iphonesimulator --show-sdk-path) || { echo "Missing iphonesimulator SDK" >&2; exit 2; }
      [[ "$(basename "$SDK")" == iPhoneSimulator*.sdk ]] || { echo "Unexpected iphonesimulator SDK: $SDK" >&2; exit 2; }
      TARGET_TRIPLE=arm64-apple-ios17.0-simulator
      BUILD=$WORK/build-sim
      DIST=$WORK/dist-sim
      ;;
    *) echo "DCSS_SDK must be iphoneos or iphonesimulator" >&2; exit 2 ;;
  esac
  if [[ "$DCSS_SDK" = iphoneos && -n "${REVIVAL_DEVICE_DIST:-}" ]]; then
    DIST=$REVIVAL_DEVICE_DIST
  fi
  VCPKG=${VCPKG:-$WORK/sim-vcpkg/installed/arm64-$DCSS_SDK-dcss17}
  export DCSS_SDK SDK TARGET_TRIPLE BUILD DIST VCPKG
}

revival_verify_vcpkg_archives() {
  local png="$VCPKG/lib/libpng16.a"
  [[ -f "$png" ]] || png="$VCPKG/lib/libpng.a"
  local archives=(
    "$VCPKG/lib/libSDL2.a" "$VCPKG/lib/libSDL2main.a" "$VCPKG/lib/libSDL2_image.a"
    "$VCPKG/lib/libfreetype.a" "$VCPKG/lib/libbz2.a" "$VCPKG/lib/libbrotlidec.a"
    "$VCPKG/lib/libbrotlicommon.a" "$VCPKG/lib/libjpeg.a" "$VCPKG/lib/libwebp.a"
    "$VCPKG/lib/libwebpdemux.a" "$VCPKG/lib/libwebpdecoder.a" "$VCPKG/lib/libz.a" "$png"
  )
  python3 "$IOSDIR/verify-apple-archives.py" "$DCSS_SDK" "${archives[@]}"
  PNG_LIB=$png
}

revival_verify_built_archives() {
  python3 "$IOSDIR/verify-apple-archives.py" "$DCSS_SDK" "$@"
}
