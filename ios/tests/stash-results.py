#!/usr/bin/env python3
"""Exercise guarded touch controls for StashSearchMenu results."""
from pathlib import Path
import subprocess
import tempfile
import sys

root = Path(__file__).resolve().parents[2]
source = (root / "crawl-ref/source/stash.cc").read_text()
start = source.index("class StashSearchMenu : public Menu")
end = source.index("class StashMenuEntry", start)
menu = source[start:end]
failures = []

def check(ok, message):
    if not ok:
        failures.append(message)

check('#include "revival-touch-target.h"' in source,
      "missing guarded touch target helper")
check("init_touch_controls();" in menu and "void init_touch_controls()" in menu,
      "result footer is missing")
check("More" in menu and "show_touch_more()" in menu,
      "More submenu is missing")
check("CMD_MENU_PAGE_UP" in menu and "CMD_MENU_PAGE_DOWN" in menu
      and "CMD_MENU_EXIT" in menu,
      "paging or stock Cancel command is missing")
check("selected.front()" in menu and "ui::top_layout()" in menu
      and "crawl_state.seen_hups" in menu,
      "nested selection lacks parent and interruption checks")
check("key = '!';" in menu and "key = '/';" in menu and "key = '=';" in menu
      and "process_key(key)" in menu,
      "More options do not reuse stock result processing")
check("revival_touch_target_state" in menu and "KMC_CONFIRM" in menu,
      "touch releases are not row guarded")
check("More to show hidden results" in source and "Sort by %s" in source,
      "touch guidance or active result title is missing")

if failures:
    for failure in failures:
        print("FAIL " + failure, file=sys.stderr)
    print(f"{len(failures)} stash result failures", file=sys.stderr)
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

footer = method(menu, "void init_touch_controls()")
more = method(menu, "void show_touch_more()")
helper_text = (root / "crawl-ref/source/revival-touch-target.h").read_text()
helper = helper_text[helper_text.index("struct revival_touch_target_state"):
                     helper_text.rindex("#endif\n#endif")] + ";"
