#!/usr/bin/env python3
"""Host regression for terminal death, rescue, and dungeon exit outcomes."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
GAME = ROOT / "crawl-ref/source"


def block_after(text, marker):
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
    raise AssertionError(f"unterminated block: {marker}")


def main():
    ouch = (GAME / "ouch.cc").read_text()
    death = block_after(ouch, "void player_die(kill_method_type death_type, mid_t source, int dam,")
    real_death = block_after(ouch, "static bool _is_real_death(kill_method_type ktype)")
    stairs = (GAME / "stairs.cc").read_text()
    exit_block = block_after(stairs, "if (how == DNGN_EXIT_DUNGEON)\n    {")
    harness = r'''#include <iostream>
#include <cstring>
#include <string>
#include <vector>
using std::string; using std::vector;
using mid_t=int;
enum kill_method_type { KILLED_BY_MONSTER, KILLED_BY_QUITTING,
 KILLED_BY_WINNING, KILLED_BY_LEAVING, KILLED_BY_XOM, KILLED_BY_ZOT,
 KILLED_BY_DISINT };
enum { GOD_XOM=1, CMD_WIZARD=9, DIS_DEATH=0, DIS_SAVE_CHECKPOINTS=1,
 NOTE_DEATH=1, NOTE_LOSE_LIFE=2, MSG_YOU_DIE=3 };
int failures=0, clock_tick=0, retired=0, terminal_messages=0, retire_at=-1,
 first_terminal_at=-1, checkpoint_saves=0, postmortems=0, rescue_checks=0;
int escape_messages=0, endings=0, tutorial_exits=0;
struct TutorialExit {};
void check(bool ok,const string&name,const string&detail) {
 std::cout<<(ok?"PASS ":"FAIL ")<<name<<": "<<detail<<"\n"; if(!ok)++failures;
}
void retire_finished_game(){++retired;retire_at=++clock_tick;}
void terminal(const char*){++terminal_messages;if(first_terminal_at<0)first_terminal_at=++clock_tick;}
struct CrawlState { bool need_save=true,test=false,seen_hups=false,tutorial=false;
 bool disables[2]={false,false};
 int repeat_cmd=0,prev_cmd=0; bool god_acting=false; int acting_god=0;
 bool is_god_acting(){return god_acting;} int which_god_acting(){return acting_god;}
 vector<int> other_gods_acting(){return {}; } void cancel_cmd_all(){}
 bool game_is_tutorial(){return tutorial;} } crawl_state;
struct Player { int lives=0,deaths=0,hp=0,hp_max=10,depth=3; bool pending_revival=false;
 bool wizard=false,suppress_wizard=false,explore=false; string escaped_death_aux;
 kill_method_type escaped_death_cause=KILLED_BY_MONSTER; int penance[3]={0,0,0};
 void reset_escaped_death(){escaped_death_aux.clear();} } you;
bool death_disabled=false, xom_rescue=false, worship_xom=false, orb=false;
bool you_worship(int){return worship_xom;}
bool xom_saves_your_life(kill_method_type){++rescue_checks;return xom_rescue;}
struct scorefile_entry { kill_method_type type; scorefile_entry(int,int,kill_method_type t,const char*,bool,const char*):type(t){}
 enum { DDV_VERBOSE, DDV_NORMAL };
 int get_death_type()const{return type;} string death_description(int)const{return "death";}
 string long_kill_message()const{return "killed";} };
struct Note { template<class...T> Note(T...){} };
void take_note(Note,bool=false){} void mark_milestone(const char*,const char*){}
void stop_delay(bool){} void save_game(bool){++checkpoint_saves;}
void canned_msg(int){terminal("You die");} void xom_death_message(kill_method_type){}
void more(){} void _place_player_corpse(bool){} void activate_notes(bool){}
void _wizard_restore_life(){}
void dprf(const char*,...){}
void mpr(const char*s){
 if (string(s)=="You have escaped!") ++escape_messages;
 terminal(s);
}
string lowercase_first(string s){return s;}
void _print_endgame_messages(scorefile_entry&){++postmortems;terminal("postmortem");}
void end_game(scorefile_entry&){++endings;terminal("end_game");}
void tutorial_death_message(){terminal("tutorial death");}
[[noreturn]] void screen_end_game(const char*,int){++tutorial_exits;terminal("tutorial end");throw TutorialExit{};}
namespace game_exit { enum { quit=0 }; }
bool yesno(const char*,bool,int){return false;}
''' + real_death + "\n" + r'''
void player_die(kill_method_type,mid_t=0,int=0,const char * =nullptr,const char * =nullptr);
''' + death + r'''
enum dungeon_feature_type { DNGN_EXIT_DUNGEON=77 };
bool player_has_orb(){return orb;}
void run_exit(dungeon_feature_type how){
''' + exit_block + r'''
}
void reset(){clock_tick=retired=terminal_messages=postmortems=rescue_checks=checkpoint_saves=0;
 retire_at=first_terminal_at=-1;you=Player{};crawl_state=CrawlState{};xom_rescue=worship_xom=orb=false;}
void run(const string&name,const string&kind,bool ios){
 reset();
 escape_messages=endings=tutorial_exits=0;
 bool should_retire=false;
 try {
 if(kind=="final") should_retire=true;
 else if(kind=="win"||kind=="leave"){should_retire=true;orb=kind=="win";run_exit(DNGN_EXIT_DUNGEON);}
 else if(kind=="quit"){should_retire=true;you.lives=2;player_die(KILLED_BY_QUITTING,0,0,nullptr,nullptr);}
 else if(kind=="tutorial"){should_retire=true;crawl_state.tutorial=true;player_die(KILLED_BY_MONSTER,0,0,nullptr,nullptr);}
 else if(kind=="spare"){you.lives=1;player_die(KILLED_BY_MONSTER,0,0,nullptr,nullptr);}
 else if(kind=="xom"){xom_rescue=true;player_die(KILLED_BY_MONSTER,0,0,nullptr,nullptr);}
 else if(kind=="wizard"){you.wizard=true;player_die(KILLED_BY_MONSTER,0,0,nullptr,nullptr);}
 else if(kind=="disabled"){crawl_state.disables[DIS_DEATH]=true;player_die(KILLED_BY_MONSTER,0,0,nullptr,nullptr);}
 if(kind=="final")player_die(KILLED_BY_MONSTER,0,0,nullptr,nullptr);
 } catch (const TutorialExit&) {}
 bool should=ios&&should_retire;
 bool ok=retired==(should?1:0) && (!should || (retire_at>=0 && first_terminal_at>retire_at));
 if(kind=="spare")ok=ok&&you.pending_revival&&checkpoint_saves==1&&postmortems==0;
 if(kind=="xom")ok=ok&&rescue_checks==1&&postmortems==0;
 if(kind=="wizard")ok=ok&&postmortems==0;
 if(kind=="disabled")ok=ok&&postmortems==0;
 if(kind=="tutorial") ok=ok&&tutorial_exits==1&&postmortems==0&&endings==0;
 else if(should_retire) ok=ok&&postmortems==1&&endings==1;
 else ok=ok&&endings==0;
 ok=ok&&escape_messages==((kind=="win"||kind=="leave")?1:0);
 check(ok,(ios?"iOS ":"ordinary ")+name,"retired="+std::to_string(retired)+" terminal="+std::to_string(terminal_messages)+" retire_at="+std::to_string(retire_at)+" first_terminal="+std::to_string(first_terminal_at)+" checkpoint="+std::to_string(checkpoint_saves)+" pending="+std::to_string(you.pending_revival));
}
int main(){
''' + r'''
#ifdef REVIVAL_IOS
 constexpr bool ios=true;
#else
 constexpr bool ios=false;
#endif
 {
  run("final death","final",ios);run("winning with orb","win",ios);
  run("leaving without orb","leave",ios);run("confirmed quit with lives","quit",ios);
  run("tutorial death","tutorial",ios);run("spare life","spare",ios);
  run("Xom rescue","xom",ios);run("wizard refusal","wizard",ios);
  run("death disabled","disabled",ios);
 }
 std::cout<<"RESULT failures="<<failures<<"\n";return failures?1:0;
}
'''
    with tempfile.TemporaryDirectory(prefix="terminal-outcomes-") as td:
        cpp = Path(td) / "terminal.cpp"
        cpp.write_text(harness)
        for name, flags in (("ordinary", ["-DWIZARD"]),
                            ("REVIVAL_IOS", ["-DWIZARD", "-DREVIVAL_IOS=1"])):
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


if __name__ == "__main__":
    main()
