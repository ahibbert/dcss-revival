#!/usr/bin/env python3
"""Exercise the real dungeon viewport layout and mouse routing on a host."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
game = root / "crawl-ref/source"
dgn = (game / "tilereg-dgn.cc").read_text()
region = (game / "tilereg.cc").read_text()
tilesdl = (game / "tilesdl.cc").read_text()


def definition(text, signature):
    start = text.index(signature)
    opening = text.index("{", start)
    depth = 0
    for i in range(opening, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    raise AssertionError("unterminated definition " + signature)


inside = definition(dgn, "bool DungeonRegion::inside(")
mouse_pos = definition(region, "bool Region::mouse_pos(")
on_screen = definition(dgn, "bool DungeonRegion::on_screen(")
handler_start = dgn.index("int DungeonRegion::handle_mouse(")
target_end = dgn.index("\n    if (event.event != wm_mouse_event::PRESS)", handler_start)
handler = dgn[handler_start:target_end] + "\n    return 0;\n}"
layout_start = tilesdl.index("    int tile_iw = m_stat_x_divider;")
layout_end = tilesdl.index("\n    // Resize and place the message window.", layout_start)
layout = tilesdl[layout_start:layout_end]
rounding = definition(tilesdl, "static int round_up_to_multiple(")
render = definition(dgn, "void DungeonRegion::render(")
scissor = next(line.strip() for line in render.splitlines() if "glmanager->set_scissor(" in line)

program = r'''
#define REVIVAL_IOS 1
#include <cstdio>
#include <cstdlib>
#include <string>
using namespace std;
static int checks=0, failures=0;
void check(bool ok,const char *s){++checks;if(!ok){++failures;fprintf(stderr,"FAIL %s\n",s);}}
#define ASSERT(x) do { if(!(x)) abort(); } while(0)
enum {CK_MOUSE_MOVE=1,CK_MOUSE_CLICK=2,MOUSE_MODE_NORMAL=0,MOUSE_MODE_TARGET=1,
      MOUSE_MODE_TARGET_PATH=2,MOUSE_MODE_TARGET_DIR=3,MOUSE_MODE_MACRO=4,
      MOUSE_MODE_MORE=5,MOUSE_MODE_PROMPT=6,MOUSE_MODE_YESNO=7,CK_MOUSE_CMD=8};
struct wm_mouse_event {enum {MOVE,PRESS,RELEASE} event=PRESS; enum {LEFT,RIGHT} button=LEFT; int px=0,py=0,mod=0;};
struct coord_def {int x=0,y=0; coord_def()=default;coord_def(int a,int b):x(a),y(b){}};
struct Cursor {coord_def operator[](int)const{return coord_def(0,0);}};
struct Region {
 int dx=32,dy=32;
 int sx=0,sy=0,ox=0,oy=0,mx=0,my=0;
 void resize_to_fit(int w,int h){mx=w/dx;my=h/dy;}
 void place(int x,int y,int margin){sx=x;sy=y;ox=oy=margin;}
 bool mouse_pos(int,int,int&,int&);
};
struct DungeonRegion : Region {
 int tile_iw=0,tile_ih=0,tile_top=0;
 void set_clip();
 int m_cx_to_gx=0,m_cy_to_gy=0; coord_def m_last_clicked_grid;
 Cursor m_cursor;
 bool inside(int,int); bool on_screen(const coord_def&) const;
 int handle_mouse(wm_mouse_event&);
 void place_cursor(int,const coord_def&){}
};
static int current_mode=MOUSE_MODE_TARGET;
static int scissor_x,scissor_y,scissor_w,scissor_h;
struct GL {void set_scissor(int x,int y,int w,int h){scissor_x=x;scissor_y=y;scissor_w=w;scissor_h=h;}};
GL spy,*glmanager=&spy;
namespace mouse_control {int current_mode(){return ::current_mode;}}
struct Tiles {coord_def last;void clear_text_tags(int){} void place_cursor(int,const coord_def& c){last=c;}
 void add_text_tag(int,const string&,const coord_def&){} } tiles;
string get_cell_mouseover_tag(const coord_def&){return string();}
struct cloud_struct {string cloud_name(bool){return string();}};
cloud_struct *cloud_at(const coord_def&){return nullptr;}
struct You {bool see_cell(const coord_def&){return false;}} you;
enum {TAG_CELL_DESC=1,CURSOR_MOUSE=2};
'''
program += rounding + '\n' + mouse_pos + '\n' + inside + '\n' + on_screen + '\n' + handler
program += '\nvoid DungeonRegion::set_clip(){' + scissor + '}\n'
program += r'''
struct Layout {
    DungeonRegion tile;
    DungeonRegion *m_region_tile=&tile;
    void size(int m_stat_x_divider,int message_y_divider,int revival_top) {
''' + layout + r'''
    }
};
int main(){
    Layout l;
    DungeonRegion &d=l.tile;
    d.m_cx_to_gx=13;d.m_cy_to_gy=21;
    auto hit=[&](int x,int y){
        wm_mouse_event e;e.px=x;e.py=y;
        return d.handle_mouse(e);
    };
    for(int top:{80,0,112,0}){
        const int width=top?320:700, height=top?410:300;
        l.size(width,height,top);
        check(d.tile_iw==width&&d.tile_ih==height&&d.tile_top==top,"viewport dimensions and origin");
        d.set_clip();
        check(scissor_x==0&&scissor_y==top&&scissor_w==width&&scissor_h==height,"render clip");
        for(int mode:{MOUSE_MODE_NORMAL,MOUSE_MODE_TARGET,MOUSE_MODE_TARGET_DIR,MOUSE_MODE_TARGET_PATH}){
            current_mode=mode;
            for(int y:{top,top+height-1})for(int x:{0,width-1}){
                check(hit(x,y)==CK_MOUSE_CLICK,"map and targeting visible edge");
                check(tiles.last.x==(x-d.sx)/32+13&&tiles.last.y==(y-d.sy)/32+21,
                      "cursor lands in centered screen cell");
            }
            auto old=tiles.last;
            check(hit(1,top-1)==0&&hit(1,top+height)==0,"stats and bottom boundary rejected");
            check(hit(-1,top+5)==0&&hit(width,top+5)==0,"exclusive side edges");
            check(tiles.last.x==old.x&&tiles.last.y==old.y,"outside press cannot move cursor");
        }
    }
    if(failures){fprintf(stderr,"%d/%d viewport checks failed\n",failures,checks);return 1;}
    printf("PASS %d dungeon viewport checks including rotated clip, cursor and targeting edges\n",checks);
}
'''

with tempfile.TemporaryDirectory(prefix="dungeon-viewport-") as tmp:
    source = Path(tmp) / "viewport.cc"
    exe = Path(tmp) / "viewport"
    source.write_text(program)
    subprocess.run(["clang++", "-std=c++14", str(source), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True, timeout=10)