handler = method(source, "bool StashSearchMenu::process_key(int key)")
select = method(source, "stashmenu.on_single_selection = ")
title = method(source, "formatted_string StashSearchMenu::calc_title()")
display = (root / "ios/tests/touch-display.h").read_text()
display = display.replace("string text;", "string text; void cprintf(string s){text+=s;} void textcolour(int){}")
program = display + r'''
#include <cstdio>
namespace ui { shared_ptr<Widget> current; shared_ptr<Widget> top_layout(){return current;} }
enum { CMD_MENU_UP=91,CMD_MENU_DOWN=92, MF_SINGLESELECT=1, MF_ARROWS_SELECT=2, KMC_CONFIRM=3, MEL_ITEM=4,
       CMD_MENU_PAGE_UP=5, CMD_MENU_PAGE_DOWN=6, CMD_MENU_EXIT=7, ACT_EXECUTE=1, ACT_EXAMINE=2 };
static int selected_index=-1,shows;
static string interruption;
struct MenuEntry {virtual ~MenuEntry(){} string label;int key;MenuEntry(string s,int,int,int k):label(s),key(k){}};
static vector<string> shown;
struct Menu { virtual bool process_key(int key);
    vector<MenuEntry*> entries;int flags;string tag;int context;int hovered=-1;
    explicit Menu(int f,const char *t="",int c=0):flags(f),tag(t),context(c){}
    ~Menu(){for(auto e:entries)delete e;}
    void set_more(string){} void add_entry(MenuEntry*e){entries.push_back(e);}
    void set_hovered(int n){hovered=n;}
    vector<MenuEntry*> show(){
        ++shows;assert(flags==(MF_SINGLESELECT|MF_ARROWS_SELECT)&&context==KMC_CONFIRM&&hovered==0);
        shown.clear();for(auto e:entries)shown.push_back(e->label);
        auto parent=ui::current;ui::current=make_shared<Widget>();
        if(interruption=="hup")crawl_state.seen_hups=true;
        if(interruption=="wrong-parent")ui::current=make_shared<Widget>();else ui::current=parent;
        if(selected_index<0||selected_index>=(int)entries.size())return {};
        return {entries[selected_index]};
    }
};
''' + helper + r'''
using level_pos=int;
struct stash_search_result {level_pos pos=14;};
struct StashMenuEntry: MenuEntry {
    bool enabled=false,here=false;
    stash_search_result result;
    StashMenuEntry():MenuEntry("known",MEL_ITEM,1,'a'){}
    void set_here_enabled(bool value){enabled=value;}
    bool no_travel_needed()const{return here;}
    const stash_search_result *get_search_result()const{return &result;}
};
int maps,travels;
bool confirm=false;
bool show_map(level_pos pos,bool travel,bool show){assert(pos==14&&travel&&show);++maps;return confirm;}
void start_translevel_travel(level_pos pos){assert(pos==14);++travels;}
int strwidth(const string &s){return s.size();}
struct StashSearchMenu:Menu {
    struct Title {int colour=0,quantity=3;} header;
    Title *title=&header;
    formatted_string calc_title();
    int item_count(bool)const{return items.size();}
    bool request_toggle_sort_method=false,request_toggle_filter_useless=false;
    StashMenuEntry example;
    vector<MenuEntry*> items;
    int refresh=0;
    void update_menu(){++refresh;}
    void set_more(string){}
    int get_command(int key){return key==111?CMD_MENU_UP:key==112?CMD_MENU_DOWN:
        key==113?CMD_MENU_PAGE_UP:key==114?CMD_MENU_PAGE_DOWN:CMD_MENU_EXIT;}
    bool cycle_mode(bool){menu_action=menu_action==ACT_EXECUTE?ACT_EXAMINE:ACT_EXECUTE;return true;}
    function<bool(const MenuEntry&)> on_single_selection;
    bool alive=true,touch_done=false,process_result=true;
    int m_kmc=0,menu_action=ACT_EXECUTE;
    const char *sort_style="distance",*filtered="hide";
    struct {shared_ptr<Box> vbox=make_shared<Box>(Widget::VERT);shared_ptr<Popup> popup=make_shared<Popup>(vbox);} m_ui;
    shared_ptr<revival_touch_target_state> touch_controls;
    vector<int> keys,commands;
    bool process_key(int key) override;
    bool process_command(int cmd){commands.push_back(cmd);return cmd!=CMD_MENU_EXIT;}
    StashSearchMenu():Menu(0){crawl_state.seen_hups=false;ui::current=m_ui.popup;items.push_back(&example);init_touch_controls();}
    void tap(string label="More",string kind="tap"){gesture(*m_ui.vbox,label,kind);}
''' + footer + more + r'''
};
bool Menu::process_key(int key){
    auto &p=static_cast<StashSearchMenu&>(*this);
    if(p.items.empty())return false;
    if(key=='!')p.cycle_mode(true);
    return p.process_result;
}
''' + title + '\n' + handler.replace('{','{ keys.push_back(key);',1) + r'''
static int failures,checks;
static void check(bool b,const char*s){++checks;if(!b){++failures;fprintf(stderr,"FAIL %s\n",s);}}
int main(){
    for(int row=0;row<4;++row)for(bool returns:{false,true}){
        StashSearchMenu p;selected_index=row;p.process_result=returns;p.tap();
        check(shown.size()==4&&shown.front()=="Back","More rows and Back first");
        check(p.keys==(row==0?vector<int>{}:vector<int>{row==1?'!':row==2?'/':'='}),"exact stock key dispatch");
        const bool keep= row==0 || (row==1&&returns);
        check(p.alive==keep&&p.touch_done==!keep,"stock return controls parent lifetime");
    }
    for(string mode:{"hup","wrong-parent"}){
        StashSearchMenu p;interruption=mode;selected_index=2;p.tap();
        check(p.keys.empty()&&p.alive,"interrupted or stale nested parent rejected");
    }
    interruption="";
    for(string gestureKind:{"drag","orphan","right","reflow"}){
        StashSearchMenu p;int before=shows;
        for(string button:{"More","Up","Down","Cancel"})p.tap(button,gestureKind);
        check(shows==before&&p.keys.empty()&&p.commands.empty()&&p.alive,"guarded footer gesture");
    }
    StashSearchMenu p;
    p.tap("Up");p.tap("Down");
    check(p.commands==vector<int>{CMD_MENU_PAGE_UP,CMD_MENU_PAGE_DOWN},"paging commands");
    p.tap("Cancel");check(!p.alive&&p.touch_done&&p.commands.back()==CMD_MENU_EXIT,"stock Cancel");
    crawl_state.seen_hups=false;interruption="";
    StashSearchMenu empty;
    empty.items.clear();
    check(empty.calc_title().text.find("More to show hidden")!=string::npos,"empty list gives a way out");
    selected_index=1;empty.tap();
    check(empty.alive&&empty.menu_action==ACT_EXAMINE,"empty menu retains mode controls");
    for(int key:{111,112,113,114})
        check(empty.process_key(key),"empty keyboard paging keeps the menu open");
    empty.tap("Up");empty.tap("Down");
    check(empty.commands.empty(),"empty menu does not page absent rows");
    selected_index=3;empty.tap();
    check(shown.back()=="Show useless and duplicate results"&&!empty.alive
          &&empty.request_toggle_filter_useless,"reveal filtered results");
    StashSearchMenu visible;visible.filtered="show";visible.tap();
    check(shown.back()=="Hide useless and duplicate results"&&!visible.alive
          &&visible.request_toggle_filter_useless,"hide duplicates");
    StashSearchMenu emptyCancel;emptyCancel.items.clear();emptyCancel.tap("Cancel");
    check(!emptyCancel.alive&&emptyCancel.touch_done,"empty result list still has Cancel");
    for(string mode:{"hup","wrong-parent","closed"}){
        StashSearchMenu old;
        if(mode=="hup")crawl_state.seen_hups=true;
        if(mode=="wrong-parent")ui::current.reset();
        if(mode=="closed")old.alive=false;
        int n=shows;
        for(string label:{"More","Up","Down","Cancel"})old.tap(label);
        check(shows==n&&old.keys.empty()&&old.commands.empty(),"inactive result footer stays inert");
    }
    StashSearchMenu stashmenu;
    check(stashmenu.calc_title().text.find("Travel   Sort by distance   Filtered")!=string::npos,"active travel title");
    selected_index=1;stashmenu.tap();
    check(stashmenu.calc_title().text.find("Examine")!=string::npos,"active examine title");
    check(stashmenu.menu_action==ACT_EXAMINE&&stashmenu.example.enabled
          &&stashmenu.refresh==1,"examine recolours local result");
    stashmenu.tap();
    check(stashmenu.menu_action==ACT_EXECUTE&&!stashmenu.example.enabled
          &&stashmenu.refresh==2,"travel restores local result colour");
    selected_index=2;stashmenu.tap();
    check(stashmenu.request_toggle_sort_method&&!stashmenu.alive,"sort rebuilds list");
    ''' + select + r''';
    stashmenu.example.here=true;
    check(stashmenu.on_single_selection(stashmenu.example)&&!maps&&!travels,"local result cannot start travel");
    stashmenu.example.here=false;
    check(stashmenu.on_single_selection(stashmenu.example)&&maps==1&&!travels,"declining map keeps results");
    confirm=true;
    check(!stashmenu.on_single_selection(stashmenu.example)&&maps==2&&travels==1,"only confirmed destination starts travel");
    if(failures){fprintf(stderr,"%d failures in %d stash checks\n",failures,checks);return 1;}
    printf("PASS %d extracted stash result controls and More callbacks\n",checks);return 0;
}
'''
with tempfile.TemporaryDirectory(prefix="stash-results-") as tmp:
    src=Path(tmp)/"stash.cc";exe=Path(tmp)/"stash";src.write_text(program)
    build=subprocess.run(["clang++","-std=c++17","-DREVIVAL_IOS","-DUSE_TILE_LOCAL","-fsanitize=address","-I",str(root/"ios/tests"),str(src),"-o",str(exe)],text=True,capture_output=True)
    if build.returncode:raise SystemExit("extracted stash callbacks compile failed:\n"+build.stderr)
    run=subprocess.run([str(exe)],text=True,capture_output=True)
    if run.returncode:raise SystemExit(run.stderr or run.stdout or "stash callback simulation failed")
print(run.stdout,end="")
