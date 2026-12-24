#!/usr/bin/env python3
"""Exercise the real seeded-game dialog with an in-memory touch surface."""
from pathlib import Path
import os
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
source = (root / "crawl-ref/source/newgame.cc").read_text()


def extract(marker):
    start = source.index(marker)
    brace = source.index("{", start)
    depth = 0
    for pos in range(brace, len(source)):
        if source[pos] == "{":
            depth += 1
        elif source[pos] == "}":
            depth -= 1
            if depth == 0:
                return source[start:pos + 1]
    raise AssertionError("unterminated production definition " + marker)


filter_fn = extract("static keyfun_action _keyfun_seed_input(")
entry = extract("class SeedTextEntry : public ui::TextEntry")
chooser = extract("static void _choose_seed(newgame_def& ng, newgame_def& choice,")
touch_source = (root / "crawl-ref/source/revival-touch-target.h").read_text()
touch_helper = touch_source[touch_source.index("struct revival_touch_target_state"):]
touch_helper = touch_helper[:touch_helper.index("\n};") + 3]

program = r'''#include <algorithm>
#include <cinttypes>
#include <cstdarg>
#include <cstdio>
#include <ctime>
#include <stdexcept>
#include <functional>
#include <iostream>
#include <memory>
#include <string>
#include <vector>
using namespace std;
#define USE_TILE_LOCAL 1
#define REVIVAL_IOS 1
#define CONTROL(c) ((c)&31)
enum {CK_NO_KEY=0,CK_ENTER=13,CK_ESCAPE=27,CK_BKSP=8,CK_MOUSE_CMD=1002,
 BROWN=1,DARKGRAY=2,CYAN=3,WHITE=4,STARTUP_HIGHLIGHT_CONTROL=5};
enum keyfun_action{KEYFUN_IGNORE,KEYFUN_PROCESS};
struct OptionsType {uint64_t seed=0,seed_from_rc=0;int pregen_dungeon=0;} Options;
struct newgame_def {uint64_t seed=0;bool pregenerate=false;};
namespace level_gen_type {enum {full=2};}
namespace Version {const char *Short="0.35.0";}
inline string make_stringf(const char *fmt,...){char buf[256];va_list ap;va_start(ap,fmt);
 vsnprintf(buf,sizeof(buf),fmt,ap);va_end(ap);return buf;}
#define UNUSED(...)
struct formatted_string {
    string text;
    formatted_string(string s,int=0):text(s){}
};
struct Event {
    enum class Type {KeyDown,MouseDown,MouseUp,MouseLeave};
    Type t;
    Type type() const {return t;}
};
struct wm_keyboard_event {struct {int sym;} keysym;};
struct KeyEvent:Event {
    int k;
    explicit KeyEvent(int key):Event{Type::KeyDown},k(key){}
    KeyEvent(Type t,const wm_keyboard_event &ev):Event{t},k(ev.keysym.sym){}
    int key() const {return k;}
};
namespace ui {
struct Region {
    int x=0,y=0,width=100,h=44;
    bool operator==(const Region &o) const {
        return x==o.x && y==o.y && width==o.width && h==o.h;
    }
    bool contains_point(int px,int py) const {
        return px>=x && py>=y && px<x+width && py<y+h;
    }
};
struct SizeReq {int min,nat;};
struct MouseEvent:Event {
    MouseEvent():Event{Type::MouseDown}{}
    enum class Button {Left,Right};
    Button b=Button::Left;
    int px=1,py=1;
    Button button() const {return b;}
    int x() const {return px;}
    int y() const {return py;}
};
}
struct Widget {
    enum Direction {HORZ,VERT};
    enum {CENTER,STRETCH};
    ui::Region region;
    ui::Region get_region()const{return region;}
    struct Bounds {int width=0,height=0;} minimum,maximum;
    Bounds& min_size(){return minimum;}
    Bounds& max_size(){return maximum;}
    virtual ~Widget()=default;
    string sync;
    vector<shared_ptr<Widget>> children;
    void set_sync_id(string s){sync=s;}
    void add_child(shared_ptr<Widget> w){children.push_back(w);}
    void set_cross_alignment(int){}
    void set_margin_for_sdl(int,int,int=0,int=0){}
};
static Widget *focused=nullptr;
struct Text:Widget {
    string value;
    bool expand_h=false;
    function<bool(const ui::MouseEvent&)> down,up,leave;
    Text()=default;
    Text(const char *s):value(s){}
    Text(const formatted_string &f):value(f.text){}
    void set_text(const formatted_string &f){value=f.text;}
    void set_wrap_text(bool){}
    ui::Region get_region() const {return region;}
    void on_mousedown_event(decltype(down) f){down=f;}
    void on_mouseup_event(decltype(up) f){up=f;}
    void on_mouseleave_event(decltype(leave) f){leave=f;}
};
struct Box:Widget {
    bool horz;
    Box(int d):horz(d==HORZ){}
    virtual ui::SizeReq _get_preferred_size(Direction,int){
        return {horz ? 44 : 88,horz ? 44 : 88};
    }
    virtual void _allocate_region(){}
};
struct Checkbox:Widget {
    bool checked_=false,visible=true;
    virtual bool on_event(const Event &e){
        if(e.type()==Event::Type::MouseDown){
            checked_=!checked_;
            focused=this;
            return true;
        }
        if(e.type()==Event::Type::KeyDown){
            int k=static_cast<const KeyEvent&>(e).key();
            if(k==CK_ENTER || k==' '){
                checked_=!checked_;
                return true;
            }
        }
        return false;
    }
    void set_checked(bool b){checked_=b;}
    bool checked() const {return checked_;}
    void set_visible(bool b){visible=b;}
    void set_child(shared_ptr<Widget> w){add_child(w);}
};
struct Popup:Widget {
    function<bool(const KeyEvent&)> key;
    Popup(shared_ptr<Widget> w){add_child(w);}
    void on_hotkey_event(decltype(key) f){key=f;}
};
struct Input {
    enum Kind {tap,type,press,release,drag,outside,move,right} kind;
    string id;
    int key=0;
};
static vector<Input> events;
static size_t event_at;
struct {bool seen_hups=false;} crawl_state;
namespace game_exit {enum {abort};}
static void game_ended(int){throw 1;}
static int reads=0,failures=0,checks=0;
static string clipboard="18446744073709551615";
static shared_ptr<Widget> find_id(shared_ptr<Widget> w,const string &id){
    if(w->sync==id)
        return w;
    for(auto c:w->children)
        if(auto r=find_id(c,id))
            return r;
    return {};
}
struct TextEntry:Text {
    function<keyfun_action(int&)> keyproc;
    virtual bool on_event(const Event &e){
        int k=static_cast<const KeyEvent&>(e).key();
        if(keyproc && keyproc(k)==KEYFUN_IGNORE)
            return false;
        if(k>='0' && k<='9')
            value.push_back(char(k));
        else if(k==CK_BKSP && !value.empty())
            value.pop_back();
        return true;
    }
    void set_keyproc(decltype(keyproc) f){keyproc=f;}
    void set_text(const string &s){value=s;}
    string get_text() const {return value;}
};
namespace ui {using Popup=::Popup;using TextEntry=::TextEntry;using Text=::Text;using Widget=::Widget;using Box=::Box;using Checkbox=::Checkbox;
bool key_exits_popup(int k,bool){return k==CK_ESCAPE||k==CK_MOUSE_CMD;}
void set_focused_widget(Widget*w){focused=w;} Widget* get_focused_widget(){return focused;}
void run_layout(shared_ptr<Popup> popup, bool &done, shared_ptr<TextEntry> seed)
{
    focused = seed.get();
    if (auto rows=dynamic_pointer_cast<Box>(find_id(popup,"seed-digits")))
    {
        for (int width : {274,440,480,439,274})
        {
            int height=rows->_get_preferred_size(Widget::VERT,width).min;
            rows->region.width=width;
            rows->_allocate_region();
            if (height!=(width>=440 ? 44 : 88) || rows->horz!=(width>=440))
                throw runtime_error("digit row width changed between measure and allocation");
        }
    }
    else throw runtime_error("missing digit rows");
    for (const Input &e : events)
    {
        if (done)
            return;
        ++event_at;
        if (e.kind == Input::type)
        {
            KeyEvent key(e.key);
            if (popup->key && popup->key(key))
                continue;
            if (focused == seed.get())
                seed->on_event(key);
            else if (auto box = dynamic_cast<Checkbox*>(focused))
                box->on_event(key);
            continue;
        }
        auto target = find_id(popup, e.id);
        if (!target)
            throw runtime_error("missing target " + e.id);
        if (auto c = dynamic_pointer_cast<Checkbox>(target))
        {
            MouseEvent m;
            if(e.kind==Input::right)
                m.b=MouseEvent::Button::Right;
            if(e.kind!=Input::release)
                c->on_event(m);
            if(e.kind==Input::press)
                continue;
            if(e.kind==Input::drag){
                m.t=Event::Type::MouseLeave;
                c->on_event(m);
            }
            if(e.kind==Input::move)
                ++c->region.width;
            if(e.kind==Input::outside)
                m.px=100;
            m.t=Event::Type::MouseUp;
            c->on_event(m);
            continue;
        }
        auto t = dynamic_pointer_cast<Text>(target);
        if (!t || t->min_size().height < 44 || !t->down || !t->up || !t->leave)
            throw runtime_error("missing callback " + e.id);
        MouseEvent m;
        if (e.kind != Input::release)
            t->down(m);
        if (e.kind == Input::press)
            continue;
        if (e.kind == Input::drag)
            t->leave(m);
        if (e.kind == Input::move)
            ++t->region.width; // still inside, but reflowed after press
        if (e.kind == Input::outside)
            m.px = 100;
        t->up(m);
    }
    if (!done)
        crawl_state.seen_hups = true;
}
}
struct Wm {
    bool has_clipboard(){++reads; return !clipboard.empty();}
    string get_clipboard(){return clipboard;}
} window_stub;
Wm *wm = &window_stub;
static time_t fixed_time(time_t*t){if(t)*t=1706918400;return 1706918400;}
static tm *fixed_localtime(const time_t*){static tm t{};t.tm_year=124;t.tm_mon=1;t.tm_mday=3;return &t;}
#define time fixed_time
#define localtime fixed_localtime
static bool isadigit(int ch){return ch >= '0' && ch <= '9';}
struct {int char_height(){return 22;}} font;struct {auto get_crt_font(){return &font;}} tiles;
static int help_count=0;void show_help(char,const char*){++help_count;}
'''+touch_helper+"\n"+filter_fn+"\n"+entry+";\n"+chooser+r'''
int main(){
 auto check=[&](bool ok,const string &s){++checks;if(ok)cout<<"PASS "<<s<<"\n";else{++failures;cout<<"FAIL "<<s<<"\n";}};
 const Input begin{Input::tap,"btn-begin"}, clear{Input::tap,"btn-clear"};
 const Input daily{Input::tap,"btn-daily"}, cancel{Input::tap,"btn-cancel"};
 const Input pregen{Input::tap,"pregenerate"}, enter{Input::type,"",CK_ENTER};
 const Input paste{Input::tap,"btn-paste"}, erase{Input::tap,"btn-erase"};
 auto digit=[](char ch){return Input{Input::tap,string("digit-")+ch};};
 bool aborted=false;
 auto run=[&](vector<Input> in, uint64_t seed=17, OptionsType initial=OptionsType{}){
    events=in;
    event_at=0;
    crawl_state.seen_hups=false;
    focused=nullptr;
    Options=initial;
    newgame_def ng,c;
    c.seed=seed;
    aborted=false;
    try {_choose_seed(ng,c,ng);}
    catch(int) {aborted=true;}
    if (!aborted && (Options.seed != c.seed || event_at != in.size()))
        throw runtime_error("early commit or inconsistent seed");
    return c;
 };
 auto r=run({daily,begin});
 check(!aborted && r.seed==20240203,"daily seed uses fixed local date");
 r=run({{Input::type,"",'6'},{Input::type,"",'4'},{Input::type,"",'2'},begin},0);
 check(!aborted && r.seed==642,"keyboard typing and touch Begin");
 vector<Input> taps{clear};
 for(char c:string("18446744073709551615"))
    taps.push_back(digit(c));
 taps.push_back(begin);
 r=run(taps,123);
 check(!aborted && r.seed==UINT64_MAX,"touch enters all 64 bits");
 r=run({pregen,begin},123);
 check(!aborted && r.seed==123 && r.pregenerate && Options.pregen_dungeon==2,
       "touch Begin after checkbox focus");
 r=run({pregen,enter,begin});
 check(!aborted && !r.pregenerate,"keyboard Enter still toggles focused checkbox");
 for (auto kind : {Input::drag,Input::move,Input::outside,Input::release,
                   Input::right,Input::press})
 {
    r=run({{kind,"pregenerate"},begin});
    check(!aborted && !r.pregenerate,"reject invalid checkbox gesture " + to_string(kind));
 }
 r=run({pregen,{Input::type,"",' '},begin});
 check(!aborted && !r.pregenerate,"Space still toggles focused checkbox");
 r=run({clear,begin,daily,begin});
 check(!aborted && r.seed==20240203,"empty Begin ignored until valid");
 r=run({clear,erase,digit('0'),digit('0'),digit('7'),digit('9'),erase,begin});
 check(!aborted && r.seed==7,"leading zeros and Erase");
 r=run({{Input::tap,"btn-random"},begin});
 check(!aborted && r.seed==0,"Random explicitly selects zero");
 r=run({{Input::tap,"btn-help"},digit('8'),enter},5);
 check(!aborted && help_count==1 && r.seed==58,"Help returns to current input");
 r=run({begin},11,{33,22,0});
 check(!aborted && r.seed==33,"explicit seed takes precedence");
 r=run({begin},11,{0,22,0});
 check(!aborted && r.seed==22,"configuration seed before choice");
 r=run({clear,digit('3'),pregen,cancel},11,{33,22,2});
 check(aborted && event_at==4 && !crawl_state.seen_hups && r.seed==11 &&
       !r.pregenerate && Options.seed==33 && Options.pregen_dungeon==2,
       "Cancel leaves prior choices and options intact");
 r=run({daily},11,{33,22,2});
 check(aborted && crawl_state.seen_hups && r.seed==11 && !r.pregenerate &&
       Options.seed==33 && Options.pregen_dungeon==2,"interruption preserves choice");
 r=run({pregen,{Input::type,"",CK_ESCAPE}});
 check(aborted && !crawl_state.seen_hups && !r.pregenerate,"Escape while checkbox focused");
 for (auto kind : {Input::drag, Input::release, Input::move, Input::outside})
 {
    r=run({{kind,"btn-begin"},daily,begin});
    check(!aborted && r.seed==20240203,"reject invalid Begin release type " +
          to_string(kind));
 }
 r=run({{Input::press,"btn-begin"},{Input::type,"",'3'},
        {Input::release,"btn-begin"},daily,begin});
 check(!aborted && r.seed==20240203,"keyboard edit invalidates held Begin");
 check(reads==0,"no clipboard access without paste");
 for (auto input : {paste, Input{Input::type,"",'p'}, Input{Input::type,"",'P'},
                    Input{Input::type,"",CONTROL('V')}})
 {
    int before=reads;
    r=run({input,begin});
    check(!aborted && r.seed==UINT64_MAX && reads==before+1,
          "one explicit paste via key " + to_string(input.key));
 }
 clipboard="not a seed";
 r=run({paste,begin},55);
 check(!aborted && r.seed==55,"unparseable paste keeps field");
 r=run({{Input::type,"",'-'},{Input::type,"",'d'},{Input::type,"",'?'},enter});
 check(!aborted && help_count==2 && r.seed==20240203,"keyboard commands and Enter");
 cout<<"seed touch checks: "<<checks-failures<<" passed, "<<failures<<" failed\n";return failures?1:0;
}
'''

tmpdir = Path(os.environ.get("TMPDIR", "")).resolve()
if not tmpdir.is_dir() or not str(tmpdir).startswith("/Volumes/Mac-Development/"):
    raise SystemExit("TMPDIR must use external Mac-Development storage")
with tempfile.TemporaryDirectory(prefix="seed-touch-", dir=tmpdir) as td:
    cpp = Path(td) / "seed.cc"
    exe = Path(td) / "seed"
    cpp.write_text(program)
    subprocess.run(["clang++", "-std=c++14", "-Wall", str(cpp), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], timeout=10, check=True)
