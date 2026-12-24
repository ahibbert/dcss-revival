#!/usr/bin/env python3
"""Size and hit-test production confirmation rows using a deterministic font."""
from pathlib import Path
import subprocess
import tempfile

src = (Path(__file__).resolve().parents[2] / "crawl-ref/source/menu.cc").read_text()


def method(marker):
    i = src.index(marker)
    return src[i:src.index("\n}", i) + 2]


program = r'''
#define USE_TILE_LOCAL 1
#define REVIVAL_IOS 1
#include <algorithm>
#include <cassert>
#include <climits>
#include <cstdio>
#include <memory>
#include <string>
#include <vector>
using namespace std;
enum { KMC_CONFIRM=1, MF_NO_WRAP_ROWS=2, MEL_ITEM=3, MF_MULTISELECT=4 };
struct formatted_string {
    string s;
    string tostring() const { return s; }
    formatted_string chop(int n) const { return {s.substr(0,n)}; }
    void del_char() { s.erase(0,1); }
    void operator+=(const formatted_string& t) { s+=t.s; }
};
struct {int game_scale=1;} Options;
struct Font {
    int h=16;
    int char_height(){return h;}
    int string_width(const formatted_string& s){return s.s.size()*8;}
    int string_height(const formatted_string&){return h*2;}
    formatted_string split(formatted_string s,int,unsigned){return s;}
};
namespace ui {
struct Region {
    int x,y,width,height;
    Region(int x=0,int y=0,int w=0,int h=0):x(x),y(y),width(w),height(h){}
    bool contains_point(int a,int b)const{return a>=x&&b>=y&&a<x+width&&b<y+height;}
    bool operator==(const Region& r)const{return x==r.x&&y==r.y&&width==r.width&&height==r.height;}
    bool operator!=(const Region& r)const{return !(*this==r);}
};
}
struct MouseEvent { int a,b; int x()const{return a;} int y()const{return b;} };
struct Scroller {
    int scroll=0;
    ui::Region viewport{0,0,300,160};
    ui::Region get_region(){return viewport;}
    int get_scroll(){return scroll;}
};
struct MenuEntry {int level=MEL_ITEM; bool enabled=true; int hotkeys_count(){return enabled;}};
struct Menu {
    struct {shared_ptr<Scroller> scroller=make_shared<Scroller>();
            shared_ptr<int> popup=make_shared<int>(0);} m_ui;
    vector<MenuEntry*> items;
    int m_kmc=KMC_CONFIRM, last_hovered=1;
    bool multi=false,bulk_allowed=true;
    bool is_set(int flag){return flag==MF_MULTISELECT&&multi;}
    bool is_selectable(int){return bulk_allowed;}
};
struct Info { bool heading=false; int x,y,row,column; vector<int> tiles; formatted_string text; };
struct UIMenu {
    Menu *m_menu;
    Font *m_font_entry;
    enum { item_pad=2, pad_right=10 };
    int m_min_col_width=0,m_scroll_context=0,m_height=0,m_nat_column_width=0,m_num_columns=1;
    int m_confirm_press_index=1, m_real_hover_idx=1, m_confirm_scroll=0;
    bool m_draw_tiles=false,m_confirm_press_armed=false;
    weak_ptr<int> m_confirm_press_popup;
    MenuEntry *m_confirm_press_entry=nullptr;
    ui::Region m_region,m_confirm_widget_region,m_confirm_row_region,m_confirm_viewport_region;
    vector<int> row_heights;
    vector<Info> item_info;
    void do_layout(int,int,bool);
    void is_visible_item_range(int*,int*);
    int confirm_hit(const MouseEvent&,ui::Region* = nullptr);
    bool confirm_press_matches(const MouseEvent&);
};
''' + "\n".join(method(s) for s in [
    "static bool _has_hotkey_prefix(", "void UIMenu::do_layout(",
    "void UIMenu::is_visible_item_range(", "int UIMenu::confirm_hit(",
    "bool UIMenu::confirm_press_matches("]) + r'''
int main(){
    MenuEntry a,b,c;
    Menu m;
    m.items={&a,&b,&c};
    Font font;
    UIMenu u{&m,&font};
    u.item_info.resize(3);
    for(auto& entry:u.item_info)entry.text.s="Choose QUIT";
    m.m_kmc=0;
    u.do_layout(300,1,false);
    assert(u.m_height==60); // ordinary menu remains compact
    m.m_kmc=KMC_CONFIRM;
    u.do_layout(300,1,false);
    if(u.row_heights!=vector<int>({0,44,88,132})){
        fprintf(stderr,"FAIL confirmation row height %d, expected 44\n",u.row_heights.at(1));
        return 1;
    }
    for(int scale=1;scale<=8;++scale) {
        Options.game_scale=scale;
        font.h=5;
        u.do_layout(300,1,false);
        assert(u.row_heights[1]==max(9,(44+scale-1)/scale));
    }
    Options.game_scale=1;
    font.h=16;
    u.item_info[0].tiles.push_back(1);
    u.do_layout(300,1,false);
    assert(u.m_height==132);
    u.m_region={0,0,300,u.m_height};
    for(int y=0;y<132;++y)assert(u.confirm_hit({22,y})==y/44);
    MouseEvent hit{8,46};
    assert(!u.confirm_press_matches(hit)); // inherited release
    u.m_confirm_press_armed=true;
    u.m_confirm_press_popup=m.m_ui.popup;
    u.m_confirm_press_entry=&b;
    u.m_confirm_widget_region=u.m_region;
    u.m_confirm_viewport_region=m.m_ui.scroller->viewport;
    assert(u.confirm_hit(hit,&u.m_confirm_row_region)==1);
    assert(u.confirm_press_matches(hit));
    // A drop filter limits Select All. Manual taps must still reach
    // inscribed items, whose usual warning runs later in _multidrop.
    m.bulk_allowed=false;
    assert(!u.confirm_press_matches(hit));
    m.multi=true;
    assert(u.confirm_hit(hit)==1 && u.confirm_press_matches(hit));
    b.enabled=false;
    assert(u.confirm_hit(hit)==-1 && !u.confirm_press_matches(hit));
    b.enabled=true;
    m.multi=false;
    m.bulk_allowed=true;
    assert(!u.confirm_press_matches({8,89})); // dragged to different action
    b.enabled=false;
    assert(!u.confirm_press_matches(hit) && u.confirm_hit(hit)==-1);
    b.enabled=true;
    m.m_ui.scroller->scroll=3;
    assert(!u.confirm_press_matches(hit));
    m.m_ui.scroller->scroll=0;
    m.m_ui.scroller->viewport.height=45;
    assert(!u.confirm_press_matches(hit) && u.confirm_hit(hit)==-1);
    m.m_ui.scroller->viewport.height=160;
    m.m_ui.popup=make_shared<int>(1);
    assert(!u.confirm_press_matches(hit)); // fresh stage
    font.h=25;
    u.item_info[1].text.s=string(48,'W');
    u.do_layout(180,1,false);
    assert(u.row_heights[2]-u.row_heights[1]>=54);
    puts("PASS 44-unit rows, wrapping, every boundary and guarded release");
}
'''
with tempfile.TemporaryDirectory(prefix="confirm-rows-") as tmp:
    source = Path(tmp) / "rows.cpp"
    source.write_text(program)
    exe = source.with_suffix("")
    subprocess.run(["clang++", "-std=c++14", str(source), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True, timeout=10)
