#!/usr/bin/env python3
"""Exercise the real depth prompt, key filter, parser and command loop with simulated taps."""
from pathlib import Path
import subprocess
import tempfile

tests = Path(__file__).resolve().parent
game = tests.parents[1] / "crawl-ref" / "source"
s = (game / "travel.cc").read_text()
touch = (game / "revival-touch-target.h").read_text()
touch = touch[touch.index("struct revival_touch_target_state"):touch.rindex("#endif\n#endif")]
display = (tests / "touch-display.h").read_text().replace(
    "int key()const{return CK_ESCAPE;}", "int value; int key()const{return value;}")
def section(a, b):
    begin = s.index(a)
    return s[begin:s.index(b, begin)]
depth = section("static keyfun_action _travel_depth_keyfilter(", "static level_pos _find_entrance(")
depth += section("static level_pos _parse_travel_target(", "level_pos prompt_translevel_target(")
program = display + touch + r'''
#include <climits>
#include <deque>
#include <cstring>
#define CONTROL(x) ((x)&31)
enum {BRANCH_DUNGEON=0,MSGCH_PROMPT,KEYFUN_BREAK,KEYFUN_PROCESS};
using keyfun_action=int;
struct level_id {
    int branch,depth;
    level_id(int b=0,int d=1):branch(b),depth(d){}
    bool is_valid()const{return depth>0;}
};
struct level_pos {
    level_id id;
    struct {int x=-1,y=-1;} pos;
    level_pos(level_id l):id(l){}
};
level_pos level_target(level_id(1,8));
struct {const char *longname;} branches[]={{"Dungeon"},{"Lair"},{"Temple"}};
int help,reads,calls,checks,failures;
struct msgwin_temporary_mode{};
void clear_messages(){}
void msgwin_clear_temporary(){}
void mprf(int,const char*,...){}
bool single_level_branch(int b){return b==2;}
void trim_string(string&){}
string _get_trans_travel_dest(const level_pos &p,bool skip=false){
    return (skip?string():string(branches[p.id.branch].longname)+":")+to_string(p.id.depth);
}
int _get_nearest_level_depth(int){return 3;}
level_pos _find_entrance(const level_pos&){
    level_pos t(level_id(0,5));t.pos.x=14;t.pos.y=22;return t;
}
level_id find_up_level(level_id id,bool parent=false){
    if(parent)return level_id(0,4);
    return level_id(id.branch,id.depth-1);
}
level_id find_down_level(level_id id){return level_id(id.branch,id.depth+1);}
level_id find_deepest_explored(level_id id){return level_id(id.branch,9);}
void show_interlevel_travel_depth_help(){++help;}
void redraw_screen(){}
void update_screen(){}
bool key_is_escape(int k){return k==CK_ESCAPE;}
int cancellable_get_line(char *buf,int,void*,int(*)(int&),string,string){
    ++reads;buf[0]=0;return CK_ESCAPE;
}
void check(bool ok,const char* name){++checks;if(!ok){fprintf(stderr,"FAIL %s\n",name);++failures;}}
deque<string> steps;
vector<string> shown;
namespace ui {
shared_ptr<Widget> current;
shared_ptr<Widget> top_layout(){return current;}
void run_layout(shared_ptr<Popup> popup,const bool& done){
    ++calls;
    auto parent=current;current=popup;
    while(!done&&!crawl_state.seen_hups){
        assert(!steps.empty());
        auto step=steps.front();steps.pop_front();
        auto &box=*popup->children.front();
        shown.push_back(box.children.front()->label);
        if(step=="HUP"){crawl_state.seen_hups=true;break;}
        if(step=="Swap"){gesture(box,"Go");current=make_shared<Widget>();return;}
        if(step[0]=='#'){popup->key(KeyEvent{stoi(step.substr(1))});continue;}
        auto pos=step.find('/');
        gesture(box,step.substr(0,pos),pos==string::npos?"tap":step.substr(pos+1));
    }
    current=parent;
}
}
''' + depth + r'''
int main(){
    auto run=[&](deque<string> input,int branch=1,bool remember=true){
        steps=input;shown.clear();calls=0;crawl_state.seen_hups=false;ui::current.reset();
        auto target=_prompt_travel_depth(level_id(branch),remember);
        check(steps.empty(),"all gestures consumed without premature submission");
        return target;
    };
    auto defaults=run({"Go"});
    if(reads){fprintf(stderr,"FAIL travel depth requires keyboard line input\n");return 1;}
    check(defaults.id.depth==8&&calls==1,"remembered depth");
    check(run({"Go"},1,false).id.depth==3,"nearest default");
    check(run({},2).id.depth==1&&calls==0,"single level branch skips prompt");
    check(run({"1","3","Erase","2","Go"}).id.depth==12,"manual digits and erase");
    check(run({"2","Erase","Erase","Go"}).id.depth==8,"erase to default");
    for(int digit=1;digit<=9;digit++)
        check(run({to_string(digit),"Go"}).id.depth==digit,"all digit buttons");
    auto entrance=run({"0","Go"});
    check(entrance.id.branch==0&&entrance.id.depth==5&&entrance.pos.x==14,"zero keeps entrance coordinates");
    for(auto item:vector<pair<string,int>>{{"Up",7},{"Down",9},{"Parent",4},
            {"Deepest",9},{"Entrance",5},{"Help",8}}){
        auto t=run({"More",item.first,"Go"});
        check(t.id.depth==item.second&&calls==3,"navigation returns to confirmation");
        check(run({"More",item.first,"Cancel"}).id.depth==0,"cancel after navigation");
    }
    check(help==2,"stock help");
    check(run({"4","More","Down","Go"}).id.depth==5,"typed depth plus navigation");
    check(run({"1","More","Numbers","2","Go"}).id.depth==12,"keep input across pages");
    check(run({"5","Cancel"}).id.depth==0,"explicit cancellation");
    check(run({"3","HUP"}).id.depth==0,"interruption");
    check(run({"1","2","Swap"}).id.depth==0,"parent replacement after digits");
    check(run({"4","More","HUP"}).id.depth==0,"interrupted navigation with input");
    check(run({"1","2","More","Numbers","Cancel"}).id.depth==0
          &&shown.back()=="Travel to Lair 12","value survives page change");
    check(run({"0","Cancel"}).id.depth==0&&shown.back()=="Travel to Lair entrance",
          "entrance label before committing");
    check(run({"More","Parent","Cancel"}).id.depth==0&&shown.back()=="Travel to Dungeon:4",
          "branch changes visible before confirmation");
    for(string how:{"drag","orphan","right","reflow"})
        check(run({"Go/"+how,"6/"+how,"Cancel"}).id.depth==0,"mismatched releases");
    check(run({"#49","#50","#8","#52","#13"}).id.depth==14,"keyboard input and backspace");
    check(run({"#27"}).id.depth==0,"keyboard Escape");
    check(run({"#60","#13"}).id.depth==7,"keyboard navigation");
    check(run({"#112","#13"}).id.depth==4,"stock p alias");
    for(auto shortcut:vector<pair<int,int>>{{'>',9},{'-',4},{'$',9},{'^',5},{'?',8},{CONTROL('P'),4}})
        check(run({"#"+to_string(shortcut.first),"#13"}).id.depth==shortcut.second,
              "special key still navigates before confirmation");
    check(!reads,"no keyboard line prompt");
    printf("PASS %d travel depth, input, navigation and cancellation checks\n",checks);
    return failures?1:0;
}
'''
with tempfile.TemporaryDirectory(prefix="depth-touch-") as tmp:
    src = Path(tmp) / "depth.cc"
    exe = Path(tmp) / "depth"
    src.write_text(program)
    subprocess.run(["clang++", "-std=c++17", "-DREVIVAL_IOS", "-DUSE_TILE_LOCAL",
                    "-fsanitize=address", str(src), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
