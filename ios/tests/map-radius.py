#!/usr/bin/env python3
"""Exercise the local iOS map exclusion-radius picker and cancellation path."""
from pathlib import Path
import subprocess
import tempfile
import sys

root = Path(__file__).resolve().parents[2]
source = (root / "crawl-ref/source/viewmap.cc").read_text()
failures = []

def check(ok, message):
    if not ok:
        failures.append(message)

case_start = source.index("case CMD_MAP_EXCLUDE_RADIUS:")
case = source[case_start:source.index("case CMD_MAP_MOVE_DOWN_LEFT:", case_start)]
check('#include "revival-touch-target.h"' in source,
      "missing guarded touch target helper")
check("_map_radius_touch_choice" in source,
      "missing iOS radius choice helper")
check("if (radius < 0)" in case and "set_exclude(state.lpos.pos, radius)" in case,
      "cancelled radius can mutate the exclusion")
check("getchm() - '0'" in case,
      "ordinary numeric keyboard path changed")
check(case.count("set_exclude(state.lpos.pos, radius)") == 1,
      "confirmed radius is not applied exactly once at the original coordinate")
check(case.count("_reset_travel_colours(*state.features, state.on_level);") == 1,
      "radius confirmation does not rebuild exactly once")
check("'0' + radius" in source and "One square" in source,
      "numeric shortcuts or zero-radius label changed")

if failures:
    for failure in failures:
        print("FAIL " + failure, file=sys.stderr)
    print(f"{len(failures)} map radius failures", file=sys.stderr)
    raise SystemExit(1)

def method(text, signature):
    at = text.index(signature)
    brace = text.index("{", at)
    depth = 0
    for i in range(brace, len(text)):
        depth += text[i] == "{"
        depth -= text[i] == "}"
        if depth == 0:
            return text[at:i + 1]
    raise AssertionError(signature)

helper = method(source, "static int _map_radius_touch_choice()")
touch_text = (root / "crawl-ref/source/revival-touch-target.h").read_text()
touch = touch_text[touch_text.index("struct revival_touch_target_state"):
                   touch_text.rindex("#endif\n#endif")] + ";"
