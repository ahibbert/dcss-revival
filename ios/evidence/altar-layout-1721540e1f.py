"""Supplemental J11 sizing probe. Actual production boxes, simulated font cells."""
from pathlib import Path
import os, subprocess, tempfile

here = Path.cwd()
driver = here / 'ios/tests/god-touch.py'
env = {'__file__':str(driver)}
exec(driver.read_text().split('tmp = ')[0], env)
ui = (here/'crawl-ref/source/ui.cc').read_text()
cpp = env['program'].replace('#define USE_TILE_LOCAL 1', '#define USE_TILE_LOCAL 1\n#define USE_TILE 1')
def method(name):
    a = ui.index(name)
    return ui[a:ui.index('\n}', a)+2] + '\n'

cpp = '''#include <climits>
#include <numeric>
#include <cassert>
#define ASSERT assert
static int cell=8, line_height=16;
''' + cpp
cpp=cpp.replace("int width=100,height=44;", "int x=0,y=0,width=100,height=44;")
cpp=cpp.replace("struct Widget {","struct SizeReq {int min,nat;};\nstruct Widget {")
cpp=cpp.replace("enum {CENTER,HORZ,VERT,STRETCH};","enum Direction {HORZ,VERT}; enum {CENTER,STRETCH};")
cpp=cpp.replace("Region bounds,minimum{0,0},maximum;", "Region bounds,minimum{0,0,0,0},maximum{0,0,INT_MAX,INT_MAX};")
cpp=cpp.replace("void set_margin_for_sdl(int,int,int=0,int=0){}", """void set_margin_for_sdl(int a,int b,int c=-1,int d=-1){
    margin.top=a;margin.right=b;margin.bottom=c<0?a:c;margin.left=d<0?b:d;
}""")
cpp = cpp.replace('enum {CENTER,STRETCH};', '''enum Align {START,CENTER,END,STRETCH};
    int flex_grow=1,cached_sr_pw=0;
    bool expand_h=false,expand_v=false,shrink_h=false,shrink_v=false,m_visible=true;
    bool cached_sr_valid[2]={false,false};
    ui::SizeReq cached_sr[2];
    struct {int top=0,left=0,bottom=0,right=0;} margin;
    ui::SizeReq get_preferred_size(Direction,int);
    virtual ui::SizeReq _get_preferred_size(Direction,int){return {0,0};}
    virtual void _allocate_region(){}
    void allocate_region(ui::Region r){bounds=r; _allocate_region();}
''')
cpp=cpp.replace('} minimum,maximum;', '} minimum,maximum{INT_MAX,INT_MAX};')
cpp=cpp.replace('    bool expand_h=false;\n', '')
cpp=cpp.replace('void set_wrap_text(bool){}','''bool wrap=false;
    void set_wrap_text(bool b){wrap=b;}
    ui::SizeReq _get_preferred_size(Direction dim,int w) override {
        int px=int(s.size())*cell;
        if(dim==HORZ) return {wrap?0:px,px};
        int h=line_height*max(1,(px+max(1,w)-1)/max(1,w));
        return {h,h};
    }''')
cpp=cpp[:cpp.index('struct Box:Widget')] + '''using ui::SizeReq;
using ui::Region;
struct Box:Widget {
    bool horz;
    Align align_main=START,align_cross=START;
    Box(int d):horz(d==HORZ){}
    void set_main_alignment(Align v){align_main=v;}
    void set_cross_alignment(Align v){align_cross=v;}
    vector<int> layout_main_axis(vector<SizeReq>&,int);
    vector<int> layout_cross_axis(vector<SizeReq>&,int);
    SizeReq _get_preferred_size(Direction,int) override;
    void _allocate_region() override;
};
''' + ''.join(method(m) for m in ['SizeReq Widget::get_preferred_size(', 'vector<int> Box::layout_main_axis(', 'vector<int> Box::layout_cross_axis(', 'SizeReq Box::_get_preferred_size(', 'void Box::_allocate_region(']).replace('m_region','bounds').replace('m_children','kids').replace('m_min_size','minimum').replace('m_max_size','maximum') + cpp[cpp.index('struct Popup:Widget'):]
cpp=cpp.replace('struct Popup:Widget {', '''using tileidx_t=int;
int altar_for_god(god_type){return 1;}
int tileidx_feature_base(int x){return x;}
int tile_def(int x){return x;}
struct Image:Widget {
    void set_tile(int){}
    SizeReq _get_preferred_size(Direction,int) override{return {32,32};}
};
struct Popup:Widget {''')
cpp=cpp.replace("struct Switcher:Widget {","""struct Switcher:Widget {
    Align align_x=START,align_y=START;
    SizeReq _get_preferred_size(Direction,int) override;
    void _allocate_region() override;""")
sw=(method("SizeReq Switcher::_get_preferred_size(")+method("void Switcher::_allocate_region(")).replace("m_region","bounds").replace("m_children","kids")
cpp=cpp.replace("struct Scroller:Widget {",sw+"""struct Scroller:Widget {
    SizeReq _get_preferred_size(Direction dim,int w) override {
        return dim==HORZ ? SizeReq{0,720} : SizeReq{0,1200};
    }""")
cpp=cpp.replace('return 18;', 'return line_height;').replace('return 9;', 'return cell;')
cpp=cpp.replace('?"Zin":"Gozag"', '?"Hepliaklqana":"Gozag Ym Sagoz"')
cpp=cpp.replace('int amount=300','int amount=12345').replace('int gold=1000','int gold=54321')
cpp=cpp[:cpp.index("    ++layouts;")]+r'''
    auto box=p->get_child();
    auto width=box->get_preferred_size(Widget::HORZ,-1);
    for(int step : {0,1}){
        if(step)p->on_event(KeyEvent('J'));
        for(auto view:vector<pair<int,int>>{{320,568},{568,320},{375,667},{667,375},{390,844},{844,390},{1024,768},{320,568}}){
            int w=min(view.first-46,width.nat);
            int h=view.second-46;
            auto want=box->get_preferred_size(Widget::VERT,w);
            assert(want.min<=h);
            box->allocate_region({0,0,w,min(want.nat,h)});
            auto more=static_pointer_cast<Switcher>(box->kids.at(2));
            string message=static_pointer_cast<Text>(more->current_widget())->s;
            assert(message.find(step?"abandon Hepliaklqana":"12345 gold; you have 54321")!=string::npos);
            int room=box->kids.at(1)->get_region().height;
            assert(room>=line_height);
            for(auto id:{"Next","Up","Down",step?"Abandon":"Close",step?"Keep":"Join"}){
                auto t=target(p,id);
                assert(t);
                auto q=t->get_region();
                assert(q.x>=0 && q.y>=0 && q.width>=44 && q.height>=44);
                assert(q.x+q.width<=w && q.y+q.height<=h);
            }
            cout<<view.first<<"x"<<view.second<<" cell="<<cell<<"x"<<line_height
                <<" prompt="<<step<<" scroll_height="<<room<<endl;
            ++layouts;
        }
    }
    p->on_event(KeyEvent('N'));
}
}
int main(){
    you.religion=GOD_OLD;
    for(int i:{8,10,12}){
        cell=i;line_height=2*i;
        assert(!describe_god_with_join(GOD_GOZAG));
    }
    assert(layouts==48);
    cout<<"PASS 48 altar layouts including long name and fee"<<endl;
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
