#!/usr/bin/env python3
"""Check SWIPE hit coverage for the full portrait playfield."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
controls = (root / "ios/ios_controls.mm").read_text()
header = root / "crawl-ref/source/RevivalSwipeGeometry.h"
assert "revival_swipe::hit_width(size.height > size.width," in controls
assert "const auto token = revival_movement::context().same(_gestureToken)" in controls
assert "RevivalPushMovement(RevivalKeyForVector(dx, dy), token);" in controls
assert "RevivalPushTap((int)lrint(p.x), (int)lrint(p.y));" in controls
assert "aimSuppress" in controls and "swipeRequested" in controls

program = r'''
#include <cassert>
#include "RevivalSwipeGeometry.h"
int main() {
  // iPhone 16 Pro Max portrait: SWIPE owns both playfield halves.
  assert(revival_swipe::hit_width(true, 440, 220) == 440);
  // Landscape retains the engine's dungeon/stat split.
  assert(revival_swipe::hit_width(false, 956, 620) == 620);
}
'''
with tempfile.TemporaryDirectory(prefix="dcss-swipe-geometry-") as directory:
    source = Path(directory) / "check.cc"
    exe = Path(directory) / "check"
    source.write_text(program)
    subprocess.run(["clang++", "-std=c++14", "-Wall", "-Wextra", "-Werror",
                    "-I", str(header.parent), str(source), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True, timeout=10)

print("PASS: portrait SWIPE spans 440pt; landscape keeps dungeon/stat split")
print("PASS: taps still forward as SDL clicks; active targeting suppresses SWIPE")
