#!/usr/bin/env python3
"""Exercise zoom and the centered tile grid with rendered-height and overlay constraints."""
from pathlib import Path
import subprocess
import tempfile

game=Path(__file__).resolve().parents[2]/"crawl-ref/source"
source=(game/"tilesdl.cc").read_text()

def section(first,last,after=""):
    start=source.index(first,source.index(after))
    return source[start:source.index(last,start)]

geometry=section("static int round_up_to_multiple(", "/**\n * Calculates and sets")
scale=section("    const fixedp<> scale = m_map_mode_enabled", "    const revival_bag_layout::usable_area", "void TilesFramework::do_layout()")
layout=section("    m_revival_dungeon_top = revival_top;", "    // Resize and place the message window.")
zoom=section("#define ZOOM_INC ", "void TilesFramework::deactivate_tab()")
program=r'''
#include <cassert>
#include <algorithm>
#include <cstdio>
#include "fixedp.h"
#include "RevivalAim.h"
using namespace std;
#define REVIVAL_IOS
#define USE_TILE_LOCAL
#define ASSERT assert
enum {ENV_SHOW_DIAMETER=17,MSGCH_PROMPT=1};
void RevivalRefreshMoreControl(){}
struct {int tile_cell_pixels=32,msg_max_height=10;fixedp<> tile_map_scale=0.6,tile_viewport_scale=1.3;} Options;
struct Tile {
    int dx=32,dy=32,tile_iw=0,tile_ih=0,tile_top=0,sy=0,my=0,mx=0;
    void resize_to_fit(int w,int h){assert(dx>0&&dy>0);mx=w/dx;my=h/dy;}
    void place(int,int y,int){sy=y;}
};
struct Message{int dy=14;int grid_height_to_pixels(int rows)const{return dy*rows;}};
''' + geometry + r'''
struct TilesFramework{
    struct {int y=390;} m_windowsz;
    struct {bool matched=true;int bottom=390;bool keyboard_visible=false;} bag_geometry;
    int revival_top=0,min_msg_h=98,m_stat_x_divider=340;
    int m_revival_dungeon_top=0,m_revival_content_bottom=0,m_revival_zoom_limit=0;
    bool m_map_mode_enabled=false,force_overlay=false,target=false,overlay=false;
    Tile tile;Tile *m_region_tile=&tile;
    Message msg;Message *m_region_msg=&msg;
    fixedp<> &pref(){return m_map_mode_enabled?Options.tile_map_scale:Options.tile_viewport_scale;}
    void do_layout(){
''' + scale + r'''
        int message_y_divider=0;
        const int max_tile_h=30*tile.dy;
        bool aiming=target||m_map_mode_enabled;
        bool message_overlay=force_overlay;
''' + layout + r'''
        overlay=message_overlay;
    }
    void redraw_screen(bool){}
    void update_screen(){}
    void mprf(int,const char*,float){}
    void zoom_dungeon(bool);
    // Count fully visible rows by enumerating real cell edges. Do not
    // duplicate production's fit formula or count partially visible cells.
    int rows() const {
        int top=revival_top+(overlay?min_msg_h:0);
        int bottom=revival_top+tile.tile_ih;
        if(bag_geometry.matched)bottom=min(bottom,bag_geometry.bottom);
        int count=0;
        for(int i=0;i<tile.my;i++){
            int y=tile.sy+i*tile.dy;
            if(y>=top&&y+tile.dy<=bottom)++count;
        }
        return count;
    }
};
''' + zoom + r'''
int checks,errors;
void check(bool ok,const char* what,const TilesFramework &t){
    ++checks;
    if(ok)return;
    if(++errors<=12)fprintf(stderr,"FAIL %s window=%d top=%d bottom=%d map=%d overlay=%d d=%d count=%d\n",
       what,t.m_windowsz.y,t.revival_top,t.bag_geometry.bottom,t.m_map_mode_enabled,t.overlay,t.tile.dy,t.rows());
}
int main(){
    for(int height:{320,375,390,391,440,568,844,1024})
    for(bool map:{false,true})for(bool overlay:{false,true})for(bool controls:{false,true}){
        TilesFramework t;
        t.m_windowsz.y=height;
        t.revival_top=height>=568?80:0;
        t.bag_geometry.bottom=height-(controls?56:0);
        t.m_map_mode_enabled=map;t.force_overlay=overlay;
        Options.tile_viewport_scale=1.3;Options.tile_map_scale=0.6;
        auto &other=map?Options.tile_viewport_scale:Options.tile_map_scale;
        const auto initial=other;
        t.do_layout();
        for(int i=0;i<60;i++)t.zoom_dungeon(true);
        check(t.rows()>=6,"six full rows at maximum zoom",t);
        check(t.tile.dx==t.tile.dy&&t.tile.dy>0&&t.tile.mx>0,"square positive cells",t);
        check(abs(2*(t.tile.sy-t.revival_top)+t.tile.my*t.tile.dy-t.tile.tile_ih)<=1,"centered",t);
        const auto max_pref=t.pref();int pixels=t.tile.dy;
        t.zoom_dungeon(true);
        check(t.pref()==max_pref&&t.tile.dy==pixels,"no invisible increase at limit",t);
        t.zoom_dungeon(false);
        check(t.tile.dy<pixels,"one minus press visibly reduces zoom",t);
        for(int i=0;i<65;i++)t.zoom_dungeon(false);
        check(t.pref()==0.2&&t.tile.dy==6,"minimum remains reachable",t);
        check(initial==other,"independent zoom choices",t);
    }
    for(bool map:{false,true}){
        TilesFramework t;t.m_map_mode_enabled=map;
        t.m_windowsz.y=1024;t.bag_geometry.bottom=968;t.revival_top=80;
        t.pref()=1.3;t.do_layout();
        check(t.tile.dy==41,"default retained where it fits",t);
        t.pref()=2.7;t.do_layout();
        int large=t.tile.dy;
        t.m_windowsz.y=320;t.bag_geometry.bottom=264;t.revival_top=0;t.do_layout();
        int small=t.tile.dy;
        check(t.rows()>=6&&small<large&&t.pref()==2.7,"rotate constrains drawing only",t);
        t.zoom_dungeon(true);
        check(t.pref()==2.7&&t.tile.dy==small,"plus at temporary cap preserves saved zoom",t);
        t.m_windowsz.y=1024;t.bag_geometry.bottom=968;t.revival_top=80;t.do_layout();
        check(t.tile.dy==large&&t.pref()==2.7,"rotate back restores zoom",t);
        t.m_windowsz.y=390;t.revival_top=0;t.bag_geometry.bottom=334;t.do_layout();
        int clipped=t.tile.dy;t.zoom_dungeon(false);
        check(t.tile.dy<clipped,"first minus after rotation",t);
        t.pref()=1.3;t.m_windowsz.y=844;t.revival_top=90;t.bag_geometry.bottom=788;t.do_layout();
        t.revival_top=530;t.do_layout();
        check(t.rows()>=6&&t.pref()==1.3,"stat expansion",t);
        t.revival_top=90;t.do_layout();
        check(t.tile.dy==41&&t.pref()==1.3,"stats collapse restores preference",t);
        t.bag_geometry.matched=false;t.bag_geometry.bottom=0;t.do_layout();
        check(t.tile.dy==41,"stale geometry ignored",t);
    }
    TilesFramework t;
    t.target=true;t.pref()=2.5;t.do_layout();
    check(t.tile.dy*ENV_SHOW_DIAMETER<=t.tile.tile_ih&&t.pref()==2.5,"aim keeps the whole sight radius",t);
    t.target=false;t.pref()=1.0;t.do_layout();
    check(t.tile.dy*ENV_SHOW_DIAMETER<=t.tile.tile_ih&&t.pref()==1.0,"stock sight fitting",t);

    // Straddle the threshold where the message band becomes an overlay.
    // Insets intentionally include odd sizes and non-phone-sized windows.
    for(int height=250;height<=980;height+=3)
    for(int top:{0,80,180,280})
    for(bool map:{false,true})for(bool overlay:{false,true})
    for(int gap:{0,56,85,115}){
        if(height-top-gap<155)continue;
        TilesFramework v;
        v.m_windowsz.y=height;v.revival_top=top;
        v.bag_geometry.bottom=height-gap;
        v.m_map_mode_enabled=map;v.force_overlay=overlay;
        for(double q:{0.2,0.4,0.6,0.9,1.0,1.1,1.3,1.6,2.1,3.4}){
            v.pref()=q;v.do_layout();
            check(v.rows()>=6,"six complete rows across layout thresholds",v);
            const int before=v.tile.dy,limit=v.m_revival_zoom_limit;
            v.zoom_dungeon(true);
            check(v.tile.dy>=before,"plus never shrinks",v);
            check(v.tile.dy>before||before>=limit||v.tile.dy>=v.m_revival_zoom_limit,
                  "plus skips redundant sight fitting steps",v);
            v.pref()=q;v.do_layout();
            v.zoom_dungeon(false);
            check(before<=6||v.tile.dy<before,"minus from effective size",v);
        }
    }
    if(errors){fprintf(stderr,"%d failures in %d zoom checks\n",errors,checks);return 1;}
    printf("PASS %d zoom, complete row, overlay, control inset and rotation checks\n",checks);
}
'''
with tempfile.TemporaryDirectory(prefix="zoom-floor-") as directory:
    source=Path(directory)/"zoom.cc"
    source.write_text(program)
    exe=source.with_suffix("")
    subprocess.run(["clang++","-std=c++14","-fsanitize=undefined,address","-I",str(game),
                    str(source),"-o",str(exe)], check=True)
    subprocess.run([str(exe)],check=True,timeout=15)
