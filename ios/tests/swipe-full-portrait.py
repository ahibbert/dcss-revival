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
assert "if (RevivalPushMovement(RevivalKeyForVector(dx, dy), token))" in controls
assert "RevivalPushKey(SDLK_PERIOD);" in controls
assert "RevivalPushTap(" in controls  # TAP-mode / menu forwarding remains available.
assert "revival_swipe::keep_hit_frame(failed == 0" in controls
assert 'swipe frame guard=%s failed=0x%x' in controls
assert 'lastGoodSwipeFrame = dungeon' in controls
assert 'lastGoodSwipePanelRevision = panel.revision' in controls
assert 'self.lastGoodSwipePanelRevision;' in controls
assert 'if (!gameInProgress)' in controls
assert 'const revival_swipe::hit_frame fallback{0, 0};' in controls
assert 'if (!self.hasLastGoodSwipeFrame && failed == 0' in controls
assert 'if (!self.panelGuardPassed || self.panelRevision != revival_panel::context().snapshot().revision' in controls
assert 'revival_popup_state::context().is_active()' in controls
assert "aimSuppress" in controls and "swipeRequested" in controls

program = r'''
#include <cassert>
#include "RevivalSwipeGeometry.h"
int main() {
  using revival_swipe::hit_frame;
  const hit_frame last{440, 956};
  const auto retained=revival_swipe::keep_hit_frame(false,{0,0},true,last,{440,956});
  assert(retained.width==440 && retained.height==956);
  const auto initial=revival_swipe::keep_hit_frame(false,{0,0},false,{0,0},{0,0});
  assert(initial.width==0 && initial.height==0);
  const auto fresh=revival_swipe::keep_hit_frame(true,{430,956},true,last,{440,956});
  assert(fresh.width==430 && fresh.height==956);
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
print("PASS: SWIPE tap routes wait; TAP-mode click forwarding remains available")