program = (root / "ios/tests/touch-display.h").read_text() + r'''
#include <cstdio>
namespace ui { shared_ptr<Widget> current; shared_ptr<Widget> top_layout(){return current;} }
enum { MF_SINGLESELECT=1,MF_ALLOW_FORMATTING=2,MF_ARROWS_SELECT=4,KMC_CONFIRM=1,
       MEL_ITEM=2,CMD_MENU_EXIT=7,CMD_MENU_PAGE_UP=8,CMD_MENU_PAGE_DOWN=9 };
using command_type=int;
static int selected_index=-1,footer_action=-1,pages_up=0,pages_down=0,exits=0;
static bool hup=false,wrong_parent=false;
struct MenuEntry {string text;int key;void*data=nullptr;MenuEntry(string s,int,int,int k):text(s),key(k){}};
struct Menu {
    vector<MenuEntry*> entries;int flags;string tag;int context,hovered=-1;bool alive=true;
    struct U {shared_ptr<Box> vbox=make_shared<Box>(Widget::VERT);shared_ptr<Popup> popup=make_shared<Popup>(vbox);} m_ui;
    Menu(int f,const char*t,int c):flags(f),tag(t),context(c){}
    ~Menu(){for(auto e:entries)delete e;}
    void set_title(string){}void set_more(string){}void add_entry(MenuEntry*e){entries.push_back(e);}
    void set_hovered(int h){hovered=h;}
    void add_touch_footer(shared_ptr<Widget> f){m_ui.vbox->add_child(f);}
    void touch_page(int cmd){process_command(cmd);}
    bool process_command(int cmd){if(cmd==CMD_MENU_PAGE_UP)++pages_up;else if(cmd==CMD_MENU_PAGE_DOWN)++pages_down;else if(cmd==CMD_MENU_EXIT){++exits;alive=false;}return false;}
    vector<MenuEntry*> show(){
        assert(flags==(MF_SINGLESELECT|MF_ALLOW_FORMATTING|MF_ARROWS_SELECT)&&context==KMC_CONFIRM&&hovered==0);
        assert(entries.size()==11 && entries[0]->key==CK_ESCAPE);
        for(int i=0;i<10;++i)assert(entries[i+1]->key=='0'+i);
        if(footer_action>=0){auto b=m_ui.vbox->children[0]->children[footer_action];ui::MouseEvent ev;b->down(ev);b->up(ev);footer_action=-1;return {};}
        auto parent=ui::current;ui::current=m_ui.popup;
        if(hup)crawl_state.seen_hups=true;
        if(wrong_parent)ui::current=make_shared<Widget>();else ui::current=parent;
        if(selected_index<0||selected_index>=(int)entries.size())return {};
        return {entries[selected_index]};
    }
};
''' + touch + '\n' + helper + r'''
#define REVIVAL_IOS
#define USE_TILE_LOCAL
enum { CMD_MAP_EXCLUDE_RADIUS=42 };
static int changes, rebuilds, updates, last_radius=-1;
static void set_exclude(int pos,int radius){assert(pos==73);++changes;last_radius=radius;}
static void _reset_travel_colours(int features,bool on){assert(features==17&&on);++updates;}
struct Features{void init(){++rebuilds;}} feats;
static void dispatch(){
    int features=17;
    struct State{struct{int pos;}lpos; int*features;bool on_level;Features*feats;};
    State state{{73},&features,true,&feats};
    switch(CMD_MAP_EXCLUDE_RADIUS){
''' + case + r'''
    }
}
static int failures,checks;
static void check(bool ok,const char*s){++checks;if(!ok){++failures;fprintf(stderr,"FAIL %s\n",s);}}
int main(){
    for(int i=0;i<10;++i){selected_index=i+1;hup=wrong_parent=false;check(_map_radius_touch_choice()==i,"each digit returns exact radius");}
    selected_index=1;check(_map_radius_touch_choice()==0,"zero is one square, not cancel");
    selected_index=0;check(_map_radius_touch_choice()==-1,"Cancel row does not select radius");
    selected_index=99;check(_map_radius_touch_choice()==-1,"stale selection rejected");
    selected_index=1;hup=true;check(_map_radius_touch_choice()==-1,"HUP cancels selection");hup=false;
    wrong_parent=true;check(_map_radius_touch_choice()==-1,"replaced parent rejects selection");wrong_parent=false;
    footer_action=1;_map_radius_touch_choice();check(pages_up==1,"Up pages radius choices");
    footer_action=2;_map_radius_touch_choice();check(pages_down==1,"Down pages radius choices");
    footer_action=0;_map_radius_touch_choice();check(exits==1,"Cancel uses menu exit");
    selected_index=0;dispatch();
    selected_index=4;hup=true;dispatch();hup=crawl_state.seen_hups=false;
    wrong_parent=true;dispatch();wrong_parent=false;
    check(!changes&&!updates&&!rebuilds,"cancel, HUP and stale parent skip mutation and rebuild");
    for(int i=0;i<10;++i){
        selected_index=i+1;dispatch();
        check(changes==i+1&&updates==changes&&rebuilds==changes&&last_radius==i,
              "apply chosen radius and refresh exactly once");
    }
    if(failures){fprintf(stderr,"%d failures in %d radius checks\n",failures,checks);return 1;}
    printf("PASS %d extracted radius choices, keyboard digits and guarded cancellation checks\n",checks);return 0;
}
'''
with tempfile.TemporaryDirectory(prefix="map-radius-") as tmp:
    src=Path(tmp)/"radius.cc";exe=Path(tmp)/"radius";src.write_text(program)
    build=subprocess.run(["clang++","-std=c++17","-I",str(root/"ios/tests"),str(src),"-o",str(exe)],text=True,capture_output=True)
    if build.returncode:raise SystemExit("extracted radius helper compile failed:\n"+build.stderr)
    run=subprocess.run([str(exe)],text=True,capture_output=True)
    if run.returncode:raise SystemExit(run.stderr or run.stdout or "radius simulation failed")
print(run.stdout,end="")
