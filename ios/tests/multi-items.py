#!/usr/bin/env python3
"""Drive the real pickup/drop entry points, category state and button handlers with a fake display."""
from pathlib import Path
import subprocess
import tempfile

game = Path(__file__).resolve().parents[2] / "crawl-ref/source"
src = (game / "invent.cc").read_text()
menu = (game / "menu.cc").read_text()
ui = (game / "ui.cc").read_text()
target = (game / "revival-touch-target.h").read_text()

# Host/source proof for tap selection: UIMenu emits CK_MOUSE_B1 on a valid
# press/release pair; Menu::get_command maps that to toggle-selected when the
# menu has MF_MULTISELECT, which process_command applies to the hovered row.
mouse_start = menu.index("bool UIMenu::on_event(const Event& ev)")
mouse_end = menu.index("void UIMenu::mark_buffers_dirty", mouse_start)
mouse = menu[mouse_start:mouse_end]
keymap_start = menu.index("command_type Menu::get_command(int keyin)")
keymap_end = menu.index("bool Menu::process_key", keymap_start)
keymap = menu[keymap_start:keymap_end]
toggle_start = menu.index("case CMD_MENU_TOGGLE_SELECTED:", menu.index("bool Menu::process_command("))
toggle = menu[toggle_start:menu.index("case CMD_MENU_SELECT_ALL:", toggle_start)]
assert "Event::Type::MouseDown" in mouse
assert "Event::Type::MouseUp" in mouse
assert "key = event.button() == MouseEvent::Button::Right || held" in mouse
assert "? CK_MOUSE_B2 : CK_MOUSE_B1" in mouse
assert "is_set(MF_MULTISELECT)" in keymap and "CMD_MENU_TOGGLE_SELECTED" in keymap
assert "select_item_index(last_hovered, MENU_SELECT_INVERT)" in toggle
assert "deliver_event(mouse_event)" in ui and "Event::Type::MouseDown" in ui

def block(s, start, end="\n}"):
    i = s.index(start)
    return s[i:s.index(end, i)+len(end)] + "\n"

def cases(first, after):
    i = menu.index("case "+first+":", menu.index("bool Menu::process_command("))
    return menu[i:menu.index("case "+after+":", i)]

desc = (game / "describe.cc").read_text()
items_src = (game / "items.cc").read_text()
controls = block(target, "struct revival_touch_target_state", "\n};")
controls += block(desc, "static int _bag_choose_amount(")
controls += block(desc, "int revival_choose_staged_amount(")
controls += block(src, "class TouchMarkedInvMenu", "\n};")
if "class TouchMultiInvMenu" in src:
    controls += block(src, "class TouchMultiInvMenu", "\n};")

