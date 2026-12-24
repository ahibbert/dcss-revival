#!/usr/bin/env python3
"""Exercise the production skills editor, buttons and target writes with a fake display."""
from pathlib import Path
import subprocess
import tempfile

game = Path(__file__).resolve().parents[2] / "crawl-ref/source"
src = (game / "skill-menu.cc").read_text()
header = game / "revival-touch-target.h"
touch = ""
if header.exists():
    h = header.read_text()
    i = h.index("struct revival_touch_target_state")
    touch = h[i:h.index("\n};", i)+3]
start = src.index("static string _format_skill_target(int target)\n{")
code = src[start:src.index("void SkillMenu::clear()", start)]
row = src[src.index("void SkillMenu::refresh_button_row()"):src.index("void SkillMenu::refresh_names()")]
program = r'''
#include <algorithm>
#include <cassert>
#include <clocale>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <memory>
#include <string>
#include <vector>
#include <map>
using namespace std;
enum {CYAN,WHITE,RED,YELLOW,CK_ESCAPE=27,CK_ENTER=13,CK_BKSP=8,MOUSE_MODE_PROMPT};
struct mouse_control { explicit mouse_control(int){} };
struct { bool seen_hups=false; } crawl_state;
template<class... Args> string make_stringf(const char* fmt,Args... args) {
    char b[400]; snprintf(b,sizeof b,fmt,args...); return b;
}
struct formatted_string {
    string text;
    formatted_string(string s="",int=0):text(s){}
};
struct Font { int char_height(){return 16;} int char_width(){return 8;} };
struct {Font f; Font *get_crt_font(){return &f;} } tiles;
namespace ui {
struct Region {
    int x=0,y=0,width=70,height=44;
    bool operator==(const Region&r)const {
        return x==r.x && y==r.y && width==r.width && height==r.height;
    }
    bool contains_point(int a,int b){return a>=x&&a<x+width&&b>=y&&b<y+height;}
};
struct MouseEvent {
    enum class Button {Left,Right};
    Button b=Button::Left;
    Button button()const{return b;}
    int x()const{return 5;} int y()const{return 8;}
};
struct KeyEvent { int key()const{return CK_ESCAPE;} };
bool key_exits_popup(int k,bool){return k==CK_ESCAPE;}
struct Widget {
    enum {VERT,HORZ};
    bool expand_h=false;
    Region bounds,minimum,maximum;
    string label;
    function<bool(const MouseEvent&)> down,up,leave;
    function<bool(const KeyEvent&)> key;
    vector<shared_ptr<Widget>> children;
    Region& min_size(){return minimum;}
    Region& max_size(){return maximum;}
    Region get_region(){return bounds;}
    void add_child(shared_ptr<Widget> w){children.push_back(w);}
    void on_mousedown_event(decltype(down) f){down=f;}
    void on_mouseup_event(decltype(up) f){up=f;}
    void on_mouseleave_event(decltype(leave) f){leave=f;}
    void on_keydown_event(decltype(key) f){key=f;}
    void set_text(const formatted_string& s){label=s.text;}
    void set_text(const string& s){label=s;}
    void set_wrap_text(bool){}
    void set_margin_for_sdl(int,int,int,int){}
};
struct Text:Widget {};
struct Box:Widget {explicit Box(int){}};
struct Popup:Widget {explicit Popup(shared_ptr<Widget> w){add_child(w);}};
Widget* find_button(Widget& w,string label) {
    if(w.label=="[ "+label+" ]")return &w;
    for(auto& c:w.children)if(auto p=find_button(*c,label))return p;
    return nullptr;
}
void gesture(Widget& root,string label,string kind="tap"){
    auto w=find_button(root,label);
    if(!w){fprintf(stderr,"missing %s\n",label.c_str());abort();}
    assert(w->min_size().height>=44);
    MouseEvent ev;
    if(kind=="right")ev.b=MouseEvent::Button::Right;
    if(kind!="orphan")w->down(ev);
    if(kind=="drag")w->leave(ev);
    if(kind=="reflow")w->bounds.width++;
    w->up(ev);
}
}
using namespace ui;

using skill_type=int;
enum {SKMF_SPECIAL, SKMF_SIMPLE, SKMF_HELP, SKMF_SET_TARGET, SKM_VIEW, SKM_VIEW_TARGETS,
      MUT_DISTRIBUTED_TRAINING, KEYFUN_BREAK,KEYFUN_PROCESS,KEYFUN_IGNORE};
using keyfun_action=int;
#define CONTROL(c) ((c)&31)
#define ASSERT(x) assert(x)
bool isadigit(int ch){return ch>='0'&&ch<='9';}
bool base_mode, picker=true;
int writes, keyboard, refreshes, cancels, popups;
vector<string> actions;
const char *skill_name(int){return "Fighting";}
bool _shown_target_is_base(int){return base_mode;}
struct Player {
    int targets[2][2]={{0,88},{0,99}};
    int get_training_target(int sk,bool base){return targets[base][sk];}
    bool set_training_target(int sk,int value,bool announce,bool base){
        assert(sk==0 && base==base_mode && !announce && value>=0 && value<=270);
        ++writes; targets[base][sk]=value;
        if(value)targets[!base][sk]=0;
        return true;
    }
    bool has_mutation(int)const{return false;}
} you;
struct edit_result {string text;int reader_result;};
struct EditableTextItem {
    void set_editable(bool,int){} void set_highlight_colour(int){}
    void set_prompt(string){} void set_tag(string){}
    edit_result edit(const string*,keyfun_action(*)(int&)){
        ++keyboard;
        return actions.size() && actions.front()=="Type" ? edit_result{"7.5",0}
                                                          : edit_result{"",CK_ESCAPE};
    }
};
struct SkillMenuEntry {
    EditableTextItem progress;
    EditableTextItem* get_progress(){return &progress;}
};
struct SkillMenu {
    Text help,mid,clear;
    Text *m_help_button=&help,*m_middle_button=&mid,*m_clear_targets_button=&clear;
    SkillMenuEntry entry;
    bool is_set(int f){return f==SKMF_SET_TARGET && picker;}
    int get_state(int){return SKM_VIEW_TARGETS;}
    SkillMenuEntry* find_entry(int){return &entry;}
    void cancel_set_target(){++cancels;}
    void refresh_display(){++refreshes;}
    void set_help(string){}
    void refresh_button_row();
    int read_skill_target(int);
};
namespace ui {
void run_layout(shared_ptr<Popup> root,bool& done) {
    ++popups;
    for(auto a:actions){
        assert(!done);
        if(a=="ESC"){root->key(KeyEvent{});continue;}
        if(a=="HUP"){crawl_state.seen_hups=true;break;}
        auto pos=a.find(':');
        gesture(*root,a.substr(0,pos),pos==string::npos?"tap":a.substr(pos+1));
    }
    assert(done||crawl_state.seen_hups);
}
}
''' + touch + '\n' + code + row + r'''
int failures,total;
void check(bool condition,const string& label){
    ++total;
    if(!condition){++failures;if(failures<=8)fprintf(stderr,"FAIL %s\n",label.c_str());}
}
void run(vector<string> taps,int initial,int result,bool base=false,int keys=0){
    base_mode=base;
    you=Player{};
    you.targets[base][0]=initial;
    actions=taps;
    writes=keyboard=refreshes=cancels=popups=0;
    crawl_state.seen_hups=false;
    SkillMenu menu;
    int got=menu.read_skill_target(0);
    check(got==result && keyboard==keys && writes==(result>=0)
          && refreshes==(result>=0) && cancels==1
          && you.targets[base][0]==(result<0?initial:result)
          && you.targets[0][1]==88 && you.targets[1][1]==99
#ifdef REVIVAL_IOS
          && popups==1
#else
          && popups==0
#endif
          ,taps.front()+" from "+to_string(initial)+" expected "+to_string(result));
}
int main(){
#ifdef REVIVAL_IOS
    SkillMenu menu;
    for(bool choosing:{false,true}){
        picker=choosing;
        menu.refresh_button_row();
        check(menu.clear.label.find("clear all targets")!=string::npos,"bulk clear must say all");
    }
    run({"+0.1","Set"},0,1);
    run({"+1","+0.1","+0.1","+0.1","Set"},110,123,true);
    run({"-1","-0.1","Set"},100,89);
    run({"+1","+0.1","Set"},269,270);
    run({"-1","-0.1","Set"},1,0);
    run({"Clear"},96,0,true);
    run({"+1","Cancel"},62,-1);
    run({"ESC"},71,-1);
    run({"HUP"},91,-1);
    run({"Set:orphan","Clear:drag","Clear:reflow","Clear:right","Cancel"},130,-1);
    run({"Type"},12,75,false,1);
    for(int n=0;n<=270;++n){
        vector<string> taps(n/10,"+1");
        taps.insert(taps.end(),n%10,"+0.1");
        taps.push_back("Set");
        run(taps,0,n,n%2);
    }
#else
    run({"Type"},12,75,false,1);
    run({"ESC"},12,-1,false,1);
#endif
    printf("%d/%d passed\n",total-failures,total);
    return failures!=0;
}
'''
with tempfile.TemporaryDirectory(prefix="target-test-") as tmp:
    source = Path(tmp) / "target.cpp"
    source.write_text(program)
    for label, flags in (("ordinary", []), ("ios", ["-DREVIVAL_IOS", "-DUSE_TILE_LOCAL"])):
        exe = Path(tmp) / label
        subprocess.run(["clang++", "-std=c++14", *flags, str(source), "-o", str(exe)],
                       check=True)
        print(label, flush=True)
        subprocess.run([str(exe)], check=True, timeout=10)
