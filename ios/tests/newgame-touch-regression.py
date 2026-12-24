#!/usr/bin/env python3
"""Host regression for random-character confirmation keyboard and touch input."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SOURCE = (ROOT / "crawl-ref/source/newgame.cc").read_text()


def extract(text, marker):
    start = text.index(marker)
    brace = text.index("{", start)
    depth = 0
    for pos in range(brace, len(text)):
        if text[pos] == "{":
            depth += 1
        elif text[pos] == "}":
            depth -= 1
            if depth == 0:
                return text[start:pos + 1]
    raise AssertionError("unterminated _reroll_random")


FUNCTION = extract(SOURCE, "static bool _reroll_random(newgame_def& ng)")
HARNESS = r'''#include <functional>
#include <iostream>
#include <memory>
#include <string>
#include <utility>
#include <vector>
using std::static_pointer_cast; using std::function; using std::shared_ptr; using std::make_shared;
using std::string; using std::vector;
enum { CK_NO_KEY=0, CK_MOUSE_CLICK=1001, CK_MOUSE_CMD=1002, CK_ESCAPE=27,
       CK_ENTER=13 };
namespace game_exit { enum { abort=1 }; }
struct newgame_def { int species=1,job=2; };
namespace species { string name(int){return "Human";} }
string chop_string(string s,int,bool){return s;} bool is_vowel(char c){return c=='A'||c=='E';}
string get_job_name(int){return "Fighter";}
struct formatted_string { template<class... T> void cprintf(const char*,T&&...){} };
struct Widget { enum { HORZ, VERT, CENTER }; virtual ~Widget()=default;
 void set_cross_alignment(int){} void set_margin_for_sdl(int,int,int=0,int=0){}
 void set_margin_for_crt(int,int,int,int){} };
struct Text:Widget { Text(){} Text(const char*){} Text(const formatted_string&){} };
struct Box:Widget { vector<shared_ptr<Widget>> children;
 Box(int){} void add_child(shared_ptr<Widget> c){children.push_back(c);} };
struct KeyEvent { int k; int key()const{return k;} };
struct MenuButton:Widget { int id=0; string description; int hotkey=0; int highlight_colour=0;
 void set_child(shared_ptr<Widget>){} };
struct ActivateEvent { shared_ptr<MenuButton> b; shared_ptr<Widget> target()const{return b;} };
struct OuterMenu:Widget { using cb=function<bool(const ActivateEvent&)>; cb activate;
 vector<shared_ptr<MenuButton>> buttons; OuterMenu(bool,int w,int h){if(w!=3||h!=1) throw "expected 3x1 choices";}
 void add_button(shared_ptr<MenuButton>b,int,int){buttons.push_back(b);}
 void on_activate_event(cb f){activate=f;}
};
struct Popup:Widget { using key_cb=function<bool(const KeyEvent&)>; key_cb keydown, hotkey; void on_hotkey_event(key_cb f){hotkey=f;}
 shared_ptr<Widget> child; Popup(shared_ptr<Widget> c):child(c){} void on_keydown_event(key_cb f){keydown=f;} };
namespace ui { using Popup=::Popup; }
enum class InputKind { key, touch, release, outside, focus };
struct Input { InputKind kind; int value; };
vector<Input> inputs; int input_at=0, handled=0, menu_ids=0;
bool abort_seen=false; struct Abort{};
struct CrawlState { bool seen_hups=false; } crawl_state;
void game_ended(int){abort_seen=true;throw Abort{};}
int toalower(int c){return c>='A'&&c<='Z'?c-'A'+'a':c;}
bool key_is_escape(int c){return c==CK_ESCAPE;}
void _add_menu_sub_item(shared_ptr<OuterMenu>&m,int x,int y,const string&label,
                        const string&,char hotkey,int id){
 auto b=make_shared<MenuButton>();b->id=id;b->hotkey=hotkey;m->add_button(b,x,y);
 if((id=='y'&&label=="Play")||(id=='n'&&label=="Reroll")
    ||(id==CK_ESCAPE&&label=="Back"))++menu_ids;
}
namespace ui {
 void run_layout(shared_ptr<Widget> w,bool &done){
  int focus=0;
  while(!done && !crawl_state.seen_hups && input_at<int(inputs.size())){
   Input e=inputs[input_at++];
   auto popup=std::dynamic_pointer_cast<Popup>(w);
   auto box=std::dynamic_pointer_cast<Box>(popup->child);
   shared_ptr<OuterMenu> menu;
   for (auto child:box->children)
       if (auto m=std::dynamic_pointer_cast<OuterMenu>(child)) menu=m;
   if(e.kind==InputKind::focus){focus=e.value;continue;}
   if(e.kind==InputKind::key&&popup->hotkey&&popup->hotkey(KeyEvent{e.value})) continue;
   // UIRoot gives hotkeys priority, then sends Enter/Space to a focused button.
   if(e.kind==InputKind::key && menu && focus){
    if(e.value=='\t')continue;
    if(e.value==CK_ENTER||e.value==' '){
     for(auto b:menu->buttons) if(b->id==focus){menu->activate(ActivateEvent{b});break;}
     continue;
    }
   }
   if(e.kind==InputKind::release) continue; // UIRoot discards the opening release.
   if(e.kind==InputKind::outside) {
    popup->keydown(KeyEvent{CK_MOUSE_CLICK});
    continue;
   }
   if(e.kind==InputKind::touch){
    if(menu&&menu->activate){
     for(auto b:menu->buttons)if(b->id==e.value){++handled;menu->activate(ActivateEvent{b});break;}
    } else if(popup&&popup->keydown){++handled;popup->keydown(KeyEvent{CK_MOUSE_CLICK});}
    continue;
   }
   if(e.kind==InputKind::key&&popup&&popup->keydown){++handled;popup->keydown(KeyEvent{e.value});}
  }
  if(!done && !crawl_state.seen_hups) throw "unhandled choice";
 }
}
''' + FUNCTION + r'''
void reset(vector<Input> events){inputs=events;input_at=handled=menu_ids=0;abort_seen=false;crawl_state.seen_hups=false;}
bool run(vector<Input> events,bool hangup=false){
 reset(events);crawl_state.seen_hups=hangup;newgame_def ng;bool result=false;
 try{result=_reroll_random(ng);}catch(Abort&){}
 return result;
}
int fails=0;
void check(bool ok,const string&name){std::cout<<(ok?"PASS ":"FAIL ")<<name<<"\n";if(!ok)++fails;}
int main(){
 bool ios=false;
#ifdef REVIVAL_IOS
 ios=true;
#endif
 if(ios){
  bool enter=run({{InputKind::focus,CK_ESCAPE},{InputKind::key,CK_ENTER}});
  check(!enter&&!abort_seen,"Enter chooses Play even when Back is focused");
  bool tab=run({{InputKind::focus,'y'},{InputKind::key,'\t'},{InputKind::key,'q'}});
  check(tab&&!abort_seen,"Tab rerolls even when Play is focused");
  bool space=run({{InputKind::focus,'y'},{InputKind::key,' '},{InputKind::touch,'n'}});
  check(space&&input_at==3,"Space cannot choose by hover");
  bool play=run({{InputKind::touch,'y'}});check(!play&&!abort_seen&&handled==1,"touch Play confirms exactly one combination");
  bool reroll=run({{InputKind::touch,'n'}});check(reroll&&handled==1,"touch Reroll asks for another combination");
  (void)run({{InputKind::touch,CK_ESCAPE}});check(abort_seen,"touch Back aborts");
  bool outside=run({{InputKind::outside,0},{InputKind::touch,'n'}});
  check(outside&&handled==1,"outside click is unhandled before Reroll");
  bool release=run({{InputKind::release,0},{InputKind::touch,'n'}});
  check(release&&handled==1,"inherited release is ignored");
  bool invalid=run({{InputKind::key,CK_MOUSE_CLICK},{InputKind::touch,'n'}});
  check(invalid&&input_at==2,"invalid mouse key is ignored");
  (void)run({},true);check(abort_seen,"hangup aborts without using an unset key");
  check(menu_ids==3,"three-column Play/Reroll/Back button IDs and labels");
  bool unknown=run({{InputKind::key,'v'},{InputKind::touch,'n'}});
  check(unknown&&input_at==2,"unrelated key cannot accept");
  bool back=run({{InputKind::key,CK_MOUSE_CMD}});
  check(!back&&abort_seen,"secondary click still backs out");
 }
 {
  check(!run({{InputKind::key,'y'}}),"keyboard y accepts");
  check(!run({{InputKind::key,CK_ENTER}}),"keyboard Enter accepts");
  check(run({{InputKind::key,'n'}}),"keyboard n rerolls");
  check(run({{InputKind::key,'\t'}}),"keyboard Tab rerolls");
  check(run({{InputKind::key,'!'}}),"keyboard ! rerolls");
  check(run({{InputKind::key,'#'}}),"keyboard # rerolls");
  (void)run({{InputKind::key,'q'}});check(abort_seen,"keyboard q aborts");
  (void)run({{InputKind::key,CK_ESCAPE}});check(abort_seen,"keyboard Escape aborts");
  (void)run({},true);check(abort_seen,"keyboard host hangup aborts");
 }
 std::cout<<(ios?"REVIVAL_IOS":"ordinary")<<" failures="<<fails<<"\n";
 return fails?1:0;
}
'''


def main():
    outer = (ROOT / "crawl-ref/source/outer-menu.cc").read_text()
    event = extract(outer, "bool MenuButton::on_event(const Event& event)")
    guard = r"""#define REVIVAL_IOS 1
