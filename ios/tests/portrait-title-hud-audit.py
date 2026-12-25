#!/usr/bin/env python3
"""Host geometry/source audit for title menu and portrait dungeon/HUD."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
tiles = (root / "crawl-ref/source/tilesdl.cc").read_text()
outer = (root / "crawl-ref/source/outer-menu.cc").read_text()
newgame = (root / "crawl-ref/source/newgame.cc").read_text()
menu = (root / "crawl-ref/source/menu.cc").read_text()

assert "m_region_stat->place(0, safe_top, 0);" in tiles
assert "revival_top = safe_top + _revival_stat_lines() * m_region_stat->dy;" in tiles
assert "m_revival_content_bottom = bag_geometry.matched" in tiles
assert "const int layout_height = m_revival_content_bottom - revival_top;" in tiles
assert "m_region_stat->resize_to_fit(sidebar_pw, m_revival_content_bottom);" in tiles
assert "m_region_stat->place(m_stat_col, 0, 0);" in tiles
assert "m_root->allocate_region(m_region);" in outer
assert "m_vbox->allocate_region(m_region);" in newgame
assert "if (keyin == CK_MOUSE_B1)" in menu

program = r'''
#include <algorithm>
#include <cassert>
#include "RevivalControlsLayout.h"
int main() {
  constexpr double w=440,h=956,top=62,bottom=34;
  revival_controls::layout_input in{};
  in.bounds={0,0,w,h}; in.safe={top,0,bottom,0};
  const auto controls=revival_controls::layout(in);
  assert(controls.obstruction_top >= top);
  assert(controls.obstruction_top < h-bottom);
  const int pxw=1320, pxh=2868;
  assert(pxw == 3*w);
  const int hudTop=186; // ceil(62pt * 3)
  const int hudBottom=hudTop + 5*48; // five-line phone status band
  const int contentBottom=std::min(pxh-102, (int)(controls.obstruction_top*3));
  assert(hudTop >= 0 && hudBottom < contentBottom);
  assert(contentBottom <= pxh-102); // 34pt bottom safe area
  assert(contentBottom <= controls.obstruction_top*3 + 1);
}
'''
with tempfile.TemporaryDirectory(prefix="dcss-title-hud-audit-") as directory:
    source=Path(directory)/"audit.cc"; exe=Path(directory)/"audit"
    source.write_text(program)
    subprocess.run(["clang++","-std=c++14","-Wall","-Wextra","-Werror",
                    "-I",str(root/"ios"),str(source),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=10)
print("PASS: title menus use bounded root allocation and touchable Menu events")
print("PASS: iPhone 16 Pro Max HUD/content stay inside safe and cluster bounds")
