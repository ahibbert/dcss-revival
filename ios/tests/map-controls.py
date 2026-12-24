#!/usr/bin/env python3
"""Run the production map event loop, chooser and command region against simulated events."""
from pathlib import Path
import re
import subprocess
import tempfile

game = Path(__file__).resolve().parents[2] / "crawl-ref/source"
src = (game / "viewmap.cc").read_text()
region = (game / "tilereg-cmd.cc").read_text()

def part(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]

options = part(src, "    bool map_accepts_input()", "\n#endif")
loop = part(src, "        while (map_view->is_alive()", "        ui::pop_layout();")
mouse = part(region, "int CommandRegion::handle_mouse(", "\n}") + "\n}"
commands = sorted(set(re.findall(r"\bCMD_MAP_\w+", options)))
assert "if (!map_accepts_input())" in part(src, "int k = tiles.handle_mouse", "if (k == CK_MOUSE_CLICK")
program = r'''
#include "RevivalAim.h"
#include <algorithm>
#include <cassert>
#include <cstdio>
#include <memory>
#include <string>
#include <vector>
#define REVIVAL_IOS 1
#define USE_TILE_LOCAL 1
using namespace std;
using revival_aim::action;
void RevivalRefreshMoreControl() {}
enum command_type {CMD_NO_CMD, ''' + ", ".join(commands) + r'''};
int checks=0;
void check(bool good,const char *label){
    if(!good){fprintf(stderr,"FAIL %s\n",label);abort();}
    ++checks;
}
enum {MF_SINGLESELECT=1,MF_ARROWS_SELECT=2,KMC_CONFIRM=3,MEL_ITEM=4,CK_NO_KEY=-5,CK_MOUSE_CMD=-8};
struct {bool seen_hups=false;} crawl_state;
bool persistent=true;
bool is_map_persistent(){return persistent;}
struct UIMapView;
static shared_ptr<UIMapView> map_view;
bool top=true;
namespace ui {
    shared_ptr<UIMapView> top_layout(){return top?map_view:nullptr;}
    void pump_events();
}
struct MenuEntry{
    string label;
    MenuEntry(string name,int,int quantity,int):label(name){assert(quantity==1);}
};
vector<string> taps;
struct Menu{
    vector<MenuEntry*> rows;
    Menu(int,const char*,int){}
    ~Menu(){for(auto r:rows)delete r;}
    void set_more(string){}
    void add_entry(MenuEntry* r){rows.push_back(r);}
    void set_hovered(int index){assert(index==0);}
    vector<MenuEntry*> show(){
        check(rows.size()>=2&&rows.size()<=5&&!taps.empty(),"compact options page");
        check(!revival_aim::context().active(),"native buttons inactive beneath menu");
        auto name=taps.front();taps.erase(taps.begin());
        if(name=="HUP"){crawl_state.seen_hups=true;return {rows.back()};}
        if(name=="replace"){top=false;return {rows.back()};}
        if(name=="cancel")return {};
        if(name=="unknown"){static MenuEntry other("other",0,1,0);return {&other};}
        if(name=="multiple")return {rows[0],rows[1]};
        if(name[0]=='!'){
            for(auto r:rows)check(r->label!=name.substr(1),"unavailable choice absent");
            return {};
        }
        for(auto r:rows)if(r->label==name)return {r};
        fprintf(stderr,"missing option %s\n",name.c_str());abort();
    }
};
struct UIMapView {
    struct {bool on_level=true, allow_offlevel=true, redraw_map=true;} m_state;
    vector<command_type> commands;
    bool alive=true;
    int paints=0;
    bool is_alive() const {return alive;}
    void _expose(){++paints;}
    void process_command(command_type c){
        commands.push_back(c);
        if(c==CMD_MAP_EXIT_MAP||c==CMD_MAP_GOTO_TARGET)alive=false;
        if(c==CMD_MAP_DESCRIBE)top=false;
    }
''' + options + r'''
};
struct {bool map=true;bool get_map_display(){return map;} void revival_apply_panels(){}} tiles;
int map_calls=0,normal_calls=0;
void process_map_command(command_type){++map_calls;}
void process_command(command_type){++normal_calls;}
struct wm_mouse_event{enum{LEFT=1};int button=LEFT;};
struct CommandRegion{
    struct {int idx=CMD_MAP_EXIT_MAP;} m_items[1];int m_last_clicked_item=-1;
    bool place_cursor(wm_mouse_event&,unsigned &idx){idx=0;return true;}
    int handle_mouse(wm_mouse_event&);
};
''' + mouse + r'''
vector<action> presses;
int pumps=0;
void ui::pump_events(){
    auto &ch=revival_aim::context();
    assert(++pumps<5);
    if(presses.empty()){crawl_state.seen_hups=true;return;}
    check(ch.active()&&ch.for_map(),"map owns fresh controls");
    auto a=presses.front();presses.erase(presses.begin());
    auto ticket=ch.reserve(ch.snapshot(),a);
    check(ticket&&ch.receive(ticket),"reserved ticket received");
    if(!taps.empty()&&taps.front()=="invalidate"){ch.end();taps.erase(taps.begin());}
}
void run(){
''' + loop + r'''
}
void test(action a,vector<string> rows,command_type expected,bool here=true,bool off=true){
    top=true;crawl_state.seen_hups=false;pumps=0;
    map_view=make_shared<UIMapView>();
    map_view->m_state.on_level=here;map_view->m_state.allow_offlevel=off;
    taps=rows;presses={a};
    run();
    check(taps.empty()&&presses.empty()&&!revival_aim::context().active(),"no leftover press or live ticket");
    auto &seen=map_view->commands;
    check(expected==CMD_NO_CMD?seen.empty():seen==vector<command_type>{expected},"one stock command or no action");
    check(map_view->paints==(expected!=CMD_NO_CMD&&map_view->alive&&top?1:0),"redraw only live unobscured map");
}
int main(){
    revival_aim::context().publish_room(true);
    test(action::select,{},CMD_MAP_GOTO_TARGET,true,false);
    test(action::cancel,{},CMD_MAP_EXIT_MAP);
    test(action::previous,{},CMD_MAP_DESCRIBE);
    auto find=action::next,more=action::more;
    for(string s:{"HUP","replace","unknown","cancel","multiple","Back to map","invalidate"})
        test(more,{s},CMD_NO_CMD);
    test(find,{"My position"},CMD_MAP_FIND_YOU);
    test(find,{"!My position"},CMD_NO_CMD,false);
    test(more,{"!Change level"},CMD_NO_CMD,true,false);
    test(find,{"Stairs and portals","Upstairs"},CMD_MAP_FIND_UPSTAIR);
    test(find,{"Stairs and portals","Downstairs"},CMD_MAP_FIND_DOWNSTAIR);
    test(find,{"Stairs and portals","Portal"},CMD_MAP_FIND_PORTAL);
    test(find,{"Stairs and portals","Trap"},CMD_MAP_FIND_TRAP);
    test(find,{"Items and landmarks","Next stash"},CMD_MAP_FIND_STASH);
    test(find,{"Items and landmarks","Previous stash"},CMD_MAP_FIND_STASH_REVERSE);
    test(find,{"Items and landmarks","Waypoint"},CMD_MAP_FIND_WAYPOINT);
    test(find,{"Items and landmarks","Altar"},CMD_MAP_FIND_ALTAR);
    test(find,{"Items and landmarks","Back","Find exclusion"},CMD_MAP_FIND_EXCLUDED);
    test(more,{"Change level","Previous level"},CMD_MAP_PREV_LEVEL);
    test(more,{"Change level","Next level"},CMD_MAP_NEXT_LEVEL);
    test(more,{"Change level","Choose level"},CMD_MAP_GOTO_LEVEL);
    test(more,{"Set waypoint"},CMD_MAP_ADD_WAYPOINT);
    test(more,{"Travel exclusions","Cycle exclusion"},CMD_MAP_EXCLUDE_AREA);
    persistent=false;
    test(more,{"Travel exclusions","!Cycle exclusion"},CMD_NO_CMD);
    test(more,{"Map tools","!Annotate level"},CMD_NO_CMD);
    persistent=true;
    test(more,{"Map tools","Annotate level"},CMD_MAP_ANNOTATE_LEVEL);
    test(more,{"Map tools","Zoom","Back","Annotate level"},CMD_MAP_ANNOTATE_LEVEL,false);
    test(more,{"Travel exclusions","Choose radius"},CMD_MAP_EXCLUDE_RADIUS);
    test(more,{"Travel exclusions","Clear exclusions...","Back","Back","Back to map"},CMD_NO_CMD);
    test(more,{"Travel exclusions","Clear exclusions...","Clear all exclusions"},CMD_MAP_CLEAR_EXCLUDES);
    test(more,{"Map tools","Zoom","Zoom in"},CMD_MAP_ZOOM_IN);
    test(more,{"Map tools","Zoom","Zoom out"},CMD_MAP_ZOOM_OUT);
    test(more,{"Map tools","Map help"},CMD_MAP_HELP);
    test(more,{"Map tools","Map memory","Find unexplored area"},CMD_MAP_EXPLORE);
    test(more,{"Map tools","Map memory","!Find unexplored area"},CMD_NO_CMD,false);
    test(more,{"Map tools","Map memory","Clear map or trail"},CMD_MAP_CLEAR_MAP);
    test(more,{"Map tools","Map memory","Forget map...","Forget this map"},CMD_MAP_FORGET);
    test(more,{"Map tools","Map memory","Forget map...","Back","Restore remembered map"},CMD_MAP_UNFORGET);
    CommandRegion region;wm_mouse_event e;
    check(region.handle_mouse(e)==CK_NO_KEY&&map_calls==1&&!normal_calls,"handled command cannot trigger description");
    tiles.map=false;
    check(region.handle_mouse(e)==CK_MOUSE_CMD&&map_calls==1&&normal_calls==1,"normal command unaffected");
    printf("PASS %d map controls, command dispatch, ticket and redraw checks\n",checks);
}
'''
with tempfile.TemporaryDirectory(prefix="map-controls-") as tmp:
    path = Path(tmp) / "map.cc"
    path.write_text(program)
    exe = path.with_suffix("")
    subprocess.run(["clang++", "-std=c++14", "-I", str(game), str(path), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True, timeout=10)
