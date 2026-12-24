#!/usr/bin/env python3
"""Exercise the production sidebar selector and its touch text remapping."""
from pathlib import Path
import subprocess
import tempfile

game = Path(__file__).resolve().parents[2] / "crawl-ref/source"
layout = (game / "tilesdl.cc").read_text()
output = (game / "output.cc").read_text()
start = layout.index("bool TilesFramework::is_using_small_layout()")
selector = layout[start:layout.index("#define ZOOM_INC ",start)]
start = output.index("enum touchui_states")
remap = output[start:output.index("static void _nowrap_eol_cprintf_touchui(",start)]
program = r'''
#include <algorithm>
#include <cassert>
#include <cstdio>
#include <string>
#include <vector>
#include <cstdarg>
using namespace std;
#define REVIVAL_IOS
enum class maybe_bool { no, yes, maybe };
struct { maybe_bool tile_use_small_layout=maybe_bool::maybe; } Options;
bool s_revival_phone_ui=false;
struct Font { int size=9; int char_width()const{return size;} };
struct TilesFramework {
    bool m_map_mode_enabled=false,m_revival_layout_bag_open=false;
    struct { int x=667,y=375; } m_windowsz;
    Font font; Font *m_stat_font=&font,*m_msg_font=&font;
    bool revival_portrait(){return s_revival_phone_ui&&m_windowsz.x<m_windowsz.y;}
    bool is_using_small_layout();
} tiles;
bool _is_using_small_layout(){return tiles.is_using_small_layout();}
struct { struct {int y=5;} hudsz; } crawl_view;
bool _low_vertical_space(){return crawl_view.hudsz.y<32;}
enum GotoRegion { GOTO_CRT, GOTO_STAT };
struct {string your_name="Test Hero";} you;
string rendered;
string vmake_stringf(const char *fmt,va_list args){
    char buf[128];vsnprintf(buf,sizeof(buf),fmt,args);return buf;
}
void cprintf(const char *fmt,...){
    va_list args;va_start(args,fmt);rendered+=vmake_stringf(fmt,args);va_end(args);
}
void trim_string(string&){}
string _level_description_string_hud(){return "D:1";}
vector<string> split_string(const string&,const string&){return {"D","1"};}
int col,row;
void cgotoxy(int x,int y,GotoRegion){col=x;row=y;}
''' + selector + remap + r'''
int main(){
    int checks=0,errors=0;
    auto check=[&](bool ok,const char *why){
        ++checks;
        if(!ok&&++errors<=6)fprintf(stderr,"FAIL %s %dx%d panel %d mapped to %d,%d state %x\n",
            why,tiles.m_windowsz.x,tiles.m_windowsz.y,crawl_view.hudsz.y,col,row,(int)TOUCH_UI_STATE);
    };
    s_revival_phone_ui=true;
    for(auto mode:{maybe_bool::maybe,maybe_bool::yes,maybe_bool::no})
    for(auto w:{320,568,667,812,844,932})
    for(auto size:{7,9,11})
    for(bool bag:{false,true}){
        Options.tile_use_small_layout=mode;
        tiles.m_windowsz={w,w==320?568:375};
        tiles.m_revival_layout_bag_open=bag;
        tiles.font.size=size;
        auto check_vitals=[&](int start){
            for(int i=0;i<2;++i){
                rendered.clear();
                _cgotoxy_touchui(1,start+i,GOTO_STAT);
                _cprintf_touchui(i?"Magic:  ":"Health: ");
                _cprintf_touchui("%d",i?0:1);
                _cprintf_touchui("/%d",i?17:35);
                check(rendered==(i?"Magic:  0/17":"Health: 1/35"),"vital values");
            }
        };
        crawl_view.hudsz.y=5;check_vitals(1);
        for(int y=1;y<=5;++y){
            _cgotoxy_touchui(1,y,GOTO_STAT);
            check(col==1&&row==y&&TOUCH_UI_STATE==TOUCH_S_INIT,"compact row");
        }
        crawl_view.hudsz.y=13;check_vitals(3);
        for(int y:{3,4,12,13}){
            _cgotoxy_touchui(1,y,GOTO_STAT);
            check(col==1&&row==y&&TOUCH_UI_STATE==TOUCH_S_INIT,"expanded row");
        }
    }
    s_revival_phone_ui=false;tiles.m_revival_layout_bag_open=false;
    tiles.m_windowsz={1024,768};tiles.font.size=9;
    Options.tile_use_small_layout=maybe_bool::maybe;
    check(!tiles.is_using_small_layout(),"wide tablet");
    Options.tile_use_small_layout=maybe_bool::yes;
    check(tiles.is_using_small_layout(),"non-phone layout setting");
    tiles.m_map_mode_enabled=true;
    check(!tiles.is_using_small_layout(),"map has its own controls");
    if(errors){fprintf(stderr,"%d/%d routing errors\n",errors,checks);return 1;}
    printf("PASS %d phone stat row, rotation, bag and non-phone routing checks\n",checks);
}
'''
with tempfile.TemporaryDirectory(prefix="stat-routing-") as directory:
    src=Path(directory)/"route.cc"
    src.write_text(program)
    exe=src.with_suffix("")
    subprocess.run(["clang++","-std=c++14",str(src),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=10)
