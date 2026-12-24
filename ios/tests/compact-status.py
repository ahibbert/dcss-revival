#!/usr/bin/env python3
"""Host regression for compact iOS status lights and their hit areas."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
source = (root / "crawl-ref/source/output.cc").read_text()


def definition(text, signature):
    start = text.index(signature)
    opening = text.index("{", start)
    depth = 0
    for i in range(opening, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    raise AssertionError("unterminated definition: " + signature)


first = source.index("static void _print_status_lights(")
lights = source[first:source.index("static void _draw_wizmode_flag(", first)]
record = definition(source, "static void _record_status_light(")
hit_test = definition(source, "int status_light_at(")
small_start = source.index("    if (_revival_stats_compact())", source.index("void print_stats()"))
compact_branch = definition(source[small_start:], "if (_revival_stats_compact())")

program = r'''
#include <algorithm>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <cassert>
#include <string>
#include <vector>
using namespace std;
#define REVIVAL_IOS 1
#define USE_TILE_LOCAL 1
enum {LIGHTGREY=7,GOTO_STAT=1,MUT_HP_CASTING=1};
struct formatted_string {
 string value; int colour;
 formatted_string(string s="",int c=LIGHTGREY):value(s),colour(c){}
 int width()const{return (int)value.size();}
 char operator[](int i)const{return value.at(i);}
 void display(int start=-1,int count=-1)const;
};
struct status_light {status_light(formatted_string s,int n=-1):text(s),status(n){}
 formatted_string text; int status;};
struct status_light_area {int x,y,width,status;};
static vector<status_light_area> _status_light_areas;
static int cursor_x=0,cursor_y=0, clears=0, hp_calls=0,mp_calls=0;
static vector<string> screen;
struct {struct {int x=26,y=5;} hudsz; struct {int x=0,y=0;} hudp;} crawl_view;
static bool hp_casting=false;
struct {bool redraw_status_lights=true,redraw_hit_points=true,redraw_magic_points=true;
 bool redraw_title=true,redraw_armour_class=true,redraw_evasion=true,redraw_doom=true,
 redraw_contam=true,redraw_experience=true,redraw_noise=true,wield_change=true,
 gear_change=true,redraw_quiver=true; struct {void init(bool){}} redraw_stats;
 bool has_mutation(int){return hp_casting;}} you;
static vector<status_light> active_lights;
bool _is_using_small_layout(){return false;}
bool _revival_stats_compact(){return true;}
vector<status_light> _get_status_lights(){return active_lights;}
int wherex(){return cursor_x;}
int wherey(){return cursor_y;}
void textcolour(int){}
void clear_to_end_of_line(){++clears;for(int x=cursor_x;x<(int)screen[cursor_y].size();++x)screen[cursor_y][x]=' ';}
void gotoxy(int x,int y){
 assert(x>=1&&x<=crawl_view.hudsz.x&&y>=1&&y<=crawl_view.hudsz.y);
 cursor_x=x-1;cursor_y=y-1;
}
#define CGOTOXY(x,y,where) gotoxy((x),(y))
#define NOWRAP_EOL_CPRINTF(...) CPRINTF(__VA_ARGS__)
void CPRINTF(const char *fmt,...){char b[128];va_list a;va_start(a,fmt);vsnprintf(b,sizeof b,fmt,a);va_end(a);
 assert(cursor_x+strlen(b)<=screen.at(cursor_y).size());
 for(const char *p=b;*p&&cursor_x<(int)screen[cursor_y].size();++p)screen[cursor_y][cursor_x++]=*p;}
void formatted_string::display(int start,int count)const {
 if(start==0&&count==0)return;
 int begin=start<0?0:start;int end=count<0?(int)value.size():min((int)value.size(),begin+count);
 assert(cursor_x+end-begin<=(int)screen.at(cursor_y).size());
 for(int i=begin;i<end&&cursor_x<(int)screen[cursor_y].size();++i)screen[cursor_y][cursor_x++]=value[i];
}
'''
program += "\n" + record + "\n" + hit_test + "\n" + lights
program += r'''
void _print_stats_hp(int x,int y){assert(x==1&&y==1);++hp_calls;}
void _print_stats_mp(int x,int y){assert(x==1&&y==2);++mp_calls;}
void run_compact_stats(){
''' + compact_branch + r'''
}

void surface(int width){
    crawl_view.hudsz.x=width;
    screen.assign(5,string(width,' '));
}
string line(int y){
    string text=screen.at(y-1);
    return text.substr(0,text.find_last_not_of(' ')+1);
}
void refresh(){
    you.redraw_status_lights=you.redraw_hit_points=you.redraw_magic_points=true;
    hp_calls=mp_calls=0;
    run_compact_stats();
    assert(hp_calls==1&&mp_calls==!hp_casting&&!you.redraw_status_lights);
}
int main(){
    int checks=0,failures=0;
    auto check=[&](bool ok,const char *why){
        ++checks;
        if(!ok&&++failures<=10)fprintf(stderr,"FAIL %s [%s][%s][%s]\n",why,
            line(3).c_str(),line(4).c_str(),line(5).c_str());
    };
    vector<string> names={"Conf","Tele","Slow","-Blink","-Berserk","Exh","-Word","-DDoor",
                          "Might","Brill","Pois","Touch","Corona","Fire","Corr (8)"};
    for(int i=0;i<(int)names.size();++i)
        active_lights.emplace_back(formatted_string(names[i]),100+i);
    auto hits=[&](int visible){
        check((int)_status_light_areas.size()==visible,"number of named effects");
        int next=0;
        for(const auto &area:_status_light_areas){
            const int index=area.status-100;
            check(index==next++,"stock order");
            check(area.y>=2&&area.y<5&&area.x>=0&&area.x+area.width<=crawl_view.hudsz.x,
                  "bounds");
            check(screen.at(area.y).substr(area.x,area.width)==names.at(index),"hit text");
            for(int x=area.x;x<area.x+area.width;x++)
                check(status_light_at(x,area.y)==area.status,"hit identity");
        }
    };
    surface(26);refresh();
    check(line(3)=="Conf Tele Slow -Blink"&&line(4)=="-Berserk Exh -Word -DDoor",
          "stock names and rows");
    check(line(5)=="Might Brill Pois Touch +3","exact count after 12 effects");
    hits(12);
    check(status_light_at(23,4)==-1&&status_light_at(24,4)==-1,"count is not a tooltip");
    surface(18);refresh();
    check(line(5)=="Exh -Word +8","last label yields room for count");
    hits(7);
    surface(9);refresh();
    check(line(3)=="Conf Tele"&&line(4)=="Slow"&&line(5)=="+12","multi-digit count");
    hits(3);
    surface(44);refresh();
    check(line(5)=="Corr (8)","all effects after rotation");
    hits(15);
    // Retiring the last full label crosses from nine to ten hidden
    // effects, so the indicator needs one more digit.
    surface(9);
    active_lights.clear();
    for(int i=0;i<15;i++)
        active_lights.emplace_back(formatted_string("Conf"),100+i);
    refresh();
    check(line(5)=="Conf +10"&&_status_light_areas.size()==5,"ten hidden");
    check(status_light_at(5,4)==-1&&status_light_at(7,4)==-1,"retired hit removed");
    active_lights.clear();
    refresh();
    check(line(3).empty()&&line(4).empty()&&line(5).empty(),"counter erased");
    surface(9);
    active_lights={status_light(formatted_string("Conf"),201),status_light(formatted_string("Corr"),202)};
    refresh();
    check(line(3)=="Conf Corr"&&status_light_at(8,2)==202,"last column and distinct names");
    active_lights.clear();refresh();
    check(line(3).empty()&&line(4).empty()&&line(5).empty(),"clears when effects expire");
    check(_status_light_areas.empty()&&status_light_at(8,2)==-1,"no stale hits");
    hp_casting=true;
    active_lights={status_light(formatted_string("Pois"),301)};
    refresh();
    check(line(2)=="Pois"&&status_light_at(0,1)==301,"HP casting has no MP row");
    if(failures){fprintf(stderr,"%d/%d failures\n",failures,checks);return 1;}
    printf("PASS %d compact status label, overflow, expiry and hit checks\n",checks);
}
'''

with tempfile.TemporaryDirectory(prefix="compact-status-") as tmp:
    path = Path(tmp) / "status.cc"
    exe = Path(tmp) / "status"
    path.write_text(program)
    subprocess.run(["clang++", "-std=c++14", "-fsanitize=address,undefined",
                    str(path), "-o", str(exe)], check=True)
    subprocess.run([str(exe)],check=True,timeout=10)
