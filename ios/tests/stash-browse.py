#!/usr/bin/env python3
"""Run the iOS search launcher and real search loop on a synthetic collection."""
from pathlib import Path
import subprocess
import tempfile

tests = Path(__file__).resolve().parent
game = tests.parents[1] / "crawl-ref" / "source"
source = (game / "stash.cc").read_text()
picker_header = (game / "revival-touch-picker.h").read_text()
touch = (game / "revival-touch-target.h").read_text()
touch = touch[touch.index("struct revival_touch_target_state"):touch.rindex("#endif\n#endif")]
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
    raise AssertionError("unterminated C++ definition: " + signature)

picker = definition(picker_header, "inline int revival_touch_pick(")
wrapper = definition(source, "static int _stash_pick(")
loop = source[source.index("static vector<stash_search_result> _stash_filter_duplicates("):
              source.index("void StashTracker::get_matching_stashes(")]
limit = next(t for t in source.splitlines() if t.startswith("#define SEARCH_SPAM_THRESHOLD"))
display = (tests / "touch-display.h").read_text().replace(
    "struct { bool seen_hups=false; } crawl_state;",
    "extern bool descent; struct { bool seen_hups=false; bool game_is_descent(){return descent;} } crawl_state;")
program = display + r'''
#include <cstring>
#include <deque>
#include <set>
#include <list>
#include <utility>
enum {MF_SINGLESELECT=1,MF_ARROWS_SELECT=2,KMC_CONFIRM=3,MEL_ITEM=4,CMD_MENU_EXIT=5,
      CMD_MENU_PAGE_UP,CMD_MENU_PAGE_DOWN,MSG_OK,MSGCH_PLAIN,MATCH_ITEM,MATCH_FEATURE,MATCH_SHOP};
using command_type=int;
using stash_match_type=int;
using stash_sort_mode=int;
const int STASH_SORT_TYPE=1;
namespace ui {
shared_ptr<Widget> current;
shared_ptr<Widget> top_layout(){return current;}
}
struct menu_letter {int i=0;int operator++(int){return 'a'+(i++%26);}};
struct MenuEntry {
    string text;
    MenuEntry(string s,int level,int qty,int key):text(s){assert(level==MEL_ITEM&&qty==1&&key);}
};
deque<string> script;
vector<string> titles,options;
int pages,reads,helps,displays,failures,checks,inventory_queries,collection_queries;
vector<string> menu_tags;
bool descent,local_only;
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
    vector<MenuEntry*> entries;
    Menu(int flags,const string&tag,int key){assert(flags==(MF_SINGLESELECT|MF_ARROWS_SELECT)&&key==KMC_CONFIRM);menu_tags.push_back(tag);}
    ~Menu(){for(auto e:entries)delete e;}
    void set_title(string s){titles.push_back(s);}
    void set_more(string){}
    void add_entry(MenuEntry* e){entries.push_back(e);}
    void set_hovered(int i){assert(i==0);}
    bool process_command(int k){if(k==CMD_MENU_EXIT)return false;++pages;return true;}
    vector<MenuEntry*> show(){
        auto parent=ui::current;
        ui::current=m_ui.popup;
        options.clear();
        for(auto e:entries)options.push_back(e->text);
        assert(options.front()=="Cancel");
        while(true){
            assert(!script.empty());
            string input=script.front();script.pop_front();
            if(input=="Up"||input=="Down"||input=="Drag"||input=="Exit"){
                gesture(*m_ui.vbox,input=="Drag"||input=="Exit"?"Cancel":input,input=="Drag"?"drag":"tap");
                if(alive)continue;
                ui::current=parent;return {entries.at(1)};
            }
            ui::current=parent;
            if(input=="HUP"){crawl_state.seen_hups=true;return {entries.at(1)};}
            if(input=="swap"){ui::current=make_shared<Widget>();return {entries.at(1)};}
            if(input=="multi")return {entries.at(0),entries.at(1)};
            if(input=="none")return {};
            for(auto e:entries)if(input==e->text)return {e};
            fprintf(stderr,"Missing %s in %s\n",input.c_str(),titles.back().c_str());abort();
        }
    }
};
''' + r'''
struct input_history {
    list<string> history={"first","second","=wand"};
    list<string>::iterator pos=history.end();
    void go_end(){pos=history.end();}
    const string *prev(){
        if(history.empty())return nullptr;
        if(pos==history.begin())pos=history.end();
        return &*--pos;
    }
} search_history;
string lastsearch,raw,pattern,notice;
struct stash_search_reader {
    char* buf;
    stash_search_reader(char*b,int):buf(b){}
    int read_line(){++reads;strcpy(buf,raw.c_str());return 0;}
};
void show_stash_search_help(){++helps;}
void redraw_screen(){}
void update_screen(){}
string stash_search_prompt(){return "";}
void msgwin_prompt(string){}
void msgwin_reply(string){}
void clear_messages(){}
void canned_msg(int){}
void mprf(int,string s){notice=s;}
struct {bool regex_search=false;} Options;
struct base_pattern {
    string text;
    base_pattern(string s,bool=false):text(s){}
    bool valid()const{return text!="*"&&text!="[invalid";}
    static bool is_lua_pattern(const string&){return false;}
};
using text_pattern=base_pattern;
using plaintext_pattern=base_pattern;
using lua_text_pattern=base_pattern;
struct Loc {string label;string describe()const{return label;}};
struct Item {int base_type,quantity=1;bool defined()const{return base_type!=0;}};
const char* item_class_name(int t){return t==1?"Potions":"Weapons";}
struct stash_search_result {
    string match;
    struct {Loc id;}pos;
    Item item;
    int match_type=0,duplicates=0,duplicate_piles=0;
    bool in_inventory=false,useless=false,collapse=false;
    int token=0;
};
using Results=vector<stash_search_result>;
Results pack,known,shown,full;
bool _compare_by_type(const stash_search_result &a,const stash_search_result &b){return a.match<b.match;}
bool _is_potentially_boring(const stash_search_result &r){return r.collapse;}
bool _is_duplicate_for_search(const stash_search_result &a,const stash_search_result &b){return a.match==b.match;}
bool _is_useless_result(const stash_search_result &r){return r.useless;}
Results _inventory_search(const base_pattern&){++inventory_queries;return pack;}
struct StashTracker {
    void update_corpses(){}
    void update_identification(){}
    void get_matching_stashes(const base_pattern &p,Results &v,bool here){
        ++collection_queries;local_only=here;pattern=p.text;
        for(auto &r:known)if(!here||r.pos.id.label=="D:1")v.push_back(r);
    }
    bool display_search_results(Results &v,int&,bool &filter,bool&,base_pattern*,bool,size_t){
        ++displays;
        if(filter){shown=v;filter=false;return true;}
        full=v;return false;
    }
    void search_stashes(string);
} tracker;
''' + limit + "\n" + touch + "\n" + picker + "\n" + wrapper + "\n" + loop.replace(wrapper, "") + r'''
void check(bool ok,const char* desc){++checks;if(!ok){fprintf(stderr,"FAIL %s\n",desc);++failures;}}
void run(deque<string> input,string term=""){
    titles.clear();options.clear();script=input;shown.clear();full.clear();notice.clear();
    inventory_queries=collection_queries=displays=reads=pages=0;pattern.clear();
    crawl_state.seen_hups=false;ui::current.reset();
    tracker.search_stashes(term);
    check(script.empty(),"touch input consumed");
}
stash_search_result result(string name,string loc,int type,int id){
    stash_search_result r;r.match=name;r.pos.id.label=loc;r.item={type,1};
    r.match_type=type?MATCH_ITEM:MATCH_FEATURE;r.token=id;return r;
}
int main(){
    script={"direct"};
    check(revival_touch_pick("Direct picker",{"one","direct"},"test-picker")==1,
          "shared helper returns selected label index");
    check(menu_tags.back()=="test-picker","shared helper forwards menu tag");
    script.clear();menu_tags.clear();ui::current.reset();
    lastsearch="=wand";
    known={result("=scroll/.*","D:1",1,1),result("axe","Orc:2",2,2),result("altar","D:1",0,3)};
    pack={result("wand","D:1",2,4)};pack.front().in_inventory=true;
    run({"By item type","Potions"});
    if(reads){fprintf(stderr,"FAIL Find items forced a line reader before touch selection\n");return 1;}
    check(shown.size()==1&&shown[0].token==1&&pattern=="..","type filter retains real result");
    check(lastsearch=="=wand"&&!reads,"browsing preserves previous text search");
    run({"By location","Inventory"});
    check(shown.size()==1&&shown[0].in_inventory,"inventory only");
    run({"By location","Orc:2"});
    check(shown.size()==1&&shown.front().token==2,"known place only");
    run({"By item type","Dungeon features"});
    check(shown.size()==1&&shown.front().token==3,"feature results");
    run({"This level"});
    check(shown.size()==2&&local_only&&!inventory_queries&&pattern==".","current level semantics");
    descent=true;run({"All known places"});
    check(local_only&&shown.size()==3&&inventory_queries==1,"descent excludes remote stash");
    descent=false;run({"At waypoints"});
    check(pattern=="*","stock waypoint token");
    run({"Search help","Drag","Down","Up","Recent searches","second"});
    check(helps==1&&pages==2&&lastsearch=="second"&&pattern=="second"&&!reads,"history, help, paging");
    for(string key:{"Exit","Cancel","none","multi","HUP","swap"}){
        run({key});check(!reads&&!displays&&!collection_queries&&lastsearch=="second","safe abort");
    }
    run({"By item type","Cancel"});
    check(!displays&&lastsearch=="second","cancel before filtering");
    raw="/wand.*";run({"Text search"});check(reads==1&&pattern=="wand.*","regex reader");
    raw="";run({"Text search"});check(lastsearch=="/wand.*"&&pattern=="wand.*","repeat");
    run({},"shop");check(!reads&&titles.empty()&&pattern=="shop","noninteractive caller");
    pack.clear();known.clear();run({"All known places"});
    check(!displays&&notice.find("Can't find")!=string::npos,"nothing known");
    for(int n:{399,400,401}){
        known.clear();
        for(int i=0;i<n;++i)known.push_back(result("object "+to_string(i),"D:1",i==400?2:1,i));
        if(n<401){
            run({"All known places"});
            check(shown.size()==size_t(n)&&titles.size()==1,"stock cap inclusive");
        }else{
            run({"All known places","Weapons"});
            check(shown.size()==1&&shown.front().token==400,"narrow beyond 400");
            run({},"..");
            check(!displays&&notice.find("Too many")!=string::npos,"original search limit");
        }
    }
    for(auto &r:known){r.item.base_type=1;r.match="x"+to_string(r.token);}
    known.back().match="/[invalid";
    run({"By item type","Potions","/[invalid"});
    check(shown.size()==1&&shown[0].token==400&&pattern=="..","labels are not patterns");
    for(auto &r:known)r.match="same";
    run({"All known places","Matches 401-401"});
    check(shown.size()==1&&shown.front().token==400,"large single group retains last match");
    for(auto &r:known)r.collapse=true;
    run({"All known places"});
    check(shown.size()==1&&shown[0].duplicate_piles==400&&full.size()==401,"dedup precedes cap");
    for(auto &r:known)r.useless=true;
    run({"All known places"});
    check(shown.empty()&&full.size()==401,"hidden results still recoverable");
    // Quantities and piles are different. A duplicate run belongs to the
    // same page as its representative, even at an exact page boundary.
    for(bool features:{false,true}){
        known.clear();
        vector<int> expected;
        for(int i=0;i<801;++i){
            auto r=result("same visible label","D:1",features?0:1,i);
            known.push_back(r);
            if(i==0||i==399||i==400||i==799||i==800){
                r.collapse=true;r.item.quantity=17;
                for(int j=0;j<3;++j)known.push_back(r);
            }
        }
        for(auto &r:known)expected.push_back(r.token);
        vector<int> actual,unique;
        for(string range:{"Matches 1-400","Matches 401-800","Matches 801-801"}){
            run({"All known places",range});
            check(shown.size()<=400&&displays==2&&!shown.empty(),"bounded default and expanded pages");
            for(auto &r:shown)unique.push_back(r.token);
            for(auto &r:full)actual.push_back(r.token);
        }
        check(expected==actual,"all raw piles or features exactly once in original groups");
        check(unique.size()==801,"all representatives retained");
        for(int i=0;i<801;++i)assert(unique.at(i)==i);
    }
    run({"All known places","Cancel"});
    check(!displays,"cancel numbered subset");
    known={result("weapon","D:1",2,1)};
    lastsearch.clear();search_history.history.clear();
    run({"Cancel"});
    check(find(options.begin(),options.end(),"Recent searches")==options.end(),"no empty history picker");
    search_history.history={"=weapon"};
    run({"Recent searches","Cancel"});
    check(lastsearch.empty()&&search_history.pos==search_history.history.end(),"cancel recent preserves cursor");
    run({"Recent searches","=weapon"});
    check(lastsearch=="=weapon"&&pattern=="weapon"&&!reads,"one prior literal search");
    search_history.history={"ring","ring","=weapon","book"};
    run({"Recent searches","Cancel"});
    check(options==vector<string>{"Cancel","=weapon","book","ring"},"distinct recent searches, newest first");
    raw="";run({"Text search"});
    check(reads==1&&pattern=="weapon","cancelled browse leaves keyboard repeat intact");
    if(failures)return 1;
    printf("PASS %d stash browsing, history, narrowing and search loop checks\n",checks);
    return failures?1:0;
}
'''
with tempfile.TemporaryDirectory(prefix="stash-browse-") as tmp:
    src = Path(tmp) / "search.cc"
    exe = Path(tmp) / "search"
    src.write_text(program)
    subprocess.run(["clang++", "-std=c++17", "-DREVIVAL_IOS", "-DUSE_TILE_LOCAL",
                    "-fsanitize=address", str(src), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
