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
select = extract("    case CMD_TARGET_SELECT:", "\n#ifdef USE_TILE",
                 "bool direction_chooser::process_command")
stock_select = extract("bool direction_chooser::select(bool ", "bool direction_chooser::pickup_item").replace("direction_chooser::", "")
stock_path = extract("void direction_chooser::toggle_beam()", "bool direction_chooser::looking_at_you").replace("direction_chooser::", "")
program = r'''
#include <algorithm>
#include <deque>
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
    CMD_TARGET_CANCEL, CMD_TARGET_SELECT, CMD_TARGET_MOUSE_MOVE, CMD_TARGET_MOUSE_SELECT, CMD_TARGET_SELECT_FORCE,
    CMD_TARGET_SELECT_ENDPOINT, CMD_TARGET_SELECT_FORCE_ENDPOINT,
    CMD_TARGET_DESCRIBE, CMD_TARGET_FULL_DESCRIBE, CMD_TARGET_HELP, CMD_TARGET_EXCLUDE,
    CMD_TARGET_TOGGLE_BEAM, CMD_TARGET_FIND_YOU, CMD_TARGET_GET,
    CMD_TARGET_FIND_TRAP, CMD_TARGET_FIND_PORTAL, CMD_TARGET_FIND_ALTAR, CMD_TARGET_FIND_UPSTAIR,
    CMD_TARGET_FIND_DOWNSTAIR, CMD_TARGET_CYCLE_QUIVER_BACKWARD, CMD_TARGET_CYCLE_QUIVER_FORWARD,
    CMD_TARGET_CYCLE_BEAM, CMD_TARGET_OBJ_CYCLE_BACK, CMD_TARGET_OBJ_CYCLE_FORWARD,
    CMD_TARGET_SELECT_ACTION, CMD_TARGET_DIR_DOWN, CMD_TARGET_DIR_UP, CMD_TARGET_DIR_RIGHT,
    CMD_TARGET_DIR_LEFT, CMD_TARGET_DIR_UP_LEFT, CMD_TARGET_DIR_UP_RIGHT,
    CMD_TARGET_DIR_DOWN_LEFT, CMD_TARGET_DIR_DOWN_RIGHT };
enum { DIR_NONE, DIR_TARGET, DIR_ENFORCE_RANGE, MSGCH_EXAMINE_FILTER, MEL_ITEM,
       MF_SINGLESELECT=8, MF_ARROWS_SELECT=16, KMC_CONFIRM=27 };
void mprf(int,const char*){}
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
static deque<string> picks;
static vector<string> displayed;
static bool known=false,interrupt=false,replaceView=false;
static command_type dispatched=CMD_NO_CMD;
struct MenuEntry {
    string name;
    MenuEntry(string text,int,int,int):name(text){}
};
struct Menu {
    vector<MenuEntry*> rows;
    int focus=-1;
    Menu(int flags,const char*,int mode) {
        check(mode==KMC_CONFIRM && (flags&MF_SINGLESELECT),"guarded single row");
    }
    ~Menu(){for(auto r:rows)delete r;}
    void set_more(string){}
    void add_entry(MenuEntry* row){rows.push_back(row);}
    void set_hovered(int i){focus=i;}
    vector<MenuEntry*> show(){
        check(focus==0&&rows.size()<=5&&rows.front()->name.find("Back")==0,"back first and short");
        check(!revival_aim::context().active(),"no live gesture lease under popup");
        displayed.clear();
        for(auto r:rows)displayed.push_back(r->name);
        if(picks.empty())return {};
        string pick=picks.front();picks.pop_front();
        if(interrupt)crawl_state.seen_hups=1;
        if(replaceView)ui::top.reset();
        if(pick=="dismiss")return {};
        for(auto r:rows)if(pick==r->name)return {r};
        check(false,("missing row "+pick).c_str());return {};
    }
};
bool offered(string label){return find(displayed.begin(),displayed.end(),label)!=displayed.end();}
bool in_bounds(int){return true;}
struct Knowledge {bool item(){return known;}};
struct {Knowledge map_knowledge(int){return {};}} env;
struct Fire {
    bool allow=true;
    bool targeter_handles_key(command_type c)const {
    if(!allow)return false;
    return c==CMD_TARGET_SELECT_ACTION||c==CMD_TARGET_CYCLE_QUIVER_BACKWARD
        ||c==CMD_TARGET_CYCLE_QUIVER_FORWARD;
}};
struct Behaviour {
    bool targetable=true;
    bool targeted()const{return targetable;}
    struct flag {
        bool explicit_path=false, value=true;
        bool is_bool()const{return explicit_path;}
        operator bool()const{return value;}
    } needs_path;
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
    bool within=true,allow_shift_dir=false;
    int restricts=DIR_TARGET, previews=0;
    bool in_range(int)const{return within;}
    struct {bool isValid=false,isCancel=false,isEndpoint=false,isTarget=false;Fire* fire_context=nullptr;} moves;
    int target(){return pos;}
    void set_target(int p){pos=p;}
    void cycle_target(int d){pos+=d;}
    void update_previous_target(){++selections;}
''' + stock_select + stock_path + r'''
    bool move_is_ok(){++validations;return valid;}
    bool process_command(command_type command){
        bool loop_done=false;
        dispatched=command;
        switch(command){
''' + select + commands + r'''
        case CMD_TARGET_TOGGLE_BEAM: toggle_beam();break;
        case CMD_TARGET_MOUSE_MOVE: ++previews;pos=2;break;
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
    Chooser n;n.actual.needs_path.explicit_path=true;run(n,{action::next});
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
    e.hit=1;view.on_event(e);
    check(map.selections==0&&map.previews==1&&map.pos==2&&view.is_alive(),"map tap only previews");
    view.activate_target(action::select);
    check(map.selections==1&&!view.is_alive(),"select after preview commits once");
    auto more=[](Chooser &q,deque<string> path,command_type expect){
        picks=path;displayed.clear();dispatched=CMD_NO_CMD;
        run(q,{action::more});
        check(picks.empty(),"all requested menu steps consumed");
        check(dispatched==expect,"exact command or no action");
    };
    Chooser q;more(q,{"Back to aiming"},CMD_NO_CMD);
    check(q.pos==1&&!q.moves.isCancel&&!q.selections&&!offered("Actions and help"),"Back leaves targeting open");
    more(q,{"Examine square"},CMD_TARGET_DESCRIBE);
    more(q,{"Find target","Target list"},CMD_TARGET_FULL_DESCRIBE);
    more(q,{"Find target","More find options...","Centre on yourself"},CMD_TARGET_FIND_YOU);
    more(q,{"Find target","Find feature","Stairs","Downstairs"},CMD_TARGET_FIND_DOWNSTAIR);
    more(q,{"Find target","Back","Targeting help"},CMD_TARGET_HELP);
    more(q,{"Find target","dismiss"},CMD_NO_CMD);
    check(!offered("Mark for pickup"),"no undiscovered items");
    known=true;more(q,{"Find target","Mark for pickup"},CMD_TARGET_GET);
    known=false;more(q,{"Aim options","dismiss"},CMD_NO_CMD);
    check(!offered("Straight line...")&&!offered("Beyond range..."),"restrict aim actions");
    Chooser path;path.actual.needs_path.explicit_path=true;path.needs_path=path.show_beam=true;
    more(path,{"Aim options","Hide path"},CMD_TARGET_TOGGLE_BEAM);
    check(!path.show_beam&&!path.selections,"hide beam without committing");
    run(path,{action::next});
    check(!path.show_beam&&path.pos==2,"explicit path stays hidden during cycle");
    more(path,{"Aim options","Show path"},CMD_TARGET_TOGGLE_BEAM);
    check(path.show_beam&&path.have_beam&&!path.selections,"show beam again");
    Chooser ordinary;
    ordinary.needs_path=ordinary.show_beam=true;
    more(ordinary,{"Aim options","Hide path"},CMD_TARGET_TOGGLE_BEAM);
    check(!ordinary.show_beam&&!ordinary.selections,"default path hidden");
    run(ordinary,{action::next});
    check(!ordinary.show_beam&&ordinary.pos==2,"default path stays hidden during cycle");
    more(ordinary,{"Aim options","Show path"},CMD_TARGET_TOGGLE_BEAM);
    check(ordinary.show_beam&&ordinary.have_beam&&!ordinary.selections,"default path shown again");
    Chooser noBeam;noBeam.actual.needs_path.explicit_path=true;noBeam.actual.needs_path.value=false;more(noBeam,{"Aim options","dismiss"},CMD_NO_CMD);
    check(!offered("Hide path")&&!offered("Show path"),"no path control for non-beam actions");
    Chooser end;more(end,{"Aim options","Select as endpoint"},CMD_TARGET_SELECT_ENDPOINT);
    check(end.selections==1&&end.moves.isEndpoint&&end.validations==1,"endpoint validates once");
    Chooser forced;forced.within=false;forced.valid=false;
    more(forced,{"Aim options","Beyond range...","Endpoint beyond range"},CMD_TARGET_SELECT_FORCE_ENDPOINT);
    check(forced.moves.isEndpoint&&forced.moves.isCancel&&!forced.moves.isValid,"force preserves refusal");
    Chooser distant;distant.within=false;
    more(distant,{"Aim options","Beyond range...","Select beyond range"},CMD_TARGET_SELECT_FORCE);
    check(distant.selections==1&&!distant.moves.isEndpoint&&distant.validations==1,"ranged selection without endpoint");
    Chooser enforced;enforced.within=false;enforced.restricts=DIR_ENFORCE_RANGE;
    more(enforced,{"Aim options","dismiss"},CMD_NO_CMD);
    check(!offered("Beyond range...")&&!offered("Select as endpoint")&&!enforced.selections,"no forced leap");
    Chooser line;line.allow_shift_dir=true;line.restricts=DIR_NONE;
    more(line,{"Aim options","Straight line...","Cardinal direction","West"},CMD_TARGET_DIR_LEFT);
    more(line,{"Aim options","Straight line...","Diagonal direction","Southeast"},CMD_TARGET_DIR_DOWN_RIGHT);
    Chooser look;look.just_looking=true;more(look,{"Cycle exclusion"},CMD_TARGET_EXCLUDE);
    check(!offered("Aim options"),"look actions separate");
    known=true;more(look,{"Find target","Travel for pickup"},CMD_TARGET_GET);known=false;
    Fire fire;Chooser f;f.moves.fire_context=&fire;f.actual.targetable=false;
    more(f,{"dismiss"},CMD_NO_CMD);check(!offered("Aim options"),"untargeted action");
    more(f,{"Actions and help","Choose action"},CMD_TARGET_SELECT_ACTION);
    more(f,{"Actions and help","Previous action"},CMD_TARGET_CYCLE_QUIVER_BACKWARD);
    more(f,{"Actions and help","Next action"},CMD_TARGET_CYCLE_QUIVER_FORWARD);
    fire.allow=false;
    more(f,{"dismiss"},CMD_NO_CMD);
    check(!offered("Actions and help")&&offered("Targeting help"),"ammo-only cycler hides quiver actions");
    interrupt=true;more(q,{"Examine square"},CMD_NO_CMD);interrupt=false;crawl_state.seen_hups=0;
    replaceView=true;more(q,{"Examine square"},CMD_NO_CMD);replaceView=false;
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
