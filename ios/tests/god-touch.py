#!/usr/bin/env python3
"""Host regression for production god description and join handlers."""
from pathlib import Path
import os
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SRC = (ROOT / "crawl-ref/source/describe-god.cc").read_text()

def extract(marker):
    start = SRC.index(marker)
    brace = SRC.index("{", start)
    depth = 0
    for i in range(brace, len(SRC)):
        if SRC[i] == "{": depth += 1
        elif SRC[i] == "}":
            depth -= 1
            if not depth: return SRC[start:i + 1]
    raise AssertionError("unterminated " + marker)

partial = extract('static void build_partial_god_ui(')
fee = extract('static const string _god_service_fee_description(')
ordinary = extract('void describe_god(god_type which_god)')
joining = extract('bool describe_god_with_join(god_type which_god)')
helper = extract('static void _god_touch_controls(') if 'static void _god_touch_controls(' in SRC else ''
SRC = (ROOT / 'crawl-ref/source/revival-touch-target.h').read_text()
touch = extract('struct revival_touch_target_state') + ';'
SRC = (ROOT / 'crawl-ref/source/religion.cc').read_text()
pitch = extract('void god_pitch(god_type which_god)')
program = r'''#include <algorithm>
#include <functional>
#include <iostream>
#include <memory>
#include <string>
#include <vector>
#include <cstdio>
#include <stdexcept>
using namespace std;
#define USE_TILE_LOCAL 1
#define REVIVAL_IOS 1
enum {CK_ENTER=13,CK_ESCAPE=27,CK_PGUP=201,CK_PGDN=202,CK_MOUSE_CLICK=203,
      MIN_COLS=80,MSGCH_PROMPT=1,MSGCH_GOD,MSG_OK=0,CYAN=3,BROWN=4,LIGHTRED=5};
enum god_type {GOD_NO_GOD=0,GOD_OLD,GOD_GOZAG,GOD_BEOGH,DNGN_ALTAR_BEOGH};
struct wm_keyboard_event {struct {int sym;} keysym;};
struct Event {enum class Type {KeyDown};};
struct KeyEvent:Event {
    int k;
    explicit KeyEvent(int v):k(v){}
    KeyEvent(Type, const wm_keyboard_event& e):k(e.keysym.sym){}
    int key() const {return k;}
};
struct formatted_string {
    string s;
    formatted_string(string v="",int=0):s(v){}
    int width()const{return int(s.size());}
    bool empty()const{return s.empty();}
    formatted_string trim()const{return *this;}
    void cprintf(const char* text,...){s+=text;}
    void textcolour(int){}
    static formatted_string parse_string(string x){return x;}
    formatted_string& operator+=(const string& x){s+=x;return *this;}
    formatted_string& operator+=(const formatted_string& x){s+=x.s;return *this;}
};
struct Font {int char_height(){return 18;} int char_width(){return 9;}};
struct {Font f;Font* get_crt_font(){return &f;}} tiles;
namespace ui {
struct Region {
    int width=100,height=44;
    bool operator==(const Region& o)const{return width==o.width && height==o.height;}
    bool contains_point(int x,int y)const{return x>=0&&x<width&&y>=0&&y<height;}
};
struct MouseEvent {
    enum class Button {Left,Right};
    Button b=Button::Left;
    Button button()const{return b;}
    int x()const{return 1;} int y()const{return 1;}
};
struct Widget {
    enum {CENTER,HORZ,VERT,STRETCH};
    vector<shared_ptr<Widget>> kids;
    Region bounds,minimum{0,0},maximum;
    bool expand_h=false;
    virtual ~Widget()=default;
    virtual bool on_event(const KeyEvent&){return false;}
    void set_margin_for_sdl(int,int,int=0,int=0){}
    void set_margin_for_crt(int,int){}
    void add_child(shared_ptr<Widget> w){kids.push_back(w);}
    void set_child(shared_ptr<Widget> w){add_child(w);}
    shared_ptr<Widget> get_child(){return kids.at(0);}
    Region& min_size(){return minimum;}
    Region& max_size(){return maximum;}
    Region get_region(){return bounds;}
};
struct Text:Widget {
    string s;
    function<bool(const MouseEvent&)> down,up,leave;
    explicit Text(formatted_string f={}):s(f.s){}
    formatted_string get_text(){return formatted_string(s);}
    void set_text(formatted_string f){s=f.s;}
    void set_wrap_text(bool){}
    void on_mousedown_event(decltype(down) f){down=f;}
    void on_mouseup_event(decltype(up) f){up=f;}
    void on_mouseleave_event(decltype(leave) f){leave=f;}
};
struct Box:Widget {
    explicit Box(int){}
    void set_cross_alignment(int){}
    void set_main_alignment(int){}
};
struct Popup:Widget {
    function<bool(const KeyEvent&)> key;
    Popup(shared_ptr<Widget> w){set_child(w);}
    void on_keydown_event(decltype(key) f){key=f;}
    bool on_event(const KeyEvent& e)override{return key(e);}
};
struct Switcher:Widget {
    int at=0;
    int& current(){return at;}
    int num_children(){return int(kids.size());}
    auto current_widget(){return kids.at(at);}
    auto begin(){return kids.begin();}
    auto end(){return kids.end();}
};
struct Scroller:Widget {
    int page=0;
    bool on_event(const KeyEvent& e)override{
        if(e.key()==CK_PGUP || e.key()==CK_PGDN){
            page+=e.key()==CK_PGUP?-1:1;
            return true;
        }
        return false;
    }
};
inline bool key_exits_popup(int k,bool){return k==CK_ESCAPE;}
void run_layout(shared_ptr<Popup> p,bool &done);
}
using namespace ui;
struct You {
    god_type religion=GOD_NO_GOD;
    int gold=1000,penance[5]={};
    bool turn_is_over=true;
    int pos(){return 0;}
} you;
struct {int grid(int){return 0;}} env;
struct Form {string player_prayer_action(){return "pray";}};
Form* get_form(){static Form f;return &f;}
int amount=300,joins=0,layouts=0;
bool extra=true,reject=false;
struct {bool seen_hups=false;} crawl_state;
int gozag_service_fee(){return amount;}
const char* random_choose(const char *a,const char*){return a;}
string god_name(god_type g,bool=false){return g==GOD_OLD?"Zin":"Gozag";}
bool you_worship(god_type g){return you.religion==g;}
void canned_msg(int){} void mpr(const char*){} void mprf(const char*,...){} void mprf(int,const char*,...){}
void redraw_screen(){} void update_screen(){}
bool is_good_god(god_type){return false;}
void simple_god_message(const char*,bool,god_type){}
string cannot_join_god_reason(god_type){return reject?"refused":"";}
void join_religion(god_type g){++joins;you.religion=g;you.gold-=amount;}
int toupper_safe(int k){return k>='a'&&k<='z'?k-32:k;}
template<class... A>string make_stringf(const char*fmt,A...a){
    char b[256];snprintf(b,sizeof b,fmt,a...);return b;
}
int channel_to_colour(int){return 1;} int god_colour(god_type){return 1;}
string uppercase_first(string s){return s;}
formatted_string _god_overview_description(god_type){return string("Overview");}
formatted_string _detailed_god_description(god_type){return string("Powers");}
formatted_string _god_wrath_description(god_type){return string("Wrath");}
formatted_string _god_extra_description(god_type){return string(extra?"Extra":"");}
''' + '\n'.join([touch,partial,fee,helper,ordinary,joining,pitch]) + r'''
struct Input {
    string label,kind;
    int key=0;
    Input(const char *s,string op="tap"):label(s),kind(op){}
    Input(int k):kind("key"),key(k){}
};
vector<Input> script;
int cursor=0,missing=0,pane=0,page=0;
bool finished=false,fee_seen=false,warning=false,visible_join=false;
shared_ptr<Text> target(shared_ptr<Widget> w,string name){
    if(auto s=dynamic_pointer_cast<Switcher>(w))
        return target(s->current_widget(),name);
    if(auto t=dynamic_pointer_cast<Text>(w)){
        if(t->down && (t->s=="[ "+name+" ]" || t->s==name))return t;
    }
    for(auto& child:w->kids)
        if(auto t=target(child,name))return t;
    return {};
}
namespace ui {
void run_layout(shared_ptr<Popup> p,bool& done){
    ++layouts;
    auto root=p->get_child();
    auto desc=dynamic_pointer_cast<Switcher>(root->kids.at(1));
    auto more=dynamic_pointer_cast<Switcher>(root->kids.at(2));
    for(auto& e:script){
        if(done)break;
        ++cursor;
        string info=static_pointer_cast<Text>(more->current_widget())->s;
        fee_seen|=info.find(amount?"300 gold; you have 1000":"no fee")!=string::npos;
        warning|=info.find("abandon Zin")!=string::npos;
        visible_join|=bool(target(p,"Join"));
        if(e.kind=="key"){p->on_event(KeyEvent(e.key));continue;}
        auto t=target(p,e.label);
        if(!t){++missing;continue;}
        if(t->min_size().height<44)throw runtime_error("undersized target");
        MouseEvent ev;
        if(e.kind=="right")ev.b=MouseEvent::Button::Right;
        if(e.kind!="release")t->down(ev);
        if(e.kind=="press")continue;
        if(e.kind=="drag")t->leave(ev);
        if(e.kind=="resize")++t->bounds.width;
        t->up(ev);
    }
    finished=done;
    pane=desc->current();
    page=static_pointer_cast<Scroller>(desc->current_widget())->page;
    if(!done) p->on_event(KeyEvent(CK_ESCAPE));
}
}
int main(){
    int fails=0,passes=0;
    auto check=[&](bool ok,string label){
        cout<<(ok?"PASS ":"FAIL ")<<label<<endl;
        ok?++passes:++fails;
    };
    auto run=[&](vector<Input> in,bool old=false,bool info=false){
        script=in;cursor=missing=joins=layouts=0;
        finished=fee_seen=warning=visible_join=false;
        you=You{};you.religion=old?GOD_OLD:GOD_NO_GOD;
        if(info)describe_god(GOD_GOZAG);else god_pitch(GOD_GOZAG);
        return finished && !missing && cursor==int(in.size());
    };
    auto kept=[&](){return !joins && you.religion==GOD_OLD && you.gold==1000 && !you.turn_is_over;};
    auto joined=[&](){return joins==1 && you.religion==GOD_GOZAG && you.gold==1000-amount && you.turn_is_over;};
    check(run({'J'})&&joined()&&fee_seen,"keyboard J, charge shown before first worship");
    check(run({CK_ENTER,'Y'},true)&&joined()&&warning,"keyboard Enter then uppercase Y");
    check(run({'J','y','N'},true)&&kept(),"lowercase y cannot accept, N declines");
    check(run({'!','^',CK_ESCAPE},true)&&pane==2&&kept(),"keyboard pane cycle and cancel");
    check(run({"Join"})&&joined()&&fee_seen,"deliberate first worship");
    check(run({"Join","Keep"},true)&&warning&&kept(),"Keep cancels without fee or turn");
    check(run({"Join","Abandon"},true)&&warning&&joined(),"separate abandonment decision");
    check(run({"Close"},true)&&kept(),"Close cancels from overview");
    check(run({"Next","Down","Down","Up","Close"},true)&&pane==1&&page==1&&kept(),"read and scroll Powers");
    check(run({"Next","Next","Next","Close"},false,true)&&pane==3&&!visible_join,"information only, four panes");
    extra=false;
    check(run({"Next","Next","Next","Close"},false,true)&&pane==0&&!visible_join,"three panes wrap");
    extra=true;
    for(auto action:{"drag","resize","right","release"}){
        check(run({Input("Join",action),"Close"})&&!joins&&!you.turn_is_over,string("ignore Join ")+action);
        check(run({"Join",Input("Abandon",action),"Keep"},true)&&kept(),string("ignore Abandon ")+action);
    }
    check(run({"Join",Input("Keep","release"),"Next","Keep"},true)&&kept()&&pane==1,"orphaned release after Join");
    check(run({Input("Join","press"),'!',Input("Join","release"),"Close"},true)&&kept(),"key invalidates held Join");
    check(run({CK_MOUSE_CLICK,"Join",CK_MOUSE_CLICK,"Keep"},true)&&kept(),"background taps never accept or close");
    amount=0;
    check(run({"Join"})&&joined()&&fee_seen,"free service shown and untouched");
    reject=true;
    run({"Join"},true);
    check(!layouts&&kept(),"ineligible offer bypasses popup");
    reject=false;
    you=You{};you.religion=GOD_OLD;you.penance[GOD_GOZAG]=1;
    layouts=0;god_pitch(GOD_GOZAG);
    check(!layouts&&kept(),"penance bypasses popup");
    cout<<"god-touch: "<<passes<<" passed, "<<fails<<" failed\n";
    return fails?1:0;
}
'''
tmp = Path(os.environ.get("TMPDIR", "")).resolve()
if not tmp.is_dir() or not str(tmp).startswith("/Volumes/Mac-Development/"):
    raise SystemExit("TMPDIR must be on external Mac-Development storage")
with tempfile.TemporaryDirectory(prefix="god-touch-", dir=tmp) as td:
    cpp, exe = Path(td)/"god.cc", Path(td)/"god"
    cpp.write_text(program)
    subprocess.run(["clang++", "-std=c++14", str(cpp), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], timeout=10, check=True)
