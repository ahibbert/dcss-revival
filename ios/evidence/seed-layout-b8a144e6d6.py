"""Supplemental J04 sizing probe. Actual production boxes, simulated font cells."""
from pathlib import Path
import os, subprocess, tempfile

here = Path.cwd()
driver = here / 'ios/tests/seed-touch.py'
env = {'__file__':str(driver)}
exec(driver.read_text().split('tmpdir = ')[0], env)
ui = (here/'crawl-ref/source/ui.cc').read_text()
cpp = env['program']
def method(name):
    a = ui.index(name)
    return ui[a:ui.index('\n}', a)+2] + '\n'

cpp = '''#include <climits>
#include <numeric>
#include <cassert>
#define ASSERT assert
static int cell=8, line_height=16;
''' + cpp
cpp = cpp.replace('int x=0,y=0,width=100,h=44;', 'int x=0,y=0,width=100,height=44;')
cpp = cpp.replace('h==o.h;', 'height==o.height;').replace('py<y+h;', 'py<y+height;')
cpp = cpp.replace('enum {CENTER,STRETCH};', '''enum Align {START,CENTER,END,STRETCH};
    int flex_grow=1,cached_sr_pw=0;
    bool expand_h=false,expand_v=false,shrink_h=false,shrink_v=false,m_visible=true;
    bool cached_sr_valid[2]={false,false};
    ui::SizeReq cached_sr[2];
    struct {int top=0,left=0,bottom=0,right=0;} margin;
    ui::SizeReq get_preferred_size(Direction,int);
    virtual ui::SizeReq _get_preferred_size(Direction,int){return {0,0};}
    virtual void _allocate_region(){}
    void allocate_region(ui::Region r){region=r; _allocate_region();}
''')
cpp=cpp.replace('} minimum,maximum;', '} minimum,maximum{INT_MAX,INT_MAX};')
cpp=cpp.replace('    bool expand_h=false;\n', '')
cpp=cpp.replace('void set_wrap_text(bool){}','''bool wrap=false;
    void set_wrap_text(bool b){wrap=b;}
    ui::SizeReq _get_preferred_size(Direction dim,int w) override {
        int px=int(value.size())*cell;
        if(dim==HORZ) return {wrap?0:px,px};
        int h=line_height*max(1,(px+max(1,w)-1)/max(1,w));
        return {h,h};
    }''')
cpp=cpp.replace('struct TextEntry:Text {','''struct TextEntry:Text {
    ui::SizeReq _get_preferred_size(Direction dim,int) override {
        if(dim==HORZ) return {0,300};
        int h=line_height+2*((line_height/5+1)/2);
        return {h,h};
    }''')
cpp=cpp.replace('struct Checkbox:Widget {','''struct Checkbox:Widget {
    ui::SizeReq _get_preferred_size(Direction dim,int w) override {
        ui::SizeReq s=children.at(0)->get_preferred_size(dim,w);
        if(dim==HORZ) return {s.min+30,s.nat+30};
        return {max(20,s.min),max(20,s.nat)};
    }''')
cpp=cpp[:cpp.index('struct Box:Widget')] + '''using ui::SizeReq;
using ui::Region;
struct Box:Widget {
    bool horz;
    Align align_main=START,align_cross=START;
    Box(int d):horz(d==HORZ){}
    void set_cross_alignment(Align v){align_cross=v;}
    vector<int> layout_main_axis(vector<SizeReq>&,int);
    vector<int> layout_cross_axis(vector<SizeReq>&,int);
    SizeReq _get_preferred_size(Direction,int) override;
    void _allocate_region() override;
};
''' + ''.join(method(m) for m in ['SizeReq Widget::get_preferred_size(', 'vector<int> Box::layout_main_axis(', 'vector<int> Box::layout_cross_axis(', 'SizeReq Box::_get_preferred_size(', 'void Box::_allocate_region(']).replace('m_region','region').replace('m_children','children').replace('m_min_size','minimum').replace('m_max_size','maximum') + cpp[cpp.index('struct Checkbox:Widget'):]
cpp=cpp[:cpp.index('    focused = seed.get();')] + '''
    auto box=popup->children[0];
    auto natural=box->get_preferred_size(Widget::HORZ,-1);
    assert(natural.nat==480);
    int count=0;
    for(auto viewport:vector<pair<int,int>>{{320,568},{568,320},{375,667},{667,375},{390,844},{844,390},{1024,768},{320,568}}){
        int w=min(natural.nat,viewport.first-46);
        int h=box->get_preferred_size(Widget::VERT,w).min;
        box->allocate_region({0,0,w,h});
        int controls=0;
        for (auto id : {"digit-0","digit-1","digit-2","digit-3","digit-4","digit-5",
                        "digit-6","digit-7","digit-8","digit-9","pregenerate","btn-clear",
                        "btn-erase","btn-paste","btn-daily","btn-random","btn-help","btn-begin","btn-cancel"}){
            auto r=find_id(popup,id)->get_region();
            assert(r.width>=44 && r.height>=44);
            assert(r.y>=0 && r.y+r.height<=h && r.x>=0 && r.x+r.width<=w);
            ++controls;
        }
        auto digits=find_id(popup,"seed-digits")->get_region();
        assert(digits.height==(w>=440?44:88));
        assert(h+46<=viewport.second);
        cout<<viewport.first<<"x"<<viewport.second<<" "<<cell<<"x"<<line_height
            <<" content="<<w<<"x"<<h<<" digits="<<digits.height<<" controls="<<controls<<endl;
        ++count;
    }
    done=true;
}
}
''' +cpp[cpp.index('struct Wm{') if 'struct Wm{' in cpp else cpp.index('struct Wm {'):]
cpp=cpp[:cpp.index('int main(){')]+'''int main(){
    for(int i : {8,10,12}){
        cell=i;line_height=i*2;
        newgame_def ng,c;
        _choose_seed(ng,c,ng);
    }
    cout<<"PASS 24 layout checks using production box measurement and allocation"<<endl;
}
'''
tmp=Path(os.environ['TMPDIR']).resolve()
assert tmp.is_dir() and str(tmp).startswith('/Volumes/Mac-Development/')
with tempfile.TemporaryDirectory(dir=tmp) as td:
    src=Path(td)/'layout.cc'
    src.write_text(cpp)
    exe=src.with_suffix('')
    subprocess.run(['clang++','-std=c++14',str(src),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=15)
