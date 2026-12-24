#!/usr/bin/env python3
"""Run the iOS quiver footer and submenu with a simulated display and stock key recorder."""
from pathlib import Path
import subprocess
import tempfile

tests = Path(__file__).resolve().parent
game = tests.parents[1] / "crawl-ref" / "source"
source = (game / "quiver.cc").read_text()
menu = source[source.index("class ActionSelectMenu : public Menu"):
              source.index("ActionSelectMenu::Focus ActionSelectMenu::focus_mode")]
assert "init_touch_controls();" in menu.split("action_cycler &cur_quiver;")[0]
assert "return !(any_spells || any_abilities || any_items);" in menu
assert '#include "revival-touch-target.h"' in source
footer = menu[menu.index("void init_touch_controls()"):]
footer = footer[:footer.index("#endif")]
helper = (game / "revival-touch-target.h").read_text()
helper = helper[helper.index("struct revival_touch_target_state"):helper.rindex("#endif\n#endif")]

program = r'''
#include "touch-display.h"
#include <utility>
namespace ui {
shared_ptr<Widget> current;
shared_ptr<Widget> top_layout() { return current; }
}
enum { MF_SINGLESELECT=1, MF_ARROWS_SELECT=2, KMC_CONFIRM=3, MEL_ITEM=4,
       CMD_MENU_CYCLE_MODE, CMD_MENU_PAGE_UP, CMD_MENU_PAGE_DOWN, CMD_MENU_EXIT };
struct MenuEntry {
    string label; int key;
    MenuEntry(string label, int level, int count, int key) : label(label), key(key)
    { assert(level==MEL_ITEM && count==1); }
};
static int selected_index=-1, shows, checks;
static string interrupt;
static vector<string> displayed;
static MenuEntry foreign("Foreign",MEL_ITEM,1,'*');
struct Menu {
    vector<MenuEntry*> entries;
    int hovered=-1;
    Menu(int flags,const char*,int context) {
        assert(flags==(MF_SINGLESELECT|MF_ARROWS_SELECT) && context==KMC_CONFIRM);
    }
    ~Menu(){for(auto row:entries)delete row;}
    void set_more(string) {}
    void add_entry(MenuEntry *e){entries.push_back(e);}
    void set_hovered(int i){hovered=i;}
    vector<MenuEntry*> show(){
        ++shows;
        assert(hovered==0);
        displayed.clear();
        for(auto row:entries)displayed.push_back(row->label);
        if(interrupt=="hup")crawl_state.seen_hups=true;
        if(interrupt=="pop")ui::current.reset();
        if(interrupt=="swap")ui::current=make_shared<Widget>();
        if(interrupt=="foreign")return {&foreign};
        if(interrupt=="null")return {nullptr};
        if(interrupt=="multi")return {entries.at(0),entries.at(1)};
        if(selected_index<0)return {};
        return {entries.at(selected_index)};
    }
};
''' + helper + r'''
struct ActionSelectMenu {
    bool any_items,any_spells,any_abilities,allow_empty;
    bool alive=true,touch_done=false,process_result=true;
    int m_kmc=0;
    struct {
        shared_ptr<Box> vbox=make_shared<Box>(Widget::VERT);
        shared_ptr<Popup> popup=make_shared<Popup>(vbox);
    } m_ui;
    shared_ptr<revival_touch_target_state> touch_controls;
    vector<int> dispatched,commands;
    bool process_key(int key){dispatched.push_back(key);return process_result;}
    bool process_command(int cmd){commands.push_back(cmd);return cmd!=CMD_MENU_EXIT;}
    ActionSelectMenu(int mask):any_items(mask&1),any_spells(mask&2),
        any_abilities(mask&4),allow_empty(mask&8) {
        ui::current=m_ui.popup;
        interrupt="";
        crawl_state.seen_hups=false;
        init_touch_controls();
        assert(m_kmc==KMC_CONFIRM);
    }
    void tap(string label="More",string kind="tap"){gesture(*m_ui.vbox,label,kind);}
''' + footer + r'''
};
static int failures;
static void check(bool ok,const char *s) {
    ++checks;
    if(!ok){++failures;fprintf(stderr,"FAIL %s\n",s);}
}
int main(){
    for(int mask=0;mask<16;++mask){
        vector<string> labels={"Back"};
        vector<int> keys={0};
        if(mask&1){labels.push_back("Inventory");keys.push_back('*');}
        if(mask&2){labels.push_back("All spells");keys.push_back('&');}
        if(mask&4){labels.push_back("All abilities");keys.push_back('^');}
        if(mask&8){labels.push_back("Clear quiver");keys.push_back('-');}
        for(int i=-1;i<(int)keys.size();++i)for(bool stay:{false,true}){
            ActionSelectMenu p(mask);
            selected_index=i;
            p.process_result=stay;
            p.tap();
            check(displayed==labels,"only available entries, Back first");
            check(p.dispatched==(i>0?vector<int>{keys[i]}:vector<int>{}),"exact key or no action");
            check(p.alive==(i<=0||stay)&&p.touch_done==!p.alive,"stock exit or return to menu");
            if(!p.alive){
                int old=shows;p.tap();p.tap("Down");
                check(shows==old&&p.commands.empty(),"closed footer stays inert");
            }
        }
    }
    for(string mode:{"hup","pop","swap","foreign","multi","null"}){
        ActionSelectMenu p(2);
        interrupt=mode;
        selected_index=1;
        p.tap();
        check(p.dispatched.empty()&&p.alive,"stale, invalid or interrupted nested choice");
    }
    for(string mode:{"drag","orphan","right","reflow"}){
        ActionSelectMenu p(15);
        int old=shows;
        for(string label:{"More","Focus","Up","Down","Cancel"})p.tap(label,mode);
        check(p.dispatched.empty()&&p.commands.empty()&&shows==old&&p.alive,"guarded footer");
    }
    for(string mode:{"hup","swap","closed"}){
        ActionSelectMenu p(15);
        if(mode=="hup")crawl_state.seen_hups=true;
        if(mode=="swap")ui::current=make_shared<Widget>();
        if(mode=="closed")p.alive=false;
        int old=shows;
        for(string label:{"More","Focus","Up","Down","Cancel"})p.tap(label);
        check(shows==old&&p.commands.empty()&&p.dispatched.empty(),"inactive parent");
    }
    // The footer remains independent of the regular action rows. The
    // display double intentionally supplies no such rows.
    for(int mask:{1,2,4,7}){
        ActionSelectMenu pick(mask);
        selected_index=0;
        pick.tap();
        pick.tap("Focus");
        check(pick.dispatched.empty()&&pick.alive
              &&pick.commands==vector<int>{CMD_MENU_CYCLE_MODE},"Back then Focus");
        selected_index=1;
        pick.tap();
        const int key=(mask&1)?'*':(mask&2)?'&':'^';
        check(pick.dispatched==vector<int>{key}&&pick.alive
              &&find(displayed.begin(),displayed.end(),"Clear quiver")==displayed.end(),
              "no clear in targeting, cancelled child keeps picker open");
        pick.process_result=false;
        pick.tap();
        check(!pick.alive&&pick.touch_done&&pick.dispatched==vector<int>{key,key},
              "reopen after cancelled child and finish once");
    }
    ActionSelectMenu p(7);
    for(string label:{"Focus","Up","Down","Cancel"})p.tap(label);
    check(p.commands==vector<int>{CMD_MENU_CYCLE_MODE,CMD_MENU_PAGE_UP,
          CMD_MENU_PAGE_DOWN,CMD_MENU_EXIT}&&!p.alive&&p.touch_done,"focus, paging, exit");
    if(failures)return 1;
    printf("PASS %d quiver footer, action availability, nested selection and cancellation checks\n",checks);
}
'''
with tempfile.TemporaryDirectory(prefix="quiver-touch-") as tmp:
    src = Path(tmp) / "quiver.cc"
    exe = Path(tmp) / "quiver"
    src.write_text(program)
    subprocess.run(["clang++", "-std=c++17", "-I", str(tests), str(src),
                    "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