program = Path(__file__).with_name("touch-display.h").read_text() + r'''
#include <set>
#define ASSERT(x) assert(x)
#define ARRAYSZ(a) (sizeof(a)/sizeof(a[0]))
enum {MF_NOSELECT=1, MF_MULTISELECT=2, MF_SINGLESELECT=4, MF_ALLOW_FILTER=8,
      MF_INIT_HOVER=16,MF_PAGED_INVENTORY=32,MF_ALLOW_FORMATTING=64,MF_ARROWS_SELECT=128,
      MF_USE_TWO_COLUMNS=256,MF_SELECT_QTY=512,MF_UNCANCEL=1024};
enum {OSEL_GEAR,OBJ_POTIONS,OBJ_SCROLLS,OSEL_EVOKABLE_ALL,OSEL_ANY,
      OSEL_MARKED_ITEMS,OSEL_QUIVER_ACTION,KMC_CONFIRM,MEL_ITEM};
enum {CMD_MENU_ACCEPT_SELECTION=100,CMD_MENU_EXIT,CMD_MENU_TOGGLE_SELECTED,
      CMD_MENU_LEFT,CMD_MENU_RIGHT,CMD_MENU_PAGE_UP,CMD_MENU_PAGE_DOWN};
enum {CK_MOUSE_B1=-100,CK_MOUSE_B2,CK_NO_KEY,MENU_SELECT_ALL=-2,MENU_SELECT_INVERT=-1};
using command_type=int;
enum class menu_type {pickup,drop,invlist,sel_one};
using text_pattern=int;
struct item_def {int link,quantity;};
item_def sword{4,1},stone{6,15},potion{11,3},scrolls{13,7};
struct {int last_fired=-1;item_def inv[1];} you;
struct {bool single_column_item_menus=false;vector<int> drop_filter;} Options;
struct SelItem {
    int slot,quantity;
    const item_def* item;
    SelItem(int s,int q,const item_def* i):slot(s),quantity(q),item(i){}
};
struct MenuEntry {
    int selected_qty=0,quantity=0,level=MEL_ITEM;
    bool on_select=false;
    virtual ~MenuEntry()=default;
    bool selected()const{return selected_qty>0;}
    void select(int);
};
''' + block(menu, "void MenuEntry::select(int qty)") + r'''
struct InvEntry:MenuEntry {
    const item_def* item;
    InvEntry(const item_def *i):item(i){quantity=i->quantity;}
};
vector<string> script;
int failures=0,total=0,pages=0,picked=0,open_amount=0;
bool controls_seen=false,script_ok=true;
string hint;
struct Menu {
    using selitem_tfn=void*;
    selitem_tfn f_selitem=nullptr;
    struct {shared_ptr<Box> vbox=make_shared<Box>(Widget::VERT);} m_ui;
    vector<MenuEntry*> items,sel;
    int flags=0,m_kmc=0,lastch=0,last_hovered=0,num=-1;
    bool alive=false;
    void clear(){for(auto p:items)delete p;items.clear();}
    virtual ~Menu(){clear();}
    void set_more(string s){hint=s;}
    void set_tag(string){}
    void set_flags(int f){flags=f;}
    int get_flags(){return flags;}
    bool is_set(int f)const{return (flags&f)==f;}
    int item_count(){return items.size();}
    void update_title(){}
    void update_more(){}
    void update_menu(bool=false){}
    void reset(){last_hovered=0;}
    void select_item_index(int i,int qty){items.at(i)->select(qty);}
    void select_index(int i,int qty){select_item_index(i,qty);}
    void get_selected(vector<MenuEntry*> *v)const{
        v->clear();
        for(auto p:items)if(p->selected())v->push_back(p);
    }
    void deselect_all(){for(auto e:items)e->selected_qty=0;sel.clear();}
    virtual bool process_command(int cmd){
        bool ret=true;
        switch(cmd){
''' + cases("CMD_MENU_ACCEPT_SELECTION","CMD_MENU_SELECT") + cases("CMD_MENU_EXIT","CMD_MENU_SELECT_ALL") + r'''
        case CMD_MENU_PAGE_UP:--pages;break;
        case CMD_MENU_PAGE_DOWN:++pages;break;
        default:abort();
        }
        return ret;
    }
    virtual int pre_process(int key){return key;}
    virtual bool process_key(int key){
        key=pre_process(key);
        if(key==CK_NO_KEY)return true;
        lastch=key;
        return process_command(key==CK_MOUSE_B1?CMD_MENU_TOGGLE_SELECTED:
                               key==CK_ENTER?CMD_MENU_ACCEPT_SELECTION:CMD_MENU_EXIT);
    }
    void show(bool=false){
        alive=true;
        auto& root=*m_ui.vbox;
        controls_seen=find_button(root,"Cancel") && m_kmc==KMC_CONFIRM;
        if(!is_set(MF_PAGED_INVENTORY)&&find_button(root,"Next tab"))script_ok=false;
        for(auto step:script){
            if(!alive){script_ok=false;break;}
            if(step=="HUP"){crawl_state.seen_hups=true;break;}
            if(step=="tap0"||step=="tap1"||step=="Return"||step=="Esc"){
                last_hovered=step=="tap1"?1:0;
                int key=step=="Return"?CK_ENTER:step=="Esc"?CK_ESCAPE:CK_MOUSE_B1;
                if(!process_key(key))alive=false;
            }
            else {
                auto k=step.find(':');
                string name=step.substr(0,k);
                if(!find_button(root,name)){script_ok=false;break;}
                gesture(root,name,k==string::npos?"tap":step.substr(k+1));
            }
        }
        if(alive&&!crawl_state.seen_hups)script_ok=false;
    }
};
using invtitle_annotator=string(*)(const Menu*,const string&);
string slot_description(){return "2/52 gear slots";}
struct InvMenu:Menu {
    int cur_osel=0;
    vector<SelItem> offscreen_sel[4];
    menu_type type=menu_type::invlist;
    const vector<SelItem>* pre_select=nullptr;
    InvMenu(int f=MF_MULTISELECT){flags=f;}
    void set_preselect(const vector<SelItem>* v){pre_select=v;}
    void set_title_annotator(invtitle_annotator){}
    void set_select_filter(vector<int>&){}
    void set_type(menu_type t){type=t;}
    void set_title(string){}
    void hover_item(const item_def*){}
    void load_items(vector<const item_def*> entries){
        for(auto p:entries){
            auto e=new InvEntry(p);
            if(pre_select)for(auto v:*pre_select)if(v.item==p)e->select(v.quantity);
            items.push_back(e);
        }
    }
    void load_inv_items(int category,int=-1){
        if(category==0)load_items({&sword,&stone});
        if(category==1)load_items({&potion});
        if(category==2)load_items({&scrolls});
    }
    vector<SelItem> get_selitems(bool=false)const;
    void set_page(int);
    void cycle_page(int);
    bool process_command(int)override;
    int getkey()const{return lastch;}
};
''' + block(src, "vector<SelItem> InvMenu::get_selitems(") + block(src, "bool InvMenu::process_command(") + r'''
const static int modes[]={0,1,2,3};
''' + block(src, "void InvMenu::set_page(") + block(src, "void InvMenu::cycle_page(") + r'''
namespace ui {
void run_layout(shared_ptr<Popup> root,bool& done){
    ++open_amount;
    assert(picked>=0 && !find_button(*root,"Confirm drop") && !find_button(*root,"Confirm pick up"));
    for(int i=1;i<picked;++i)gesture(*root,"+1");
    gesture(*root,"Set amount","drag");
    assert(!done);
    gesture(*root,picked?"Set amount":"Cancel");
    assert(done);
}
}
''' + controls + block(src, "vector<SelItem> select_items(") + block(src, "static int _invent_select(") + block(src, "static string _drop_menu_titlefn(") + block(src, "vector<SelItem> prompt_drop_items(") + r'''
using Counts=map<int,int>;
void run(string label,bool drop,vector<string> steps,Counts want,int amount=-1,int turns=0){
    ++total;script=steps;script_ok=true;pages=open_amount=0;picked=amount;
    crawl_state.seen_hups=false;
    vector<SelItem> result=drop?prompt_drop_items({}):
        select_items({&sword,&stone},"Pick up what?",false,menu_type::pickup);
    Counts got;
    for(auto x:result){assert(!got.count(x.slot));got[x.slot]=x.quantity;}
    if(!script_ok||got!=want||!controls_seen||pages!=turns||open_amount!=(amount>=0)){
        fprintf(stderr,"FAIL %s (controls=%d, actions=%d, stacks=%zu)\n",
                label.c_str(),controls_seen,script_ok,got.size());
        ++failures;
    }
}
vector<SelItem> items_for_multidrop;
enum {OPER_DROP,MSG_OK,MSG_NOTHING_CARRIED};
Counts warnings,transfers;
int declined=-1,delays=0;
void canned_msg(int){}
int inv_count(){return 4;}
void _maybe_disable_autopickup_for_dropped_items(const vector<SelItem>&){}
bool _drop_item_order(const SelItem& a,const SelItem& b){return a.slot<b.slot;}
bool check_warning_inscriptions(const item_def& i,int op){
    assert(op==OPER_DROP);
    warnings[i.link]=i.quantity;
    return i.link!=declined;
}
void drop_item(int slot,int count){transfers[slot]=count;}
struct MultidropDelay {};
template<class T> void start_delay(size_t n,const vector<SelItem>& items){
    assert(n==items.size()&&n>1);
    ++delays;
    for(auto s:items)transfers[s.slot]=s.quantity;
}
''' + block(items_src, "static void _multidrop(vector<SelItem> tmp_items)\n{") + block(items_src, "void drop()\n{") + r'''
void warn_test(vector<string> steps,int refuse,Counts expected,Counts moved,int want_delays){
    ++total;script=steps;script_ok=true;picked=4;delays=0;declined=refuse;
    crawl_state.seen_hups=false;
    warnings.clear();transfers.clear();items_for_multidrop.clear();
    drop();
    if(!script_ok || warnings!=expected || transfers!=moved || delays!=want_delays
       || stone.quantity!=15 || potion.quantity!=3){
        fprintf(stderr,"FAIL drop warnings, selected quantities or delay dispatch\n");
        ++failures;
    }
}
int main(){
    run("pick two",false,{"tap0","tap1","Pick up"},{{4,1},{6,15}});
    run("toggle one off",false,{"tap0","tap1","tap0","Pick up"},{{6,15}});
    run("cancel",false,{"tap1","Cancel"},{});
    run("page",false,{"tap1","Down","Up","Down","Pick up"},{{6,15}},-1,1);
    run("guarded drop",true,{"tap0","Drop:drag","Drop:orphan","Drop:reflow","Cancel"},{});
    run("prior tab",true,{"Prev tab","tap0","Drop"},{{13,7}});
    run("partial pickup",false,{"Part","tap1","Pick up"},{{6,5}},5);
    run("cancel amount",false,{"tap1","Part","tap1","Pick up"},{{6,15}},0);
    run("cancel after partial",false,{"Part","tap1","Cancel"},{},3);
    run("interrupted pickup",false,{"tap1","HUP"},{});
    run("guard release",false,{"tap0","Pick up:orphan","Pick up:drag","Pick up:reflow","Cancel"},{});
    run("drop two",true,{"tap0","tap1","Drop"},{{4,1},{6,15}});
    run("other category",true,{"tap0","Next tab","tap0","Drop"},{{4,1},{11,3}});
    run("offscreen only",true,{"tap1","Next tab","Drop"},{{6,15}});
    run("offscreen cancel",true,{"tap0","Next tab","tap0","Cancel"},{});
    run("offscreen interruption",true,{"tap0","Next tab","tap0","HUP"},{});
    run("partial survives paging",true,{"Part","tap1","Next tab","tap0","Next tab","Next tab","Drop"},{{6,4},{11,3}},4);
    run("revisit deselect",true,{"tap0","Next tab","tap0","Next tab","Next tab","tap0","Drop"},{{11,3}});
    run("hardware Return",true,{"tap1","Return"},{{6,15}});
    run("hardware Escape",false,{"tap0","Esc"},{});
    run("empty pickup stays open",false,{"Pick up","tap0","Pick up"},{{4,1}});
    run("Part toggles off",false,{"Part","Part","tap1","Pick up"},{{6,15}});
    run("Part skips singleton",false,{"Part","tap0","tap1","Pick up"},{{6,2}},2);
    run("empty drop closes",true,{"Drop"},{});
    warn_test({"Part","tap1","Next tab","tap0","Drop"},6,{{6,4},{11,3}},{{11,3}},0);
    warn_test({"Part","tap1","Next tab","tap0","Drop"},-1,{{6,4},{11,3}},{{6,4},{11,3}},1);
    warn_test({"Part","tap1","Drop"},6,{{6,4}},{},0);
    warn_test({"Part","tap1","Next tab","tap0","Cancel"},-1,{},{},0);
    warn_test({"Part","tap1","Next tab","HUP"},-1,{},{},0);
    printf("%d/%d passed\n",total-failures,total);
    return failures!=0;
}
'''
with tempfile.TemporaryDirectory(prefix="multi-items-") as tmp:
    source = Path(tmp) / "multi.cpp"
    source.write_text(program)
    exe = source.with_suffix("")
    subprocess.run(["clang++", "-std=c++14", "-DREVIVAL_IOS", "-DUSE_TILE_LOCAL",
                    str(source), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True, timeout=10)
