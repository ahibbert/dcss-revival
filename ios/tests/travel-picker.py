#!/usr/bin/env python3
"""Drive the real travel picker callbacks after population and its guarded iOS footer."""
from pathlib import Path
import subprocess
import tempfile

tests = Path(__file__).resolve().parent
game = tests.parents[1] / "crawl-ref" / "source"
source = (game / "travel.cc").read_text()
menu = source[source.index("class TravelPromptMenu : public PromptMenu"):source.index("level_id find_up_level(level_id curr")]
def section(begin, end):
    pos = menu.index(begin)
    return menu[pos:menu.index(end, pos)]
waypoints = section("vector<string> wdescs =", "else if (travel_mode == Mode::altars)").rstrip()[:-1]
branches = section("for (const branch_type &br : prompt_branches)", "        update_menu(true);").rstrip()[:-1]
common = r'''
#include "touch-display.h"
#include <utility>
enum {ID_FIRST_UI_WAYPOINT=-1, ID_CANCEL=-1000, ID_REPEAT=-101, ID_UP=-99, ID_DOWN=-100};
enum {TPF_REMEMBER_TARGET=1,TPF_SHOW_ALL_BRANCHES=2,TPF_ALLOW_WAYPOINTS=4,TPF_ALLOW_UPDOWN=8};
enum {MF_SINGLESELECT=1,MF_ARROWS_SELECT=2,KMC_CONFIRM=3,MEL_ITEM=4,
      CMD_MENU_EXIT,CMD_MENU_PAGE_UP,CMD_MENU_PAGE_DOWN};
using branch_type=int;
const int NUM_BRANCHES=3;
#define CONTROL(x) ((x)&31)
struct level_id {
    int branch=1;
    static level_id current(){return {};}
};
int parent=0;
int parent_branch(int){return parent;}
struct Destination {level_id id;} level_target;
string trans_travel_dest="D:3";
string _get_trans_travel_dest(const Destination&){return trans_travel_dest;}
struct Branch {string shortname; int travel_shortcut;} branches[]={{"D",'D'},{"Orc",'O'},{"Elf",'E'}};
int tolower_safe(int c){return tolower(c);}
struct Cache {
    vector<string> desc={"D:1","","","D:5","","","","","","Orc:1"};
    vector<string> get_waypoint_descs(){return desc;}
    bool is_valid_waypoint(int i){return !desc.at(i).empty();}
    int get_waypoint_count(){return count_if(desc.begin(),desc.end(),[](const string& s){return !s.empty();});}
} travel_cache;
int help=0;
void show_interlevel_travel_altar_help(){help=2;}
void show_interlevel_travel_branch_help(){help=1;}
struct MenuEntry {
    string label;
    int key;
    function<bool(const MenuEntry&)> on_select;
    MenuEntry(string s,int k,function<bool(const MenuEntry&)> action)
        :label(s),key(k),on_select(action){}
    MenuEntry(string s,int level,int count,int k):label(s),key(k){assert(level==MEL_ITEM&&count==1);}
    void add_hotkey(int){}
};
struct PromptMenu {
    vector<unique_ptr<MenuEntry>> items;
    void add_entry(MenuEntry* item){items.emplace_back(item);}
    virtual bool process_key(int k){return k!=CK_ESCAPE;}
    bool ui_is_initialized(){return true;}
    bool is_set(int){return true;}
};
int checks,failures;
void check(bool ok,const char* what){++checks;if(!ok){fprintf(stderr,"FAIL %s\n",what);++failures;}}
'''
picker = r'''
struct TravelPromptMenu: PromptMenu {
    enum class Mode { normal, waypoints, altars };
    Mode travel_mode=Mode::normal;
    int prompt_flags=TPF_ALLOW_UPDOWN|TPF_REMEMBER_TARGET|TPF_ALLOW_WAYPOINTS;
    int result=ID_CANCEL;
    bool altars=true;
    bool seen_altars() const{return altars;}
    Destination def_target;
    vector<branch_type> prompt_branches={0,1,2};
''' + section("bool mode_allowed(", "void refresh_prompt()") + r'''
    __attribute__((noinline)) void populate_menu(){
        items.clear();
        int def_choice=0;
        if(travel_mode==Mode::waypoints){
''' + waypoints + r'''
        } else if(travel_mode==Mode::normal) {
''' + branches + r'''
        }
    }
''' + section("bool process_key(int keyin) override", "bool cycle_mode(bool")
rows = r'''
    TravelPromptMenu p;
    p.process_key('*');
    check(p.items.size()==3,"three non-adjacent waypoint rows");
    for(auto &row:p.items){
        p.result=ID_CANCEL;
        check(!row->on_select(*row)&&p.result==ID_FIRST_UI_WAYPOINT-(row->key-'0'),
              "waypoint row keeps its original number");
    }
    p.process_key('*');
    for(int i=0;i<3;++i){
        p.result=ID_CANCEL;
        check(!p.items.at(i)->on_select(*p.items.at(i))&&p.result==i,"branch row keeps its destination");
    }
'''
def run(program):
    with tempfile.TemporaryDirectory(prefix="travel-rows-") as tmp:
        src = Path(tmp) / "travel.cc"
        exe = Path(tmp) / "travel"
        src.write_text(program)
        subprocess.run(["clang++", "-std=c++17", "-O1", "-fsanitize=address",
                        "-fsanitize-address-use-after-return=always",
                        "-I", str(tests), str(src), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)

touch = (game / "revival-touch-target.h").read_text()
touch = touch[touch.index("struct revival_touch_target_state"):touch.rindex("#endif\n#endif")]
assert "init_travel_controls();" in menu and "Menu::show();" in section("int run()", "    int result;")
extra = r'''
namespace ui {
shared_ptr<Widget> current;
shared_ptr<Widget> top_layout(){return current;}
}
vector<string> script,labels;
struct Menu {
    vector<MenuEntry*> entries;
    int hover=-1;
    Menu(int f,const string&,int k){assert(f==(MF_ARROWS_SELECT|MF_SINGLESELECT)&&k==KMC_CONFIRM);}
    ~Menu(){for(auto entry:entries)delete entry;}
    void set_more(string){}
    void add_entry(MenuEntry *e){entries.push_back(e);}
    void set_hovered(int i){hover=i;}
    vector<MenuEntry*> show(){
        assert(hover==0&&entries.size()<=5&&entries.front()->label=="Back");
        labels.clear();
        for(auto e:entries)labels.push_back(e->label);
        assert(!script.empty());
        string key=script.front();
        script.erase(script.begin());
        if(key=="Esc")return {};
        if(key=="HUP"){crawl_state.seen_hups=true;return {entries.at(1)};}
        if(key=="swap"){ui::current=make_shared<Widget>();return {entries.at(1)};}
        if(key=="multiple")return {entries.at(0),entries.at(1)};
        for(auto e:entries)if(e->label==key)return {e};
        fprintf(stderr,"unknown option %s\n",key.c_str());abort();
    }
};
'''
hooks = r'''
    bool alive=true;
    int m_kmc=0;
    struct {
        shared_ptr<Box> vbox=make_shared<Box>(Widget::VERT);
        shared_ptr<Popup> popup=make_shared<Popup>(vbox);
    } m_ui;
    void set_more(string){}
    vector<int> commands;
    bool process_command(int k){commands.push_back(k);return k!=CMD_MENU_EXIT;}
    TravelPromptMenu(){
        crawl_state.seen_hups=false;
        ui::current=m_ui.popup;
        init_travel_controls();
        assert(m_kmc==KMC_CONFIRM);
    }
    void tap(string label,string kind="tap"){gesture(*m_ui.vbox,label,kind);}
    void more(vector<string> keys){
        script=keys;
        tap("More");
        assert(script.empty());
    }
''' + section("shared_ptr<revival_touch_target_state> touch_controls;", "#endif")
main = r'''
    for(auto entry:vector<pair<string,int>>{
            {"Current branch",1},{"Parent branch",0},{"One level up",ID_UP},{"One level down",ID_DOWN}}){
        TravelPromptMenu m;
        m.more({"Nearby levels",entry.first});
        check(!m.alive&&m.touch_done&&m.result==entry.second,"nearby destination");
    }
    TravelPromptMenu m;
    m.more({"Nearby levels","Back","Other lists","Waypoints"});
    check(m.alive&&m.items.size()==3&&m.result==ID_CANCEL,"list switch does not start travel");
    m.more({"Other lists","Altars"});
    m.more({"Travel help"});
    check(help==2&&m.alive,"altar help");
    m.more({"Other lists","Branches"});
    m.more({"Travel help"});
    check(help==1&&m.alive&&m.items.size()==3,"branch help");
    m.more({"Repeat D:3"});
    check(!m.alive&&m.result==ID_REPEAT,"repeat");
    TravelPromptMenu limited;
    limited.prompt_flags=TPF_SHOW_ALL_BRANCHES;
    parent=NUM_BRANCHES;
    limited.more({"Back"});
    check(labels==vector<string>{"Back","Nearby levels"},"no unavailable options");
    limited.more({"Nearby levels","Esc"});
    check(labels==vector<string>{"Back","Current branch"},"no parent or up/down");
    limited.tap("Up");limited.tap("Down");
    for(string kind:{"drag","reflow","right","orphan"}){
        limited.tap("Cancel",kind);
        limited.tap("More",kind);
        check(limited.alive,"interrupted gesture");
    }
    limited.tap("Cancel");
    check(!limited.alive&&limited.result==ID_CANCEL&&limited.commands==
          vector<int>{CMD_MENU_PAGE_UP,CMD_MENU_PAGE_DOWN,CMD_MENU_EXIT},"page and cancel");
    for(string mode:{"HUP","swap","multiple","Esc"}){
        TravelPromptMenu interrupted;
        interrupted.more({"Nearby levels",mode});
        check(interrupted.result==ID_CANCEL&&interrupted.alive,"invalid selection ignored");
    }
    printf("PASS %d travel picker checks including delayed rows, list switches and cancellation\n",checks);
    return failures?1:0;
}
'''
run(common + touch + extra + picker + hooks + "};\nint main(){\n" + rows + main)
