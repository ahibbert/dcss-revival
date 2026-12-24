# Reproducing the unsigned iOS builds

Use a dedicated directory on the development SSD. Its src child must be a clean committed checkout with the pinned submodules. Install no packages during the build. Put a verified local copy of PyYAML 6.0.3 in $WORK/tools/pylibs. The build runs ios/gen-host.sh under the same lock, compiles fresh host tools and publishes validated headers and tiles from the committed source. It keeps previous generated inputs under build-host. Keep player data, signing files and credentials outside this tree.

Use a login shell. Set WORK to the physical parent of src. Put a private copy of vcpkg and its approved downloads in $WORK/sim-vcpkg, including its licenses, ports, triplets, scripts and host tools. The name covers both device and simulator dependencies. The candidate used vcpkg revision 10ceb139a610ebf3c6aa49cdc4a4b7f3db5d3f2b with executable SHA256 c34e943e3513e96dc7d9b6a96150a3dc059b92542318af9e993e2dd473cb7fef and pkg-config 0.29.2 on the invocation PATH. A fresh dependency build must have these local inputs available. Never install into the shared source cache.

```bash
set -eu
cd "$WORK/sim-vcpkg"
export VCPKG_ROOT="$PWD" VCPKG_DISABLE_METRICS=1 VCPKG_MAX_CONCURRENCY=4
export VCPKG_BINARY_SOURCES=clear TMPDIR="$WORK/tmp"
mkdir -p "$TMPDIR"
for sdk in iphonesimulator iphoneos; do
  ./vcpkg install --no-downloads --overlay-triplets="$WORK/src/ios/triplets" \
    --triplet="arm64-$sdk-dcss17" 'sdl2-image[libjpeg-turbo,libwebp]' \
    'freetype[brotli,bzip2,png,zlib]'
done
cd "$WORK/src"
DCSS_SDK=iphonesimulator JOBS=4 bash ios/build-game-ios.sh
DCSS_SDK=iphoneos JOBS=4 bash ios/build-game-ios.sh
```

Use one build at a time. The scripts verify the iOS 17 deployment target and platform of each archive member. Keep build-sim and dist-sim for simulator packages. Device products are in build-ios and dist. Each build retains its own symbols directory, compiler logs and UUID evidence. Compare the app's executable and matching dSYM UUIDs before any handoff. Preserve previous packages and symbols.

Only the simulator package may use com.pebblerocket.dcssrevival.uitests. Check its full platform array, bundled notices, privacy manifest, fixture backup and byte-verified restore before a disposable test. Never point test drives at an existing player installation. Neither command signs, installs or uploads a build. For offline staging, independent restore and working-copy verification, follow the [disposable fixture instructions](fixtures/README.md). A successful rehearsal leaves live container identity and playable-state checks outstanding.

## Release checks still required

Confirm the full dependency notice set and the rights to distribute the exact bundled assets. Verify the privacy disclosures against the final executable, the complete SDK inventory, networking behaviour and the app's user-facing policy. The initial manifest covers local preferences, file metadata for private app storage and elapsed-time measurements. Keep these declarations under review when linked code changes. Do not infer a disk-capacity check from SQLite filesystem-type queries.

The unsigned device output still requires its approved release packaging, distinct build number, correct icon catalog, archive audit, hardware testing and owner approval. Keep all user saves and recovery artifacts separate.
