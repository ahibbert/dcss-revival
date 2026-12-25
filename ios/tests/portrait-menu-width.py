#!/usr/bin/env python3
"""Keep full-screen portrait popups inside the iPhone viewport."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
ui = (root / "crawl-ref/source/ui.cc").read_text()
menus = (root / "crawl-ref/source/menu.cc").read_text()

start = ui.index("static int _popup_content_width(")
opening = ui.index("{", start)
depth = 0
for end in range(opening, len(ui)):
    if ui[end] == "{":
        depth += 1
    elif ui[end] == "}":
        depth -= 1
        if depth == 0:
            break
helper = ui[start:end + 1]
assert "_popup_content_width(tiles.revival_portrait(), region.width," in ui
assert "m_menu->m_ui.menu->do_layout(menu_w, 1);" in menus
assert "region.width = _popup_content_width(tiles.revival_portrait(), region.width," in ui

program = r'''
#include <algorithm>
#include <cstdio>
using std::max;
using std::min;
''' + helper + r'''
int main() {
  int checks=0, errors=0;
  auto check=[&](bool ok,const char *label){++checks;if(!ok){++errors;std::fprintf(stderr,"FAIL %s\n",label);}};
  // iPhone 16 Pro Max is 440 pt wide; 16 pt popup padding leaves 408 pt.
  const int available=440-2*16;
  check(_popup_content_width(true,available,680,920)==408,
        "oversized portrait inventory/spell/doll/description popup clamps to viewport");
  check(_popup_content_width(true,available,100,360)==360,
        "portrait popup remains natural when content fits");
  check(_popup_content_width(false,available,680,920)==680,
        "non-portrait minimum sizing retains established behavior");
  check(_popup_content_width(true,available,680,0)==1,
        "portrait popup width remains positive for pathological natural size");
  if(errors)return 1;
  std::printf("PASS %d portrait popup width checks at 440pt\n",checks);
}
'''
with tempfile.TemporaryDirectory(prefix="dcss-portrait-menu-") as directory:
    source=Path(directory)/"menu.cc"
    exe=Path(directory)/"menu"
    source.write_text(program)
    subprocess.run(["clang++","-std=c++14","-Wall","-Wextra","-Werror",str(source),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=10)
