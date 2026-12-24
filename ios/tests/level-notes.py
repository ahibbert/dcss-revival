#!/usr/bin/env python3
"""Drive level notes through the stock branch chooser and stair-warning logic."""
from pathlib import Path
import subprocess
import tempfile

tests = Path(__file__).resolve().parent
game = tests.parents[1] / "crawl-ref/source"
source = (game / "dgn-overview.cc").read_text()

def function(text, name):
    first = text.index(name)
    return text[first:text.index("\n}", first)+2] + "\n"

overview = (function(source, "string get_level_annotation(")
            + function(source, "bool level_annotation_has("))
stairs = function((game / "stairs.cc").read_text(), "static string _annotation_exclusion_warning(")
annotation = (function(source, "static int _prompt_annotate_branch(")
              + function(source, "void do_annotate()")
              + function(source, "static bool _touch_annotation(")
              + function(source, "void annotate_level(level_id li)"))
picker = function((game / "revival-touch-picker.h").read_text(), "inline int revival_touch_pick(")
touch = (game / "revival-touch-target.h").read_text()
touch = touch[touch.index("struct revival_touch_target_state"):touch.rindex("#endif\n#endif")]
display = (tests / "touch-display.h").read_text().replace(
    "bool seen_hups=false;", "bool seen_hups=false,level_annotation_shown=false;")
