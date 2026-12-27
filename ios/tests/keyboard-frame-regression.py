#!/usr/bin/env python3
"""Pure host regression for iOS keyboard/safe-area/cluster geometry."""
from pathlib import Path
import os
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
HEADER = ROOT / "crawl-ref/source/RevivalMore.h"
TMP = Path(os.environ.get("TMPDIR", ROOT / "tmp"))

SOURCE = r'''#include <cassert>
#include <cmath>
#include "RevivalMore.h"
using namespace revival_more;
static bool clipped(rectangle kb, rectangle safe, rectangle &out) {
    return clip_keyboard_to_safe_area(kb, safe, out);
}
int main() {
    const rectangle safe{0,0,400,800};
    // Same x/y layout as the five top-right controls, in unshifted anchors.
    rectangle buttons[]={{350,100,44,34}, {300,100,44,34}, {254,100,40,34},
                         {214,100,34,34}, {174,100,34,34}};
    rectangle visible{};
    // The historical firstObject (gear) check misses these real collisions.
    rectangle kb_only{254,90,40,60};
    assert(!intersects_legacy_first_only(kb_only, buttons[0]));
    assert(keyboard_occludes_cluster(kb_only,safe,buttons,5,visible));
    rectangle zoom_only{174,90,34,60};
    assert(keyboard_occludes_cluster(zoom_only,safe,buttons,5,visible));
    rectangle gear{350,90,44,60};
    assert(keyboard_occludes_cluster(gear,safe,buttons,5,visible));

    // Docked and floating frames both use the same clipped geometry.
    rectangle docked_buttons[]={{350,740,44,34}, {300,740,44,34}, {254,740,40,34},
                                {214,740,34,34}, {174,740,34,34}};
    rectangle docked{0,650,400,250};
    assert(keyboard_occludes_cluster(docked,safe,docked_buttons,5,visible));
    assert(visible.y==650 && visible.height==150);
    rectangle floating{245,80,80,100};
    assert(keyboard_occludes_cluster(floating,safe,buttons,5,visible));
    rectangle moved_clear{10,400,80,100};
    assert(!keyboard_occludes_cluster(moved_clear,safe,buttons,5,visible));

    // Partially visible is still visible; wholly offscreen after hide is not.
    rectangle partial{10,780,120,80};
    const rectangle inset_safe{20,0,380,800};
    assert(clipped(partial,inset_safe,visible));
    assert(visible.x==20 && visible.width==110 && visible.y==780 && visible.height==20);
    rectangle offscreen{0,810,400,200};
    assert(!clipped(offscreen,safe,visible));
    assert(visible.width==0 && visible.height==0);

    // Repeated identical callbacks preserve the target shift; moving clear restores baseline.
    const double base_bottom=150;
    auto wanted_shift=[&](rectangle frame) {
        rectangle clip{};
        if (!keyboard_occludes_cluster(frame,safe,buttons,5,clip)) return 0.0;
        return clip.y-8<base_bottom ? clip.y-8-base_bottom : 0.0;
    };
    double shift=wanted_shift(kb_only);
    double once=shift;
    shift += wanted_shift(kb_only)-shift;
    assert(shift==once);
    shift += wanted_shift(moved_clear)-shift;
    assert(shift==0);

    // Rotation changes anchors; a fresh anchor set decides overlap without old shift.
    rectangle landscape[]={{300,300,44,34},{250,300,44,34},{204,300,40,34},
                           {164,300,34,34},{124,300,34,34}};
    const rectangle landscape_safe{0,0,800,400};
    rectangle rotated_kb{124,290,34,60};
    assert(keyboard_occludes_cluster(rotated_kb,landscape_safe,landscape,5,visible));

    // An offscreen frame is hidden for the immediate KB toggle decision.
    bool kb_on=clipped(docked,safe,visible);
    assert(kb_on);
    kb_on=clipped(offscreen,safe,visible);
    const bool toggle_stops_input=kb_on;
    assert(!toggle_stops_input);
}
'''

# Keep the historical behavior explicit in the executable comparison.
SOURCE = SOURCE.replace("static bool clipped", "static bool intersects_legacy_first_only(rectangle a, rectangle b) {\n"
    "    return a.x<b.x+b.width && a.x+a.width>b.x && a.y<b.y+b.height && a.y+a.height>b.y;\n}\n"
    "static bool clipped")


def main():
    TMP.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="keyboard-frame-", dir=TMP) as td:
        cpp = Path(td) / "keyboard-frame.cpp"
        exe = Path(td) / "keyboard-frame"
        cpp.write_text(SOURCE)
        subprocess.run(["clang++", "-std=c++14", "-Wall", "-Wextra",
                        "-I", str(HEADER.parent), str(cpp), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)
    print("PASS keyboard frame geometry regression")

if __name__ == "__main__":
    main()
