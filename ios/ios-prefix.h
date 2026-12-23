// Stone Soup Revival — forced-include prefix header for the iOS build.
//
// The upstream Makefile passes the default font names to the compiler
// as -DPROPORTIONAL_FONT / -DMONOSPACED_FONT (they are the defaults for
// the tile_font_* options and are resolved through the game's data
// search path at runtime — the TTFs ship in dat/tiles/). Quoting those
// defines through the build script's flag strings is fragile, so they
// live here instead.
#pragma once

#ifndef PROPORTIONAL_FONT
#define PROPORTIONAL_FONT "DejaVuSans.ttf"
#endif
#ifndef MONOSPACED_FONT
#define MONOSPACED_FONT "DejaVuSansMono.ttf"
#endif

// Marker for the Revival iOS build, so game sources can gate
// touch-first presentation changes (finger-sized tap targets and the
// like) to this port without affecting other builds of the same tree.
// The iOS build script force-includes this header for every game
// source; other builds never see it.
#ifndef REVIVAL_IOS
#define REVIVAL_IOS 1
#endif

// syscalls.cc's dir_exists() uses ::stat only when HAVE_STAT is
// defined; nothing in the upstream tree or build system ever defines
// it, so every platform silently takes the opendir() fallback. That
// works on desktop and Android, but the iOS sandbox denies opendir()
// on ancestor paths outside the app container (e.g. /var), which made
// check_mkdir() conclude that existing directories did not exist.
// stat() is permitted, so select the stat implementation for iOS.
#ifndef HAVE_STAT
#define HAVE_STAT 1
#endif
