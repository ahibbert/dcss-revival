#!/usr/bin/env python3
"""Host regressions for forced-more touch dismissal and iPhone safe layout."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
message = (root / "crawl-ref/source/message.cc").read_text()
tiles = (root / "crawl-ref/source/tilesdl.cc").read_text()
controls = (root / "ios/ios_controls.mm").read_text()

start = message.index("static bool _more_input_dismisses(")
opening = message.index("{", start)
depth = 0
for end in range(opening, len(message)):
    if message[end] == "{":
        depth += 1
    elif message[end] == "}":
        depth -= 1
        if depth == 0:
            break
helper = message[start:end + 1]

assert "return keypress == CK_MOUSE_CLICK;" in helper
assert "return !user_forced && keypress == CK_MOUSE_CLICK;" in helper
assert "while (!_more_input_dismisses(keypress, user_forced));" in message
assert "m_region_msg->resize_to_fit(m_stat_x_divider,\n                                    min(min_msg_h, layout_height));" in tiles
assert "m_region_stat->place(0, safe_top, 0);" in tiles
assert "safe.top / bounds.size.height" in controls
assert "const double edgePadding = std::min(12.0, bounds.size.width * 0.04);" in controls
assert "(safe.left + edgePadding) / bounds.size.width" in controls
assert "(safe.right + edgePadding) / bounds.size.width" in controls
assert "? (portrait ? m_revival_layout_safe_left" in tiles
assert "max(m_revival_layout_safe_left,\n                      m_revival_layout_safe_right - m_region_tab->wx)" in tiles
assert "bag_geometry.bottom) : m_windowsz.y" in tiles

program = r'''
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#define REVIVAL_IOS 1
#define CK_NUMPAD_ENTER 1001
#define CK_MOUSE_CLICK 1002
#define UNUSED(x) (void)(x)
bool key_is_escape(int key) { return key == 27; }
''' + helper + r'''
#include "RevivalControlsLayout.h"
#include "RevivalBagLayout.h"
int main() {
    int checks=0, errors=0;
    auto check=[&](bool ok,const char* msg){++checks;if(!ok){++errors;std::fprintf(stderr,"FAIL %s\n",msg);}};
    check(_more_input_dismisses(CK_MOUSE_CLICK,true),"forced tutorial accepts message-area tap");
    check(_more_input_dismisses(CK_MOUSE_CLICK,false),"ordinary more accepts tap");
    check(!_more_input_dismisses('x',true),"unrelated touch does not dismiss forced more");
    check(_more_input_dismisses(' ',true)&&_more_input_dismisses('\r',true)
          &&_more_input_dismisses('\n',true)&&_more_input_dismisses(CK_NUMPAD_ENTER,true)
          &&_more_input_dismisses(27,true),"keyboard dismissal remains available");

    // iPhone 16 Pro Max logical geometry: 440 x 956 pt, 62 pt top and
    // 34 pt bottom safe insets. The SDL surface is the matching 3x size.
    constexpr double wpt=440, hpt=956, toppt=62, bottompt=34;
    revival_controls::layout_input input{};
    input.bounds={0,0,wpt,hpt}; input.safe={toppt,0,bottompt,0};
    const auto native=revival_controls::layout(input);
    const double safe_top=toppt/hpt;
    const double safe_bottom=(hpt-bottompt)/hpt;
    const double cluster_top=native.obstruction_top/hpt;
    const int width=1320, height=2868;
    const double edge_inset=12.0/wpt;
    auto area=revival_bag_layout::capture(width,height,height, width/(double)height,
        safe_top,safe_bottom,cluster_top,edge_inset,edge_inset,0,0,0,0,false,true);
    const int hud_top=(int)std::ceil(area.safe_top*height);
    check(area.matched&&hud_top==186&&hud_top>=toppt*3,
          "all five portrait stat lines start below 62pt cutout inset");
    check(native.obstruction_top>toppt&&area.bottom==(int)std::floor(cluster_top*height)
          &&area.bottom<=native.obstruction_top*3+1,
          "message content ends at or above native touch cluster");
    check(area.bottom<height-bottompt*3,"message content also respects bottom safe area");
    check(area.safe_left==36&&area.safe_right==width-36,
          "bag/category column and right edge keep 12pt rounded-screen clearance");
    if(errors){std::fprintf(stderr,"%d/%d failures\n",errors,checks);return 1;}
    std::printf("PASS %d forced-more and iPhone 16 Pro Max layout checks; safe top=%dpx, message bottom=%dpx, control top=%.1fpt\n",
        checks,hud_top,area.bottom,native.obstruction_top);
}
'''
with tempfile.TemporaryDirectory(prefix="dcss-defect3-") as directory:
    source = Path(directory) / "layout.cc"
    executable = Path(directory) / "layout"
    source.write_text(program)
    subprocess.run(["clang++", "-std=c++14", "-Wall", "-Wextra", "-Werror",
                    "-I", str(root / "crawl-ref/source"), "-I", str(root / "ios"),
                    str(source), "-o", str(executable)], check=True)
    subprocess.run([str(executable)], check=True, timeout=10)