viewmap = (game / "viewmap.cc").read_text()
case = viewmap[viewmap.index("    case CMD_MAP_ANNOTATE_LEVEL:"):viewmap.index("    case CMD_MAP_EXPLORE:")]
program = display + r'''
#include <cstring>
#include <deque>
#include <utility>
#define ASSERT assert
enum {MF_SINGLESELECT=1,MF_ARROWS_SELECT=2,KMC_CONFIRM=3,MEL_ITEM=4,CMD_MENU_EXIT=5,
      CMD_MENU_PAGE_UP,CMD_MENU_PAGE_DOWN,MSG_OK,MSGCH_PROMPT};
using command_type=int;
using branch_type=int;
enum {ID_UP=-99,ID_HERE=-100,ID_DOWN=-101,ID_CANCEL=-102};
using annotation_menu_commands=int;
struct Branch {int id;const char *longname;int numlevels;};
Branch branches[]={{0,"Dungeon",15},{1,"Temple",1},{2,"Unseen",2},{3,"Lair",5}};
struct branch_iterator{
    int index=0;
    explicit operator bool()const{return index<4;}
    void operator++(){++index;}
    Branch *operator->(){return &branches[index];}
};
bool is_known_branch_id(int id){return id!=2;}
struct level_id{
    int branch,depth;
    level_id(int b=-1,int d=0):branch(b),depth(d){}
    static level_id current(){return {0,3};}
    bool operator==(level_id o)const{return branch==o.branch&&depth==o.depth;}
    bool operator!=(level_id o)const{return !(*this==o);}
    bool operator<(level_id o)const{return tie(branch,depth)<tie(o.branch,o.depth);}
    string describe(bool=false,bool=false)const{return string(branches[branch].longname)+":"+to_string(depth);}
};
bool at_limit=false;
level_id find_up_level(level_id l){return at_limit?level_id():level_id(l.branch,l.depth-1);}
level_id find_down_level(level_id l){return at_limit?l:level_id(l.branch,l.depth+1);}
using Notes=map<level_id,string>;
Notes level_annotations,level_exclusions,level_uniques;
string *map_find(Notes &m,level_id l){auto i=m.find(l);return i==m.end()?nullptr:&i->second;}
string colour_string(string s,int){return s;}
string get_level_annotation(level_id,bool=false,bool=false,bool=false,int=0);
bool is_connected_branch(level_id l){return l.branch!=2;}
struct {int pos(){return 0;}} you;
struct {int grid(int){return 0;}} env;
bool is_exclude_root(int){return false;}
bool feat_is_travelable_stair(int){return true;}
string get_exclusion_desc(int){return "";}
void annotate_level(level_id);
int reads=0,checks=0,help=0,pages=0;
void canned_msg(int){}
void mpr(string){}
void show_annotate_help(){++help;}
string typed;
int msgwin_get_line_autohist(string,char *b,size_t n,const string &old){
    ++reads;
    assert(n==77&&old.size()<n&&typed.size()<n);
    if(typed=="CANCEL")return 1;
    strcpy(b,typed.c_str());return 0;
}
void check(bool ok,const char *why){
    ++checks;
    if(!ok){fprintf(stderr,"FAIL %s\n",why);abort();}
}
namespace ui {
shared_ptr<Widget> current;
shared_ptr<Widget> top_layout(){return current;}
}
struct menu_letter {int i=0;int operator++(int){return 'a'+(i++%26);}};
struct MenuEntry {
    string text;
    MenuEntry(string s,int level,int qty,int key):text(s){assert(level==MEL_ITEM&&qty==1&&key);}
};
deque<string> taps;
vector<string> titles,options;
level_id dest(0,4);
struct PickerTitle : Text {
    bool wrap=false,long_words=false;
    void set_wrap_text(bool value){wrap=value;}
    void set_wrap_long_words(bool value){long_words=value;}
};
struct Menu {
    bool alive=true;
    struct {
        shared_ptr<PickerTitle> title=make_shared<PickerTitle>();
        shared_ptr<Box> vbox=make_shared<Box>(Widget::VERT);
        shared_ptr<Popup> popup=make_shared<Popup>(vbox);
    } m_ui;
    vector<MenuEntry*> rows;
    string tag;
    Menu(int flags,const string &name,int key):tag(name){
        assert(flags==(MF_SINGLESELECT|MF_ARROWS_SELECT)&&key==KMC_CONFIRM);
    }
    ~Menu(){for(auto e:rows)delete e;}
    void set_title(string s){titles.push_back(s);}
    void set_more(string){}
    void add_entry(MenuEntry* e){rows.push_back(e);}
    void set_hovered(int i){assert(i==0);}
    bool process_command(int k){if(k==CMD_MENU_EXIT)return false;++pages;return true;}
    vector<MenuEntry*> show(){
        auto parent=ui::current;
        ui::current=m_ui.popup;
        options.clear();
        for(auto e:rows)options.push_back(e->text);
        check(m_ui.title->wrap&&m_ui.title->long_words,"note preview wraps text and long words");
        check(options.front()=="Cancel","defaults to Cancel");
        if(tag=="note-branch")check(find(options.begin(),options.end(),"Unseen")==options.end(),"no unknown branches");
        while(true){
            check(!taps.empty(),"unexpected menu");
            string t=taps.front();taps.pop_front();
            if(t=="Down"||t=="Up"||t=="Drag"||t=="Exit"){
                gesture(*m_ui.vbox,t=="Drag"||t=="Exit"?"Cancel":t,t=="Drag"?"drag":"tap");
                if(alive)continue;
                ui::current=parent;return {rows.at(1)};
            }
            ui::current=parent;
            if(t=="HUP"){crawl_state.seen_hups=true;return {rows.at(1)};}
            if(t=="stale"){ui::current=make_shared<Widget>();return {rows.at(1)};}
            if(t=="race"){level_annotations[dest]="newer";return {rows.at(1)};}
            if(t=="multiple")return {rows.at(0),rows.at(1)};
            if(t=="outside")return {};
            for(auto e:rows)if(t==e->text)return {e};
            fprintf(stderr,"Missing choice %s in %s\n",t.c_str(),tag.c_str());abort();
        }
    }
};
''' + touch + "\n" + picker + overview + stairs + annotation + r'''
void reset(const string &old,deque<string> input){
    level_annotations.clear();level_exclusions.clear();level_uniques.clear();
    if(!old.empty())level_annotations[dest]=old;
    taps=input;titles.clear();options.clear();reads=0;
    ui::current=make_shared<Widget>();crawl_state.seen_hups=false;crawl_state.level_annotation_shown=false;
}
void run(string old,deque<string> input,string expected,string custom=""){
    reset(old,input);typed=custom;
    level_exclusions[dest]="excluded";level_uniques[dest]="unique";
    annotate_level(dest);
    check(taps.empty(),"all choices consumed");
    check(get_level_annotation(dest,true,true)==expected,"exact original or intended edit");
    check(level_annotations.count(dest)==size_t(!expected.empty()),"clear erases the stored key");
    check(level_exclusions[dest]=="excluded"&&level_uniques[dest]=="unique","do not rewrite generated overlays");
    check(reads==(custom.empty()?0:1),"no keyboard required");
    bool warning=expected.find('!')!=string::npos;
    check(!_annotation_exclusion_warning(dest).empty()==warning&&crawl_state.level_annotation_shown==warning,
          "stock stair warning follows note");
}
bool persistent=true;
bool is_map_persistent(){return persistent;}
void redraw_screen(){}
void update_screen(){}
struct Excursion {
    vector<level_id> places;
    void go_to(level_id id){places.push_back(id);}
};
void map_entry(){
    enum {CMD_MAP_ANNOTATE_LEVEL};
    Excursion trip;
    struct State {
        Excursion *excursion;
        level_id original;
        struct {level_id id;} lpos;
        bool redraw_map;
    } state{&trip,level_id::current(),{dest},false};
    switch(CMD_MAP_ANNOTATE_LEVEL){
''' + case + r'''
    }
    check(state.redraw_map&&trip.places==vector<level_id>{level_id::current(),dest},
          "stock excursion and redraw preserved");
}
int main(){
    reset("corrupted",{"Add warning (!)","Save note"});
    level_exclusions[dest]="exclusion";level_uniques[dest]="unique";
    map_entry();
    check(!reads&&taps.empty()&&level_annotations.size()==1&&level_annotations.at(dest)=="corrupted!"
          &&get_level_annotation(dest)=="corrupted!, exclusion, unique"
          &&!_annotation_exclusion_warning(dest).empty(),"map command updates raw destination note only");
    persistent=false;
    reset("unchanged",{});
    map_entry();
    check(!reads&&titles.empty()&&level_annotations.at(dest)=="unchanged","nonpersistent map refuses edit");
    persistent=true;
    at_limit=true;
    for(string level:{"Level above","Level below"}){
        reset("unchanged",{level});do_annotate();
        check(!reads&&taps.empty()&&titles.size()==1&&level_annotations.at(dest)=="unchanged",
              "invalid nearby destination does not open a note");
    }
    at_limit=false;
    run("",{"Add warning (!)","Save note"},"!");
    run("corrupted",{"Add warning (!)","Save note"},"corrupted!");
    run("a!b!",{"Remove all ! marks","Save note and remove warning"},"ab");
    run("!",{"Remove all ! marks","Clear note and remove warning"},"");
    run("Danger!",{"Clear note","Cancel"},"Danger!");
    run("Danger!",{"Clear note","Clear note and remove warning"},"");
    run("old",{"Clear note","Clear note"},"");
    run("!A",{"Add a note","Danger!","Save note"},"!A, Danger!");
    run("a!b",{"Add a note","Shop","Save note"},"a!b, Shop");
    run("Ω<red>",{"Add a note","Portal","Save note"},"Ω<red>, Portal");
    check(titles.back()=="Dungeon:4: Ω<red>, Portal","preview preserves punctuation and UTF-8");
    run("A",{"Add a note","Cancel"},"A");
    run("",{"Add a note","Stash","Save note"},"Stash");
    for(const string t:{"Cancel","Exit","outside","HUP","multiple","stale"}){
        run("corrupted",{t},"corrupted");
        run("old",{"Add warning (!)",t},"old");
        run("old!",{"Clear note",t},"old!");
    }
    run("old",{"Add warning (!)","race"},"newer");
    run("a!b",{"Edit text","Save note and remove warning"},"xy","xy");
    run("a!b",{"Edit text","Cancel"},"a!b","xy");
    run("old",{"Edit text"},"old","CANCEL");
    run("old",{"Edit text"},"old","old");
    run("old",{"Edit text","Save note"},"custom!","custom!");
    string exact=string(74,'a')+"é";
    run(exact,{"Cancel"},exact);
    check(find(options.begin(),options.end(),"Add warning (!)")==options.end(),"76 bytes never overflow");
    run(string(75,'a'),{"Add warning (!)","Save note"},string(75,'a')+"!");
    run(string(70,'a'),{"Add a note","Shop","Save note"},string(70,'a')+", Shop");
    run(exact+"Ω",{"Cancel"},exact+"Ω");
    check(find(options.begin(),options.end(),"Edit text")==options.end(),"overlong text cannot enter short buffer");
    run(exact+"Ω!",{"Remove all ! marks","Save note and remove warning"},exact+"Ω");
    auto branch=[](deque<string> script,level_id id){
        reset("",script);do_annotate();
        check(!reads&&taps.empty()&&level_annotations.size()==1&&level_annotations[id]=="!",
              "branch chooser writes only the selected floor without typing");
    };
    branch({"Here (Dungeon:3)","Add warning (!)","Save note"},{0,3});
    branch({"Level above","Add warning (!)","Save note"},{0,2});
    branch({"Level below","Add warning (!)","Save note"},{0,4});
    branch({"Annotation help","Temple","Add warning (!)","Save note"},{1,1});
    branch({"Drag","Down","Lair","Up","Lair:5","Add warning (!)","Save note"},{3,5});
    check(help==1&&pages==2,"help, paging and drag cancellation");
    reset("old",{"Dungeon","Cancel"});do_annotate();
    check(!reads&&level_annotations[dest]=="old"&&taps.empty(),"cancel depth");
    reset("old",{"HUP"});do_annotate();
    check(!reads&&level_annotations[dest]=="old"&&taps.empty(),"interrupted branch");
    level_annotations[level_id::current()]="!";
    check(_annotation_exclusion_warning(level_id::current()).empty(),"same floor never warns");
    level_annotations[{2,1}]="!";
    check(_annotation_exclusion_warning({2,1}).empty(),"disconnected destination never warns");
    printf("PASS %d level note, branch, cancellation, byte limit and stair warning checks\n",checks);
}
'''
with tempfile.TemporaryDirectory(prefix="level-notes-") as tmp:
    path=Path(tmp)/"notes.cc"
    path.write_text(program)
    exe=path.with_suffix("")
    subprocess.run(["clang++","-std=c++17","-DREVIVAL_IOS","-DUSE_TILE_LOCAL",
                    "-fsanitize=address",str(path),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=10)
