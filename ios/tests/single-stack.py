#!/usr/bin/env python3
"""Drive single-stack commands and the real amount popup against disposable item doubles."""
from pathlib import Path
import subprocess
import tempfile

game = Path(__file__).resolve().parents[2] / "crawl-ref/source"

def extract(filename, start, end="\n}"):
    text = (game / filename).read_text()
    a = text.index(start)
    return text[a:text.index(end, a)+len(end)] + "\n"

controls = extract("revival-touch-target.h", "struct revival_touch_target_state", "\n};")
amount = extract("describe.cc", "static int _bag_choose_amount(")
same = extract("describe.cc", "static bool _bag_same_stack_except_flags(")
same += extract("describe.cc", "static bool _bag_same_stack(")
if "int revival_choose_item_amount(" in (game / "describe.cc").read_text():
    same += extract("describe.cc", "int revival_choose_item_amount(")
commands = extract("items.cc", "bool pickup_single_item(")
commands += extract("item-use.cc", "void tile_item_pickup(")
commands += extract("item-use.cc", "void tile_item_drop(")
program = Path(__file__).with_name("touch-display.h").read_text() + r'''
#define ASSERT(x) assert(x)
using iflags_t=int;
enum {NON_ITEM=-1,OBJ_GOLD=1,OBJ_MISSILES=2,ISFLAG_DROPPED=4,ISFLAG_THROWN=8,
      DESC_THE,DESC_A,MSG_OK,OPER_DROP,HINT_FULL_INVENTORY};
struct item_def {
    int base_type=OBJ_MISSILES,sub_type=1,quantity=12,flags=ISFLAG_THROWN;
    int pos=1,link=0,slot=0,rnd=5;
    bool stationary=false;
    string inscription;
    bool defined()const{return quantity>0;}
    string name(int,bool=false,bool=false,bool=false)const{return "test darts";}
};
struct {item_def item[1];} env;
struct {item_def inv[1];bool turn_is_over=false;} you;
bool items_similar(const item_def&a,const item_def&b){return a.base_type==b.base_type;}
bool item_is_stationary(const item_def& i){return i.stationary;}
int number,dialogs,reads,questions,warnings,moved,dropped,failures,total;
bool safe,approve,full,replace_stack,interrupt;
void reset(){
    env.item[0]=item_def{};you.inv[0]=item_def{};you.turn_is_over=false;
    number=3;dialogs=reads=questions=warnings=moved=dropped=0;
    safe=approve=true;full=replace_stack=interrupt=crawl_state.seen_hups=false;
}
// The gear section can be full while consumable slots remain empty.
enum {MAX_GEAR=52, ENDOFPACK=127};
int inv_count(){return full?MAX_GEAR:0;}
void mpr(string){} void canned_msg(int){} void learned_something_new(int){}
bool i_feel_safe(){return safe;}
bool yesno(const char* text,bool,int def){
    assert(string(text).find("gold")!=string::npos&&def=='n');++questions;return approve;
}
bool check_warning_inscriptions(const item_def&,int op){assert(op==OPER_DROP);++warnings;return approve;}
int prompt_for_quantity(const char*){++reads;return number;}
int prompt_for_int(const char*,bool){++reads;return number;}
void clear_item_pickup_flags(item_def& i){i.flags&=~(ISFLAG_THROWN|ISFLAG_DROPPED);}
bool move_item_to_inv(int idx,int qty){
    assert(idx==0&&qty>=1&&qty<=env.item[0].quantity);
    if(full)return false;
    env.item[0].quantity-=qty;moved+=qty;you.turn_is_over=true;return true;
}
bool drop_item(int idx,int qty){
    assert(idx==0&&qty>=1&&qty<=you.inv[0].quantity);
    you.inv[0].quantity-=qty;dropped+=qty;you.turn_is_over=true;return true;
}
namespace ui {
void run_layout(shared_ptr<Popup> popup,bool& done){
    ++dialogs;
    auto& root=*popup;
    assert(root.children.at(0)->children.at(0)->label.find("test darts")!=string::npos);
    bool pickup=find_button(root,"Confirm pick up");
    assert(pickup||find_button(root,"Confirm drop"));
    const string action=pickup?"Confirm pick up":"Confirm drop";
    gesture(root,action,"orphan");
    gesture(root,action,"drag");
    assert(!done);
    if(number==12)gesture(root,"All");
    else for(int i=1;i<number;++i)gesture(root,"+1");
    if(replace_stack)++(pickup?env.item[0]:you.inv[0]).rnd;
    gesture(root,number? action:"Cancel");
    assert(done);
    if(interrupt)crawl_state.seen_hups=true;
}
}
''' + controls + amount + same + commands + r'''
void check(bool ok,string label,int pickers=0){
    ++total;
#ifdef REVIVAL_IOS
    ok=ok && dialogs==pickers && !reads;
#else
    ok=ok && reads==pickers && !dialogs;
#endif
    if(!ok){fprintf(stderr,"FAIL %s (dialogs=%d reads=%d)\n",label.c_str(),dialogs,reads);++failures;}
}
int main(){
    reset();
    check(pickup_single_item(0,0)&&moved==3&&env.item[0].quantity==9
          &&env.item[0].flags==ISFLAG_DROPPED&&you.turn_is_over,"partial pickup remainder",1);
    reset();number=0;
    check(!pickup_single_item(0,0)&&!moved&&!you.turn_is_over&&env.item[0].flags==ISFLAG_THROWN,
          "cancel pickup",1);
    reset();number=12;
    check(pickup_single_item(0,0)&&moved==12,"take all",1);
    reset();env.item[0].stationary=true;
    check(!pickup_single_item(0,0)&&!moved&&!you.turn_is_over,"stationary");
    reset();env.item[0].base_type=OBJ_GOLD;safe=approve=false;
    check(!pickup_single_item(0,0)&&questions==1&&!you.turn_is_over&&!moved,"unsafe gold No");
    reset();env.item[0].base_type=OBJ_GOLD;safe=false;
    check(pickup_single_item(0,0)&&questions==1&&moved==12,"unsafe gold Yes");
    reset();tile_item_pickup(0,true);check(moved==3&&env.item[0].flags==ISFLAG_THROWN,"floor partial",1);
    reset();tile_item_drop(0,true);check(warnings==1&&dropped==3,"drop partial",1);
    reset();approve=false;tile_item_drop(0,true);
    check(warnings==1&&!dropped&&!you.turn_is_over,"warning declined");
    reset();number=0;tile_item_drop(0,true);
    check(warnings==1&&!dropped&&!you.turn_is_over,"drop cancel",1);
    reset();tile_item_pickup(0,false);check(moved==12,"ordinary whole stack");
    reset();tile_item_drop(0,false);check(dropped==12&&warnings==1,"ordinary drop");
    reset();env.item[0].quantity=1;tile_item_pickup(0,true);check(moved==1,"singleton");
#ifdef REVIVAL_IOS
    reset();interrupt=true;tile_item_drop(0,true);check(!dropped&&!you.turn_is_over,"late hangup",1);
    reset();replace_stack=true;tile_item_drop(0,true);check(!dropped,"replaced inventory slot",1);
    reset();replace_stack=true;tile_item_pickup(0,true);check(!moved,"replaced ground slot",1);
    reset();replace_stack=true;check(!pickup_single_item(0,0)&&!moved,"replaced direct slot",1);
    reset();full=true;
    check(!pickup_single_item(0,0)&&!moved&&!you.turn_is_over&&env.item[0].quantity==12
          &&env.item[0].flags==ISFLAG_THROWN,"full pack retains original flags",1);
#endif
    printf("%d/%d passed\n",total-failures,total);
    return failures!=0;
}
'''
with tempfile.TemporaryDirectory(prefix="single-stack-") as tmp:
    source = Path(tmp) / "stack.cpp"
    source.write_text(program)
    for label, flags in (("ordinary", []), ("ios", ["-DREVIVAL_IOS", "-DUSE_TILE_LOCAL"])):
        exe = Path(tmp) / label
        subprocess.run(["clang++", "-std=c++14", *flags, str(source), "-o", str(exe)],
                       check=True)
        print(label, flush=True)
        subprocess.run([str(exe)], check=True, timeout=10)
