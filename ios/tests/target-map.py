#!/usr/bin/env python3
"""Check real iOS map hit routing and aim layout at a range of control insets."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
game = root / "crawl-ref/source"
src = (game / "tilesdl.cc").read_text()


def extract(first, end):
    at = src.index(first)
    return src[at:src.index(end, at)]


mouse = extract("bool TilesFramework::revival_target_mouse", "\n#endif")
layout = extract("    m_revival_dungeon_top = revival_top;", "    if (max_tile_h + min_msg_h")
program = r'''
#include <algorithm>
#include <cstdio>
#include "RevivalAim.h"
#define REVIVAL_IOS 1
using namespace std;
void RevivalRefreshMoreControl() {}
static int checks=0,errors=0;
void check(bool value,const char* label) {
    ++checks;
    if(!value){++errors;fprintf(stderr,"FAIL %s\n",label);}
}
struct wm_mouse_event {int px,py;};
enum { CK_MOUSE_MOVE=1,CK_MOUSE_CLICK=2 };
static bool s_revival_aiming=true;
struct Tile {
    int dx=42,dy=42,tile_iw=300,tile_ih=200,calls=0,answer=CK_MOUSE_CLICK;
    int handle_mouse(wm_mouse_event&) {++calls;return answer;}
};
struct Message {int sy=50,my=3,dy=12;};
struct TilesFramework {
    Tile tile; Tile *m_region_tile=&tile;
    Message msg; Message *m_region_msg=&msg;
    int m_revival_dungeon_top=50,m_revival_content_bottom=250;
    bool m_revival_message_overlay=true, m_map_mode_enabled=false;
    bool revival_target_mouse(wm_mouse_event&);
    void place(int available, bool aiming=true, bool matched=true) {
        struct {int y=320;} m_windowsz;
        struct {bool matched;int bottom;} bag_geometry{matched,available};
        m_revival_content_bottom=bag_geometry.matched
            ? min(m_windowsz.y,bag_geometry.bottom) : m_windowsz.y;
        const int revival_top=50,min_msg_h=36,ENV_SHOW_DIAMETER=17,m_stat_x_divider=300;
        bool message_overlay=false;
        tile.dx=tile.dy=42;
''' + layout + r'''
        check(revival_aim::context().has_room()==(aiming&&matched&&available>=150),"layout permission");
        if(aiming&&matched&&available>=150){
            check(m_revival_content_bottom==available,"reserve row");
            if(m_map_mode_enabled){
                check(tile.dx==42&&tile.dy==42,"map keeps its own zoom");
                return;
            }
            check(tile.dy>=1&&tile.dy*ENV_SHOW_DIAMETER+min_msg_h<=layout_height,
                  "visible radius fits above action row and outside prompt");
            check(!message_overlay,"prompt is separate from playable tiles");
        } else {
            check(m_revival_content_bottom==(matched?min(320,available):320),
                  "message content avoids controls even outside targeting");
        }
    }
};
''' + mouse + r'''
int main() {
    TilesFramework t;
    auto hit=[&](int x,int y){wm_mouse_event e{x,y};return t.revival_target_mouse(e);};
    auto &aim=revival_aim::context();
    t.place(250);
    check(!hit(0,50)&&!hit(100,85),"overlay text never commits a target");
    check(!hit(-1,100)&&!hit(300,145)&&!hit(100,49)&&!hit(200,250),"exclude margins");
    check(t.tile.calls==0,"no dungeon input or cursor change outside map");
    check(hit(0,86)&&hit(299,249),"first and last exposed map pixels");
    t.tile.answer=0;check(!hit(190,113),"rejected map hit cannot fire stale cursor");
    t.tile.answer=CK_MOUSE_MOVE;check(hit(190,113),"motion can aim");
    t.m_revival_message_overlay=false;check(hit(0,50),"non-overlay top edge");
    t.place(68);check(!hit(0,60),"too little room while keyboard open");
    t.place(250,false);t.place(250,true,false);
    for(int y:{150,172,221,260,310})t.place(y);
    t.m_map_mode_enabled=true;t.place(250);t.m_map_mode_enabled=false;
    s_revival_aiming=false;check(!hit(50,60),"inactive chooser");
    if(errors)return 1;
    printf("PASS %d target map and geometry checks\n",checks);
}
'''
with tempfile.TemporaryDirectory(prefix="aim-map-") as tmp:
    source=Path(tmp)/"map.cc"
    source.write_text(program)
    exe=source.with_suffix("")
    subprocess.run(["clang++","-std=c++14","-I",str(game),str(source),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=10)
