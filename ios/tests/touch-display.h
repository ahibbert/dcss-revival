// Minimal display double for the iOS skill and shop interaction tests.
#include <algorithm>
#include <cassert>
#include <clocale>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <memory>
#include <string>
#include <vector>
#include <map>
using namespace std;
enum {CYAN,WHITE,RED,YELLOW,CK_ESCAPE=27,CK_ENTER=13,CK_BKSP=8,MOUSE_MODE_PROMPT};
struct mouse_control { explicit mouse_control(int){} };
struct { bool seen_hups=false; } crawl_state;
template<class... Args> string make_stringf(const char* fmt,Args... args) {
    char b[400]; snprintf(b,sizeof b,fmt,args...); return b;
}
struct formatted_string {
    string text;
    static formatted_string parse_string(string s){return formatted_string(s);}
    void operator+=(const formatted_string& s){text+=s.text;}
    formatted_string(string s="",int=0):text(s){}
};
struct Font { int char_height(){return 16;} int char_width(){return 8;} };
struct {Font f; Font *get_crt_font(){return &f;} } tiles;
namespace ui {
struct Region {
    int x=0,y=0,width=70,height=44;
    bool operator==(const Region&r)const {
        return x==r.x && y==r.y && width==r.width && height==r.height;
    }
    bool contains_point(int a,int b){return a>=x&&a<x+width&&b>=y&&b<y+height;}
};
struct MouseEvent {
    enum class Button {Left,Right};
    Button b=Button::Left;
    Button button()const{return b;}
    int x()const{return 5;} int y()const{return 8;}
};
struct KeyEvent { int key()const{return CK_ESCAPE;} };
bool key_exits_popup(int k,bool){return k==CK_ESCAPE;}
struct Widget {
    enum {VERT,HORZ};
    bool expand_h=false;
    Region bounds,minimum,maximum;
    string label;
    function<bool(const MouseEvent&)> down,up,leave;
    function<bool(const KeyEvent&)> key;
    vector<shared_ptr<Widget>> children;
    Region& min_size(){return minimum;}
    Region& max_size(){return maximum;}
    Region get_region(){return bounds;}
    void add_child(shared_ptr<Widget> w){children.push_back(w);}
    void on_mousedown_event(decltype(down) f){down=f;}
    void on_mouseup_event(decltype(up) f){up=f;}
    void on_mouseleave_event(decltype(leave) f){leave=f;}
    void on_keydown_event(decltype(key) f){key=f;}
    void set_text(const formatted_string& s){label=s.text;}
    void set_text(const string& s){label=s;}
    void set_wrap_text(bool){}
    void set_margin_for_sdl(int,int,int,int){}
};
struct Text:Widget {};
struct Box:Widget {explicit Box(int){}};
struct Popup:Widget {explicit Popup(shared_ptr<Widget> w){add_child(w);}};
Widget* find_button(Widget& w,string label) {
    if(w.label=="[ "+label+" ]")return &w;
    for(auto& c:w.children)if(auto p=find_button(*c,label))return p;
    return nullptr;
}
void gesture(Widget& root,string label,string kind="tap"){
    auto w=find_button(root,label);
    if(!w){fprintf(stderr,"missing %s\n",label.c_str());abort();}
    assert(w->min_size().height>=44);
    MouseEvent ev;
    if(kind=="right")ev.b=MouseEvent::Button::Right;
    if(kind!="orphan")w->down(ev);
    if(kind=="drag")w->leave(ev);
    if(kind=="reflow")w->bounds.width++;
    w->up(ev);
}
}
using namespace ui;
