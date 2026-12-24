#!/usr/bin/env python3
"""Run the real replacement chooser with a disposable inventory and controlled menu replies."""
from pathlib import Path
import subprocess
import tempfile

game = Path(__file__).resolve().parents[2] / "crawl-ref/source"
src = (game / "item-use.cc").read_text()
start = src.index("static char _item_swap_keys[]")
code = src[start:src.index("static bool _is_slow_equip(", start)]
inv = (game / "invent.cc").read_text()
header = (game / "revival-touch-target.h").read_text()
def block(s, marker):
    i = s.index(marker)
    return s[i:s.index("\n};", i)+3]

buttons = block(header, "struct revival_touch_target_state")
menu = block(inv, "class TouchMarkedInvMenu")
program = Path(__file__).with_name("touch-display.h").read_text() + r'''
#include <cassert>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
using namespace std;
enum {OBJ_JEWELLERY=1,OBJ_WEAPONS,ISFLAG_MARKED_FOR_MENU=8,OSEL_MARKED_ITEMS,OPER_UNEQUIP,
      MSG_OK,MSGCH_PROMPT,DESC_INVENTORY};
namespace invprompt_flag {enum {no_warning=1,hide_known=2};}
enum class menu_type {invlist};
struct item_def {
    int link,sub_type;
    char slot;
    int flags=32,base_type=OBJ_JEWELLERY,plus=0,brand=0;
    string inscription="";
    bool cursed()const{return false;}
    string name(int)const{return "test ring";}
};
bool is_artefact(const item_def&){return false;}
struct {bool jewellery_prompt=false;} Options;
namespace ui {bool layout=false;bool has_layout(){return layout;}}

void clear_messages(){} void flush_prev_message(){} void canned_msg(int){}
void mprf(int,const char*,...){} void mprf_nocap(const char*,...){}
int keys,menus,reply,failures,total;
item_def a{3,1,'d'},b{8,2,'i'},c{11,3,'l'},d{24,4,'y'};
vector<item_def*> inventory{&a,&b,&c,&d};
int expected_mask=0;
int getchm(){
    ++keys;
#ifdef REVIVAL_IOS
    return CK_ESCAPE; // with the keyboard closed, no slot letter is supplied
#else
    return reply<0?CK_ESCAPE:reply;
#endif
}
bool key_is_escape(int key){return key==CK_ESCAPE;}
int prompt_invent_item(const char*,menu_type t,int sel,int op,int flags){
    ++menus;
    assert(t==menu_type::invlist && sel==OSEL_MARKED_ITEMS && op==OPER_UNEQUIP);
    assert(flags==(invprompt_flag::no_warning|invprompt_flag::hide_known));
    int marked=0;
    for(auto p:inventory)if(p->flags&ISFLAG_MARKED_FOR_MENU)marked|=1<<p->link;
    assert(marked==expected_mask);
    return reply;
}
enum {KMC_CONFIRM=100,CMD_MENU_EXIT,CMD_MENU_PAGE_UP,CMD_MENU_PAGE_DOWN};
struct InvMenu {
    bool alive=true;
    int m_kmc=0,page=1,exits=0;
    struct {shared_ptr<Box> vbox=make_shared<Box>(Widget::VERT);} m_ui;
    bool process_command(int cmd) {
        if(cmd==CMD_MENU_EXIT){++exits;return false;}
        if(cmd==CMD_MENU_PAGE_UP)--page;
        if(cmd==CMD_MENU_PAGE_DOWN)++page;
        return true;
    }
};
''' + buttons + '\n' + menu + '\n' + code + r'''
void run(const char *label,vector<item_def*> candidates,int choice,item_def *want,bool prompt=true){
    keys=menus=0;
    ++total;
    expected_mask=0;
    for(auto p:candidates)if(!p->inscription.size())expected_mask|=1<<p->link;
    reply=choice;
#ifdef REVIVAL_IOS
    bool needs_keys=false;
#else
    bool needs_keys=prompt&&!ui::layout&&candidates.size()<=3;
    if(needs_keys && choice>=0)reply=want?want->slot:CK_ESCAPE;
#endif
    item_def *result=_choose_item_to_remove(candidates);
    bool ok=result==want && keys==int(needs_keys) && menus==int(prompt&&!needs_keys);
    for(auto p:inventory)ok &= p->flags==32;
    if(!ok){++failures;fprintf(stderr,"FAIL %s (keys=%d menus=%d)\n",label,keys,menus);}
}
int main(){
    run("first",{&a,&b},3,&a);
    run("second",{&a,&b},8,&b);
    run("cancel",{&a,&b},-1,nullptr);
    run("outside candidate set",{&a,&b},11,nullptr);
    run("three choices",{&a,&b,&c},11,&c);
    run("large menu",{&a,&b,&c,&d},24,&d);
    ui::layout=true;
    run("already in a menu",{&a,&b},8,&b);
    ui::layout=false;
    b.sub_type=a.sub_type;
    run("identical",{&a,&b},-1,&a,false);
    Options.jewellery_prompt=true;
    run("force identical choice",{&a,&b},8,&b);
    Options.jewellery_prompt=false;
    b.sub_type=2;
    a.inscription="=R";
    run("only one removable",{&a,&b},-1,&b,false);
    run("protected ring filtered",{&a,&b,&c},11,&c);
    a.inscription="";
    a.base_type=b.base_type=OBJ_WEAPONS;
    run("two weapons",{&a,&b},8,&b);
#ifdef REVIVAL_IOS
    TouchMarkedInvMenu m;
    m.add_touch_controls();
    auto& root=*m.m_ui.vbox;
    assert(m.m_kmc==KMC_CONFIRM);
    for(auto k:{"orphan","drag","reflow","right"})gesture(root,"Cancel",k);
    assert(m.alive&&m.exits==0);
    gesture(root,"Down");assert(m.page==2&&m.alive);
    gesture(root,"Up");assert(m.page==1&&m.alive);
    gesture(root,"Cancel");assert(!m.alive&&m.exits==1);
    gesture(root,"Cancel");assert(m.exits==1);
    puts("PASS guarded equipment footer cancellation and paging");
#endif
    printf("%d/%d passed\n",total-failures,total);
    return failures!=0;
}
'''
with tempfile.TemporaryDirectory(prefix="replacement-test-") as tmp:
    source = Path(tmp) / "swap.cpp"
    source.write_text(program)
    for label, flags in (("ordinary", []), ("ios", ["-DREVIVAL_IOS", "-DUSE_TILE_LOCAL"])):
        exe = Path(tmp) / label
        subprocess.run(["clang++", "-std=c++14", *flags, str(source), "-o", str(exe)],
                       check=True)
        print(label, flush=True)
        subprocess.run([str(exe)], check=True, timeout=10)
