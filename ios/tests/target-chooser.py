#!/usr/bin/env python3
"""Run the chooser input loop, key path and validation with a synthetic scene."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
game = root / "crawl-ref/source"
src = (game / "directn.cc").read_text()


def extract(start, end, scope=""):
    a = src.index(start, src.index(scope))
    return src[a:src.index(end, a)]


methods = extract("    bool on_event(", "#ifdef USE_TILE\n    bool mouse_select",
                  "class UIDirectionChooserView")
loop = extract("    while (directn_view->is_alive()", "    ui::pop_layout();")
commands = extract("    case CMD_TARGET_CYCLE_BACK:", "    case CMD_TARGET_FULL_DESCRIBE:",
                   "bool direction_chooser::process_command")
select = extract("    case CMD_TARGET_SELECT:", "    case CMD_TARGET_SELECT_FORCE:",
                 "bool direction_chooser::process_command")
program = r'''
#include <cstdio>
#include <memory>
#include <string>
#include <vector>
#include <functional>
#include "RevivalAim.h"
#define REVIVAL_IOS 1
#define USE_TILE_LOCAL 1
using namespace std;
using revival_aim::action;
void RevivalRefreshMoreControl() {}
enum command_type { CMD_NO_CMD=0, CMD_TARGET_CYCLE_BACK=21, CMD_TARGET_CYCLE_FORWARD,
    CMD_TARGET_CANCEL, CMD_TARGET_SELECT, CMD_TARGET_MOUSE_MOVE, CMD_TARGET_MOUSE_SELECT };
enum { KMC_TARGETING=1, CK_MOUSE_CMD=-9998, FLUSH_BEFORE_COMMAND, opc_solid_see };
int flushes, redraws, calls, prompts, rays, checks, errors, maps;
void check(bool ok,const char* why) { ++checks; if(!ok){++errors;fprintf(stderr,"FAIL %s\n",why);} }
int unmangle_direction_keys(int k,int) {return k;}
void flush_input_buffer(int) {++flushes;}
struct cursor_control {cursor_control(bool){}};
struct { bool invisible_targeting=false; int seen_hups=0; bool is_replaying_keys(){return false;} } crawl_state;
struct {int pos(){return 0;} int current_vision=8;} you;
struct {bool in_viewport_g(int v){return v>=0 && v<3;}} crawl_view;
bool find_ray(int,int,int&,int,int){++rays;return true;}
struct {void handle_mouse(int){++maps;}
    bool revival_target_mouse(int hit){++maps;return hit!=0;}
    void revival_apply_panels(){} } tiles;
namespace ui {
struct Event {enum class Type{KeyDown, MouseMove, MouseDown}; Type t; Type type()const{return t;}};
struct KeyEvent:Event {int value; int key()const{return value;}};
struct MouseEvent:Event {int hit;};
struct Widget {virtual bool on_event(const Event&)=0; void _expose(){++redraws;}};
shared_ptr<Widget> top;
shared_ptr<Widget> top_layout(){return top;}
function<void()> pump_events;
}
int to_wm_event(const ui::MouseEvent& e){return e.hit;}
struct Behaviour {
    struct flag {bool is_bool(){return true;} operator bool()const{return true;}} needs_path;
    bool override_cancel=false;
    command_type get_command(int key) {
        ++calls;
        if (override_cancel) return CMD_TARGET_CANCEL;
        if (key==' ') return CMD_TARGET_CANCEL;
        return command_type(-key);
    }
    void update_top_prompt(string* p){*p="target";++prompts;}
};
struct Chooser {
    Behaviour actual;
    Behaviour *behaviour=&actual;
    bool needs_path=false,show_beam=false,have_beam=false,just_looking=false;
    bool need_text_redraw=false,need_viewport_redraw=false,need_cursor_redraw=false,need_all_redraw=false;
    string top_prompt;
    int beam=0, pos=1, selections=0, validations=0;
    bool valid=true;
    struct {bool isValid=false,isCancel=false;} moves;
    int target(){return pos;}
    void set_target(int p){pos=p;}
    void cycle_target(int d){pos+=d;}
    bool select(bool force,bool endpoint){
        check(!force&&!endpoint,"normal selection only");++selections;
        moves.isValid=true;return true;
    }
    bool move_is_ok(){++validations;return valid;}
    bool process_command(command_type command){
        bool loop_done=false;
        switch(command){
''' + select + commands + r'''
        case CMD_TARGET_MOUSE_SELECT: ++selections;return true;
        default: break;
        }
        return loop_done;
    }
};
struct View:ui::Widget {
    Chooser& m_dc;
    int old_target=1;
    bool m_is_alive=true;
    View(Chooser& c):m_dc(c){}
''' + methods + r'''
};
static void run(Chooser& c,vector<action> actions, bool change_top=false) {
    auto directn_view=make_shared<View>(c);
    ui::top=directn_view;
    auto& ch=revival_aim::context();
    ch.end();
    ch.publish_room(true);
    size_t i=0;
    auto handle_signals=[&](){return i==actions.size();};
    ui::pump_events=[&](){
        auto a=actions[i++];
        auto ticket=ch.reserve(ch.snapshot(),a);
        if(change_top) ui::top.reset();
        if(ticket) ch.receive(ticket);
    };
''' + loop + r'''
    check(!ch.active(),"closed when loop ends");
    ui::top.reset();
}
int main(){
    Chooser n;run(n,{action::next});
    check(n.pos==2&&!n.selections&&!n.moves.isCancel,"Next cycles without committing");
    check(n.top_prompt=="target" && n.have_beam && n.need_cursor_redraw && rays && redraws,"prompt, ray, redraw");
    Chooser p;run(p,{action::previous});check(p.pos==0&&!p.selections,"Previous");
    Chooser c;run(c,{action::next,action::previous,action::cancel,action::select});
    check(c.pos==1&&c.moves.isCancel&&!c.selections,"cancel ends without firing");
    Chooser s;run(s,{action::select,action::select});check(s.selections==1&&s.validations==1&&s.moves.isValid,"select once");
    Chooser w;w.valid=false;run(w,{action::select});
    check(w.selections==1&&w.moves.isCancel&&!w.moves.isValid,"refused warning stays cancelled");
    Chooser o;o.actual.override_cancel=true;run(o,{action::select});
    check(o.moves.isCancel&&!o.selections,"behaviour can override");
    Chooser l;l.just_looking=true;run(l,{action::select});
    check(l.selections==1&&!l.validations,"look confirm differs from Space");
    Chooser b;run(b,{action::next,action::next});check(b.pos==2,"bounds restored");
    check(calls==11 && prompts==calls && flushes==calls && !maps,"existing prompt and flush, no map click");
    Chooser hidden;crawl_state.invisible_targeting=true;run(hidden,{action::select});crawl_state.invisible_targeting=false;
    check(!hidden.selections,"no invisible activation");
    Chooser covered;run(covered,{action::select},true);check(!covered.selections,"covered chooser");
    Chooser map;View view(map);ui::MouseEvent e;e.t=ui::Event::Type::MouseDown;e.hit=0;
    view.on_event(e);check(!map.selections,"outside map must not confirm old target");
    e.hit=1;view.on_event(e);check(map.selections==1,"direct map tap");
    Chooser key;View k(key);ui::KeyEvent space;space.t=ui::Event::Type::KeyDown;space.value=' ';
    k.on_event(space);check(key.moves.isCancel,"keyboard Space behaviour retained");
    if(errors){fprintf(stderr,"%d failures across %d checks\n",errors,checks);return 1;}
    printf("PASS %d target checks including cycle, cancel, warning refusal, behaviour and map taps\n",checks);
}
'''
with tempfile.TemporaryDirectory(prefix="aim-chooser-") as tmp:
    source = Path(tmp) / "chooser.cc"
    source.write_text(program)
    exe = source.with_suffix("")
    subprocess.run(["clang++", "-std=c++14", "-I", str(game), str(source),
                    "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True, timeout=10)