#define USE_TILE_LOCAL 1
#include <cstdio>
#include <initializer_list>
struct Event {
 enum class Type {MouseEnter, MouseLeave, MouseDown, MouseUp, FocusIn, FocusOut, KeyDown};
 Type t;
 Type type()const{return t;}
};
struct MouseEvent:Event {
 enum class Button {Left,Right};
 MouseEvent(Type t):Event{t}{}
 Button button()const{return Button::Left;}
};
struct KeyEvent:Event { int key()const{return 0;} };
struct Bin { bool on_event(const Event&){return false;} };
enum { CK_ENTER=13, MOUSE_CURSOR_POINTER, MOUSE_CURSOR_ARROW };
int numpad_to_regular(int k,bool){return k;}
struct WM { void set_mouse_cursor(int){} } window_manager;
auto wm=&window_manager;
struct MenuButton:Bin {
 bool active=false,focused=false,hovered=false;
 int activations=0;
 bool activate(){++activations;return true;}
 void _queue_allocation(){}
 bool on_event(const Event&);
};
""" + event + r"""
int main(){
 using T=Event::Type;
 MenuButton button;
 for(auto event : {T::MouseEnter,T::MouseDown,T::MouseLeave,T::MouseEnter,T::MouseUp})
    button.on_event(MouseEvent(event));
 if(button.activations) { puts("FAIL stale press activated on return"); return 1; }
 button.on_event(MouseEvent(T::MouseDown));
 button.on_event(MouseEvent(T::MouseUp));
 if(button.activations!=1)return 1;
 puts("PASS drag off disarms, fresh press and release activate once");
}
"""
    with tempfile.TemporaryDirectory(prefix="newgame-touch-") as td:
        cpp = Path(td) / "newgame.cpp"
        cpp.write_text(guard)
        button = Path(td) / "button"
        subprocess.run(["clang++", "-std=c++14", str(cpp), "-o", str(button)], check=True)
        guard_rc = subprocess.run([str(button)], timeout=10).returncode
        cpp.write_text(HARNESS)
        for name, flags in (("ordinary", []), ("REVIVAL_IOS", ["-DREVIVAL_IOS=1"])):
            exe = Path(td) / name
            subprocess.run(["clang++", "-std=c++14", "-Wall", "-Wextra", *flags,
                            str(cpp), "-o", str(exe)], check=True)
            result = subprocess.run([str(exe)], text=True, capture_output=True, timeout=10)
            print(f"== {name} ==")
            print(result.stdout, end="")
            if result.stderr:
                print(result.stderr, end="")
            if result.returncode:
                raise SystemExit(result.returncode)
        if guard_rc:
            raise SystemExit(guard_rc)


if __name__ == "__main__":
    main()
