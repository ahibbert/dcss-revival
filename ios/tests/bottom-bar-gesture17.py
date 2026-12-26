#!/usr/bin/env python3
"""Contract and host arithmetic tests for build-18 bottom controls/pinch."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
controls = (root / "ios/ios_controls.mm").read_text()
keys = (root / "crawl-ref/source/cmd-keys.h").read_text()
assert 'initWithObjects:_gearButton,\n                     _bagButton, _kbButton, _characterButton, _exploreButton, nil' in controls
assert 'clusterButton:@"Char"' in controls and 'clusterButton:@"Auto"' in controls
assert 'RevivalPushKey(SDLK_2, KMOD_SHIFT);' in controls
assert 'RevivalPushKey(SDLK_o);' in controls
assert "{'@', CMD_DISPLAY_CHARACTER_STATUS}" in keys
assert "{'%', CMD_RESISTS_SCREEN}" in keys
assert "{'o', CMD_EXPLORE}" in keys
assert 'clusterButton:@"+"' not in controls and 'clusterButton:@"-"' not in controls
assert '- (void)zoomIn' not in controls and '- (void)zoomOut' not in controls
assert 'initWithTarget:self action:@selector(handlePinch:)' in controls
assert '_pinchRecognizer.cancelsTouchesInView = YES;' in controls
assert '[_swipe resetTrackingWithReason:@"pinch"];' in controls
assert '&& !_swipe.hidden && (state & 1)' in controls
pinch_start = controls.index('- (void)handlePinch:', controls.index('@implementation RevivalControls'))
pinch = controls[pinch_start:controls.index('- (void)publishControlGeometry', pinch_start)]
assert pinch.index('UIGestureRecognizerStateBegan') < pinch.index('[_swipe resetTrackingWithReason:@"pinch"]')
assert pinch.index('[_swipe resetTrackingWithReason:@"pinch"]') < pinch.index('return;')
assert 'self.mode == 2' in pinch and '!_bagOpen && _settingsCard.hidden' in pinch
assert 'RevivalPushKey(SDLK_EQUALS, KMOD_CTRL);' in controls
assert 'RevivalPushKey(SDLK_MINUS, KMOD_CTRL);' in controls

program = r'''
#include <cassert>
#include "RevivalPinchZoom.h"
int main() {
  revival_pinch_zoom::accumulator a;
  assert(a.add(0.12)==0);
  assert(a.add(0.20)==1);
  assert(a.remainder > 0.019 && a.remainder < 0.021);
  assert(a.add(0.61)==2);
  a.reset();
  assert(a.add(-0.18)==0);
  assert(a.add(-0.14)==-1);
  assert(a.add(-0.58)==-2);
  assert(a.remainder < 0.001 && a.remainder > -0.001);
  a.reset();
  assert(a.remainder==0);
}
'''
with tempfile.TemporaryDirectory(prefix="dcss-pinch17-") as directory:
    source = Path(directory) / "pinch.cc"
    executable = Path(directory) / "pinch"
    source.write_text(program)
    subprocess.run(["clang++", "-std=c++14", "-Wall", "-Wextra", "-Werror",
                    "-I", str(root / "crawl-ref/source"), str(source),
                    "-o", str(executable)], check=True)
    subprocess.run([str(executable)], check=True, timeout=10)

print("PASS: five-slot cluster replaces zoom buttons with Character and Auto")
print("PASS: Character uses @ status; Auto uses o explore")
print("PASS: SWIPE-only eligible pinch cancels single-finger tracking")
print("PASS: cumulative pinch scales emit directional 0.30-step zooms")
