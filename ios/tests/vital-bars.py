#!/usr/bin/env python3
"""Run the HP/MP text and bar writers against a retained tile text grid."""
from pathlib import Path
import subprocess
import tempfile

game=Path(__file__).resolve().parents[2]/"crawl-ref/source"
source=(game/"output.cc").read_text()
def section(a,b):
    start=source.index(a)
    return source[start:source.index(b,start)]
bars=section("class colour_bar\n","static colour_bar Noise_Bar")
bars=bars[:bars.rindex("#ifdef USE_TILE_LOCAL")]
digits=section("static int _count_digits(","static const equipment_slot")
writers=section("static void _print_stats_mp(int x, int y)\n{","static short _get_stat_colour")
player=(game/"player.cc").read_text()
real_mp=player[player.index("int get_real_mp(bool include_items)\n{"):player.index("/// Does the player currently regenerate hp?")]
program=r'''
#include <cstdio>
#include <cassert>
#include <cstdarg>
#include <string>
#include <vector>
#include <algorithm>
using namespace std;
#define REVIVAL_IOS
#define USE_TILE_LOCAL
#define ASSERT assert
#define TAG_MAJOR_VERSION 34
enum {BLACK=0,BLUE,GREEN,LIGHTBLUE,LIGHTGREEN,YELLOW,RED,DARKGREY,LIGHTGREY,WHITE,
      HUD_CAPTION_COLOUR,HUD_VALUE_COLOUR,GOTO_STAT,MUT_HP_CASTING,SP_DEEP_DWARF};
enum {SK_SPELLCASTING,SK_INVOCATIONS,MUT_HIGH_MAGIC,MUT_LOW_MAGIC,
      RING_MAGICAL_POWER,ARTP_MAGICAL_POWER,ATTR_DIVINE_VIGOUR,OBJ_WEAPONS,SPWPN_ANTIMAGIC};
struct {
    int experience_level=1,mp_max_adj=0,attribute[ATTR_DIVINE_VIGOUR+1]={0},low_magic=0;
    int skill(int,int,bool,bool)const{return 0;}
    int get_mutation_level(int id)const{return id==MUT_LOW_MAGIC?low_magic:0;}
    int wearing_jewellery(int)const{return 0;}
    int scan_artefacts(int)const{return 0;}
    bool wearing_ego(int,int)const{return false;}
    int hp=1,hp_max=35,magic_points=5,max_magic_points=5,num_turns=0,species=0;
    bool redraw_hit_points=true,redraw_magic_points=true;
    bool has_mutation(int)const{return false;}
} you;
struct {vector<pair<int,int>> hp_colour={{35,YELLOW},{15,RED}},mp_colour={{25,YELLOW}};} Options;
struct {struct {int x=26,y=5;} hudsz; struct {int x=1;} hudp;} crawl_view;
int cx,cy,colour=LIGHTGREY;
bool drain=false,boost=false;
bool _is_using_small_layout(){return false;}
bool _low_vertical_space(){return true;}
bool _boosted_hp(){return boost;}
bool _boosted_mp(){return boost;}
bool player_drained(){return drain;}
int get_real_hp(bool,bool current){return you.hp_max+(drain&&!current?10:0);}
namespace species {int get_mp_modifier(int){return 0;}}
struct Form {int max_mp_bonus() const{return 0;}} form;
Form *get_form(){return &form;}
int poison_survival(){return you.hp;}
struct Cell {char ch=' ';int colour=LIGHTGREY;};
Cell grid[14][72];
void CGOTOXY(int x,int y,int){cx=x-1;cy=y-1;assert(cx>=0&&cx<crawl_view.hudsz.x&&cy>=0&&cy<crawl_view.hudsz.y);}
int wherex(){return cx+1;}
void textcolour(int c){colour=c;}
void textbackground(int){}
void putwch(char c){assert(cx<crawl_view.hudsz.x);grid[cy][cx++]={c,colour};}
void clear_to_end_of_line(){for(int x=cx;x<crawl_view.hudsz.x;++x)grid[cy][x]={' ',colour};}
void CPRINTF(const char *f,...){
    char buf[96];va_list args;va_start(args,f);vsnprintf(buf,sizeof buf,f,args);va_end(args);
    for(char *p=buf;*p;++p)putwch(*p);
}
''' + real_mp + bars + digits + writers + r'''
int main(){
    int errors=0,checks=0;
    auto check=[&](bool ok,const char *what){
        ++checks;
        if(!ok&&++errors<=6)fprintf(stderr,"FAIL %s width=%d\n",what,crawl_view.hudsz.x);
    };
    for(int width:{26,42,65})for(int height:{5,13}){
        crawl_view.hudsz={width,height};
        int h=height==5?1:3,m=h+1;
        HP_Bar.reset();MP_Bar.reset();
        drain=boost=false;
        you.low_magic=0;
        you.magic_points=you.max_magic_points=get_real_mp(true);
        check(you.max_magic_points==1,"one starting MP");
        _print_stats_hp(1,h);_print_stats_mp(1,m);
        check(grid[h-1][8].ch=='1'&&grid[h-1][8].colour==RED,"critical HP");
        check(grid[m-1][8].ch=='1'&&grid[m-1][width-1].colour==BLUE*16,"full mana");
        you.low_magic=1;
        you.max_magic_points=get_real_mp(true);
        you.magic_points=min(you.magic_points,you.max_magic_points);
        check(you.max_magic_points==0,"Low Magic reaches zero");
        _print_stats_mp(1,m);
        check(grid[m-1][8].ch=='0'&&grid[m-1][10].ch=='0',"zero mana text");
        for(int i=18;i<width;++i)
            check(grid[m-1][i].colour<16,"zero maximum must erase existing mana bar");
        you.low_magic=0;
        you.max_magic_points=get_real_mp(true);
        _print_stats_mp(1,m);
        check(grid[m-1][8].colour==YELLOW&&grid[m-1][width-1].colour==DARKGREY*16,"empty mana");
        you.magic_points=1;
        _print_stats_mp(1,m);
        check(grid[m-1][width-1].colour==BLUE*16,"restored mana");
        you.magic_points=0;
        drain=true;
        _print_stats_hp(1,h);_print_stats_mp(1,m);
        check(grid[h-1][4].ch=='1'&&grid[h-1][4].colour==RED,"drained HP");
        check(grid[m-1][4].ch=='0'&&grid[m-1][4].colour==YELLOW,"drained mana");
        boost=true;
        _print_stats_hp(1,h);_print_stats_mp(1,m);
        check(grid[h-1][4].colour==LIGHTBLUE&&grid[m-1][4].colour==LIGHTBLUE,"boosted colours");
    }
    if(errors){fprintf(stderr,"%d/%d failures\n",errors,checks);return 1;}
    printf("PASS %d retained text, colour and HP/MP bar checks\n",checks);
}
'''
with tempfile.TemporaryDirectory(prefix="vitals-") as directory:
    src=Path(directory)/"vitals.cc"
    src.write_text(program)
    exe=src.with_suffix("")
    subprocess.run(["clang++","-std=c++14","-fsanitize=address,undefined","-fno-sanitize-recover=all",
                    str(src),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=10)
