#!/usr/bin/env python3
"""Host regression for the production iOS bag mouse handlers."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
TILESDL = ROOT / "crawl-ref/source/tilesdl.cc"


def block_after(source, marker):
    start = source.index(marker)
    brace = source.index("{", start)
    depth = 0
    for pos in range(brace, len(source)):
        if source[pos] == "{":
            depth += 1
        elif source[pos] == "}":
            depth -= 1
            if depth == 0:
                return source[start:pos + 1]
    raise AssertionError(f"unterminated production block: {marker}")


def main():
    source = TILESDL.read_text()
    sheet = block_after(source, "int TilesFramework::revival_sheet_mouse(")
    mouse = block_after(source, "int TilesFramework::handle_mouse(")
    harness = r'''#include <algorithm>
#include <iostream>
#include <string>
#include <vector>
#include "RevivalBagLayout.h"
#define REVIVAL_IOS 1
#define REVIVAL_DIAGNOSTIC(...) ((void)0)
using std::min;
using std::max;
enum { CK_NO_KEY=-9989, CK_MOUSE_CLICK=-9992, CK_MOUSE_CMD=-9998 };
enum { MOUSE_MODE_COMMAND=0, MOUSE_MODE_MORE=1, MOUSE_MODE_PROMPT=2,
       MOUSE_MODE_YESNO=3 };
enum { LAYER_NORMAL=0, TAB_ITEM=0, TAB_OTHER=1 };
namespace mouse_control { int mode=MOUSE_MODE_COMMAND; int current_mode(){return mode;} }
extern bool bag_open;
struct wm_mouse_event {
    enum { MOVE=0, PRESS=1, RELEASE=2, LEFT=1, RIGHT=3 };
    int event=PRESS, button=LEFT, px=0, py=0;
};
struct Region {
    int calls=0, tab=TAB_ITEM;
    bool active=true, dungeon=false;
    std::vector<int> keys;
    bool inside(int x,int y) const { return active && (dungeon ? x>=500 : x<400) && y>=0; }
    int active_tab() const { return tab; }
    int handle_mouse(wm_mouse_event &e) {
        ++calls;
        if (!inside(e.px,e.py)) return 0;
        if (e.event==wm_mouse_event::PRESS && e.px==250) { tab=TAB_OTHER; return CK_NO_KEY; }
        if (e.event==wm_mouse_event::PRESS && !keys.empty()) {
            int k=keys.front(); keys.erase(keys.begin()); return k;
        }
        return 0;
    }
    void place(int,int) { }
};
struct Layer { std::vector<Region*> m_regions; };
struct TilesFramework {
    int m_active_layer=LAYER_NORMAL;
    bool m_revival_layout_bag_open=false, m_revival_layout_keyboard_visible=false;
    bool m_map_mode_enabled=false, m_revival_sheet_release=false, closed=false;
    Region *m_region_tab=nullptr, *m_region_tile=nullptr;
    revival_bag_layout::bag_layout m_revival_bag_layout;
    revival_bag_layout::control m_revival_toolbar_press=revival_bag_layout::control::none;
    Layer m_layers[1];
    int revival_sheet_mouse(wm_mouse_event &event);
    int handle_mouse(wm_mouse_event &event);
    bool revival_sheet_active() const {
        return m_active_layer==LAYER_NORMAL && m_revival_layout_bag_open
            && m_revival_bag_layout.mode!=revival_bag_layout::bag_mode::ordinary;
    }
    bool revival_bag_inside(int x,int y) const { return m_region_tab && m_region_tab->inside(x,y); }
    bool revival_extracted_panel_inside(Region*,int,int) const { return false; }
    void revival_close_bag() { closed=true; bag_open=false; m_revival_layout_bag_open=false; }
    void set_need_redraw() { }
};
bool bag_open=false;
void RevivalDismissBagKeyboard() { }
bool revival_panels_bag_open(){return bag_open;}
''' + sheet + "\n" + mouse + r'''
int failures=0;
void result(const std::string &name,bool ok,const std::string &detail) {
    std::cout<<(ok?"PASS ":"FAIL ")<<name<<": "<<detail<<"\n";
    if(!ok) ++failures;
}
TilesFramework setup(Region &tab,Region &dungeon,bool sheet) {
    TilesFramework f; f.m_region_tab=&tab; f.m_region_tile=&dungeon;
    f.m_revival_layout_bag_open=true; bag_open=true;
    tab.active=true; tab.dungeon=false; dungeon.active=true; dungeon.dungeon=true;
    f.m_layers[0].m_regions={&tab,&dungeon};
    if(sheet) {
        f.m_revival_bag_layout.mode=revival_bag_layout::bag_mode::scrolling;
        f.m_revival_bag_layout.sheet_x=0; f.m_revival_bag_layout.sheet_width=300;
        f.m_revival_bag_layout.toolbar_visible=true; f.m_revival_bag_layout.toolbar_y=0;
        f.m_revival_bag_layout.clip_y=44; f.m_revival_bag_layout.visible_rows=2;
        f.m_revival_bag_layout.logical_rows=6;
    }
    return f;
}
void ordinary_two_actions() {
    Region tab,dungeon; tab.keys={811,812}; auto f=setup(tab,dungeon,false);
    wm_mouse_event a{wm_mouse_event::PRESS,wm_mouse_event::LEFT,10,60};
    int k1=f.handle_mouse(a); bool open1=bag_open && !f.closed;
    int k2=f.handle_mouse(a); bool open2=bag_open && !f.closed;
    result("ordinary consecutive item actions",k1==811 && k2==812 && open1 && open2,
           "keys="+std::to_string(k1)+","+std::to_string(k2)+" open="+std::to_string(open1)+","+std::to_string(open2));
}
void compact_sheet_two_actions() {
    Region tab,dungeon; tab.keys={821,822}; auto f=setup(tab,dungeon,true);
    wm_mouse_event a{wm_mouse_event::PRESS,wm_mouse_event::LEFT,10,60};
    int k1=f.handle_mouse(a); bool open1=bag_open && !f.closed;
    int k2=f.handle_mouse(a); bool open2=bag_open && !f.closed;
    result("compact sheet consecutive item actions",k1==821 && k2==822 && open1 && open2,
           "keys="+std::to_string(k1)+","+std::to_string(k2)+" open="+std::to_string(open1)+","+std::to_string(open2));
}
void paging_and_tab_switch() {
    Region tab,dungeon; auto f=setup(tab,dungeon,true);
    { Region tab2,dungeon2; auto regular=setup(tab2,dungeon2,false);
      wm_mouse_event hit{wm_mouse_event::PRESS,wm_mouse_event::LEFT,250,60};
      int tab_key=regular.handle_mouse(hit);
      result("ordinary tab switch",tab_key==0 && tab2.tab==TAB_OTHER && bag_open && !regular.closed,
             "key="+std::to_string(tab_key)); }
    wm_mouse_event down{wm_mouse_event::PRESS,wm_mouse_event::LEFT,70,10};
    f.handle_mouse(down); wm_mouse_event release{wm_mouse_event::RELEASE,wm_mouse_event::LEFT,70,10};
    f.handle_mouse(release); int offset=f.m_revival_bag_layout.row_offset;
    wm_mouse_event sw{wm_mouse_event::PRESS,wm_mouse_event::LEFT,250,60};
    int key=f.handle_mouse(sw);
    result("sheet paging and tab switch",offset==1 && key==0 && tab.tab==TAB_OTHER
           && f.m_revival_bag_layout.row_offset==0 && bag_open && !f.closed,
           "offset="+std::to_string(offset)+" tab="+std::to_string(tab.tab)+" key="+std::to_string(key)+" open="+std::to_string(bag_open));
}
void modal_preemption() {
    const int modes[]={MOUSE_MODE_MORE,MOUSE_MODE_PROMPT,MOUSE_MODE_YESNO};
    for(bool sheet:{false,true}) for(int mode:modes) for(int button:{wm_mouse_event::LEFT,wm_mouse_event::RIGHT}) {
        Region tab,dungeon; auto f=setup(tab,dungeon,sheet); mouse_control::mode=mode;
        wm_mouse_event e{wm_mouse_event::PRESS,button,10,60}; int key=f.handle_mouse(e);
        int expected=button==wm_mouse_event::LEFT?CK_MOUSE_CLICK:CK_MOUSE_CMD;
        result(std::string(sheet?"sheet":"ordinary")+" modal mode="+std::to_string(mode)+" button="+std::to_string(button),
               key==expected && tab.calls==0 && dungeon.calls==0 && bag_open && !f.closed && (!sheet || f.m_revival_sheet_release),
               "key="+std::to_string(key)+" expected="+std::to_string(expected)+" region_calls="+std::to_string(tab.calls+dungeon.calls));
    }
    mouse_control::mode=MOUSE_MODE_COMMAND;
}
void deliberate_close_paths() {
    { Region tab,dungeon; auto f=setup(tab,dungeon,false);
      wm_mouse_event e{wm_mouse_event::PRESS,wm_mouse_event::LEFT,510,10}; int key=f.handle_mouse(e);
      result("dungeon deliberate close",key==0 && f.closed && !bag_open,"key="+std::to_string(key)+" closed="+std::to_string(f.closed)); }
    { Region tab,dungeon; auto f=setup(tab,dungeon,true);
      wm_mouse_event p{wm_mouse_event::PRESS,wm_mouse_event::LEFT,270,10}; f.handle_mouse(p);
      wm_mouse_event r{wm_mouse_event::RELEASE,wm_mouse_event::LEFT,270,10}; int key=f.handle_mouse(r);
      result("sheet Close deliberate close",key==0 && f.closed && !bag_open,"key="+std::to_string(key)+" closed="+std::to_string(f.closed)); }
}
int main(){ ordinary_two_actions(); compact_sheet_two_actions(); paging_and_tab_switch();
    modal_preemption(); deliberate_close_paths();
    std::cout<<"RESULT failures="<<failures<<"\n"; return failures?1:0; }
'''
    with tempfile.TemporaryDirectory(prefix="bag-persistence-") as td:
        cpp = Path(td) / "bag.cpp"
        exe = Path(td) / "bag"
        cpp.write_text(harness)
        subprocess.run(["clang++", "-std=c++14", "-Wall", "-Wextra",
                        "-I", str(TILESDL.parent), str(cpp), "-o", str(exe)], check=True)
        result = subprocess.run([str(exe)], text=True, capture_output=True)
        print(result.stdout, end="")
        if result.stderr:
            print(result.stderr, end="")
        if result.returncode:
            raise SystemExit(result.returncode)
    print("PASS bag persistence mouse regression")


if __name__ == "__main__":
    main()
