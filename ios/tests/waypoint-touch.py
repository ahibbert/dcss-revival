#!/usr/bin/env python3
"""Exercise real waypoint input and mutation loops with a disposable in-memory cache."""
from pathlib import Path
import subprocess
import tempfile

tests = Path(__file__).resolve().parent
game = tests.parents[1] / "crawl-ref" / "source"
source = (game / "travel.cc").read_text()
touch = (game / "revival-touch-target.h").read_text()
touch = touch[touch.index("struct revival_touch_target_state"):touch.rindex("#endif\n#endif")]
start = source.index("#if defined(REVIVAL_IOS)",source.index("void TravelCache::update_waypoints()"))
handlers = source[start:source.index("void TravelCache::set_waypoint(",start)]
program = r'''
#include "touch-display.h"
#include <algorithm>
#include <deque>
#include <utility>
enum {MF_SINGLESELECT=1,MF_ARROWS_SELECT=2,KMC_CONFIRM=3,MEL_ITEM=1,
      CMD_MENU_EXIT=10,CMD_MENU_PAGE_UP,CMD_MENU_PAGE_DOWN,MSG_OK,MSGCH_PROMPT,
      BRANCH_ABYSS=99,TRAVEL_WAYPOINT_COUNT=100};
using command_type=int;
namespace ui {
shared_ptr<Widget> current;
shared_ptr<Widget> top_layout(){return current;}
}
int checks,failures,pages,updates;
void check(bool ok,const char* msg){++checks;if(!ok){fprintf(stderr,"FAIL %s\n",msg);++failures;}}
deque<int> steps;
int next_key(){assert(!steps.empty());int k=steps.front();steps.pop_front();return k;}
int getchm(){return next_key();}
int get_ch(){return next_key();}
int toalower(int k){return tolower(k);}
void mpr(const char*){}
void mprf(int,const char*,...){}
void canned_msg(int){}
void clear_messages(){}
struct {int where_are_you=0;} you;
bool is_connected_branch(int b){return b==0;}
struct MenuEntry {
    string text;int key,secondary=0;
    MenuEntry(string s,int level,int qty=0,int k=0):text(s),key(k){
        assert(level==MEL_ITEM&&qty>0&&key!=0);
    }
    void add_hotkey(int k){secondary=k;}
};
string warning;
vector<int> available;
struct Menu {
    bool alive=true;
    struct {
        shared_ptr<Box> vbox=make_shared<Box>(Widget::VERT);
        shared_ptr<Popup> popup=make_shared<Popup>(vbox);
    } m_ui;
    vector<MenuEntry*> entries;
    Menu(int flags,const string&,int k){assert(flags==(MF_SINGLESELECT|MF_ARROWS_SELECT)&&k==KMC_CONFIRM);}
    ~Menu(){for(auto e:entries)delete e;}
    virtual bool skip_process_command(int){return false;}
    void set_title(const string&){}
    void set_more(const string& s){warning=s;}
    void set_hovered(int i){assert(i==0);}
    void add_entry(MenuEntry* e){entries.push_back(e);}
    bool process_command(int k){if(k==CMD_MENU_EXIT)return false;++pages;return true;}
    vector<MenuEntry*> show(){
        auto parent=ui::current;
        ui::current=m_ui.popup;
        available.clear();
        for(auto e:entries)available.push_back(e->key);
        assert(available.front()==CK_ESCAPE&&available.size()<=12);
        while(true){
            int k=next_key();
            if(k=='u'||k=='p'||k=='c'||k=='x'){
                gesture(*m_ui.vbox,k=='u'?"Up":k=='p'?"Down":"Cancel",k=='x'?"drag":"tap");
                if(alive)continue;
                ui::current=parent;return {entries.at(1)};
            }
            if(k=='!')crawl_state.seen_hups=true;
            ui::current=k=='s'?make_shared<Widget>():parent;
            if(k=='!'||k=='s')return {entries.at(1)};
            if(k=='m')return {entries.at(1),entries.at(0)};
            if(k=='n')return {nullptr};
            for(auto row:entries)if(row->key==k||row->secondary==k){
                assert(k==CK_ESCAPE||skip_process_command(k));
                return {row};
            }
            return {};
        }
    }
};
struct TravelCache {
    string waypoints[TRAVEL_WAYPOINT_COUNT];
    void list_waypoints(){}
    bool is_valid_waypoint(int i){return !waypoints[i].empty();}
    vector<string> get_waypoint_descs(){return {begin(waypoints),end(waypoints)};}
    int get_waypoint_count(){return count_if(begin(waypoints),end(waypoints),[](const string& s){return !s.empty();});}
    void update_waypoints(){++updates;}
    void set_waypoint(int n,int x,int y){
        assert(n>=0&&n<10);
        waypoints[n]=to_string(x)+","+to_string(y);
        update_waypoints();
    }
    void add_waypoint(int,int);
    void delete_waypoint();
};
''' + touch + handlers + r'''
int main(){
    TravelCache c;
    for(int i=0;i<10;++i){
        steps={'0'+i};c.add_waypoint(i,17);
        check(c.waypoints[i]==to_string(i)+",17"&&updates==i+1,"exact coordinates once");
#ifdef REVIVAL_IOS
        check(available.size()==(i?12:11),"no reserved slots or unavailable delete");
#endif
    }
    steps={'0'};c.add_waypoint(-1,-1);
    check(c.waypoints[0]=="-1,-1","overwrite on current square");
    auto before=c.get_waypoint_descs();
    steps={CK_ESCAPE};c.add_waypoint(80,40);
    check(c.get_waypoint_descs()==before,"escape assignment");
#ifdef REVIVAL_IOS
    for(int k:{'!','s','m','n','c'}){
        steps={k};c.add_waypoint(80,40);
        check(c.get_waypoint_descs()==before,"interrupted, stale or cancelled assignment");
        crawl_state.seen_hups=false;ui::current.reset();
    }
    for(int branch:{0,1,99}){
        you.where_are_you=branch;
        steps={'p','u','x',CK_ESCAPE};
        c.add_waypoint(2,3);
        check(c.get_waypoint_descs()==before,"paging and drag do not assign");
        check(warning==(branch==0?"":branch==99?"Waypoints on this level may disappear at any time.":
                          "Waypoints will disappear once you leave this level."),"warning visible");
    }
    check(pages==6,"both page commands");
#endif
    steps={'d',CK_ESCAPE};c.add_waypoint(8,4);
    check(c.get_waypoint_descs()==before,"cancel delete");
    steps={'D','2','7',CK_ESCAPE};c.add_waypoint(8,4);
    check(c.get_waypoint_count()==8&&!c.is_valid_waypoint(2)&&!c.is_valid_waypoint(7)
          &&updates==13&&steps.empty(),"repeated delete then cancel");
#ifdef REVIVAL_IOS
    check(available.size()==10&&find(available.begin(),available.end(),'2')==available.end()
          &&available.back()=='*',"occupied slots only, explicit delete all");
#endif
    steps={'d','*'};c.add_waypoint(8,4);
    check(!c.get_waypoint_count()&&updates==14&&steps.empty(),"delete all exits");
    steps={'9'};c.add_waypoint(1,2);steps={'d','9'};c.add_waypoint(1,2);
    check(!c.get_waypoint_count()&&updates==16&&steps.empty(),"last removal exits");
    printf("PASS %d waypoint assignment, coordinate, cancellation and deletion checks\n",checks);
    return failures?1:0;
}
'''
with tempfile.TemporaryDirectory(prefix="waypoint-touch-") as tmp:
    src = Path(tmp) / "waypoint.cc"
    exe = Path(tmp) / "waypoint"
    src.write_text(program)
    for flags in ([], ["-DREVIVAL_IOS", "-DUSE_TILE_LOCAL"]):
        subprocess.run(["clang++", "-std=c++17", "-fsanitize=address", *flags,
                        "-I", str(tests), str(src), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)
