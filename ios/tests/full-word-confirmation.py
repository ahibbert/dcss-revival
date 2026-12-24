#!/usr/bin/env python3
"""Exercise full-word confirmations through the real prompt function and a menu double."""
from pathlib import Path
import subprocess
import tempfile

src = Path(__file__).resolve().parents[2] / "crawl-ref/source"
text = (src / "prompt.cc").read_text()
start = text.index("// Like yesno, but requires a full")
code = text[start:text.index("// jmf: general helper", start)]
program = r'''
#include <cassert>
#include <cstdio>
#include <string>
#include <cstring>
#include <cstdarg>
#include <functional>
#include <vector>
using namespace std;
enum { CK_ESCAPE=27, CK_ENTER=13, CK_BKSP=8, CK_MOUSE_CMD=-9998, CK_MOUSE_B1,
       CK_MOUSE_B2, CK_MOUSE_CLICK=-9992, CK_NO_KEY=-9989, CK_REDRAW=-9990 };
enum { MSGCH_PROMPT, MOUSE_MODE_PROMPT, KMC_CONFIRM, MF_SINGLESELECT=1,
       MF_ARROWS_SELECT=2, MEL_ITEM, MEL_TITLE, DARKGREY, LIGHTGREY, YELLOW };
enum { CANCEL=600, WORD, CONFIRM, HANGUP, LATE_HANGUP };
struct { bool seen_hups; } crawl_state;
int failures, total, read_line, popups, focus_errors;
vector<int> events;
string expected, typed;
bool key_is_escape(int key) { return key==CK_ESCAPE || key==7 || key==-1; }
string uppercase_string(string s) { for(auto& c:s)c=toupper(c);return s; }
string replace_all(string s, const string& from, const string& to) {
    size_t i=0;
    while ((i=s.find(from,i)) != string::npos) {
        s.replace(i,from.size(),to); i+=to.size();
    }
    return s;
}
// Stand in for Crawl's editor to check which keys the prompt delegates.
struct resumable_line_reader {
    char *buf;
    size_t limit;
    resumable_line_reader(char *b,size_t size):buf(b),limit(size){*buf=0;}
    int putkey(int key) {
        size_t len=strlen(buf);
        if (key==CK_ENTER) return 0;
        if (key==21 || key==23) *buf=0; // Ctrl-U / Ctrl-W on one word
        else if (key==CK_BKSP && len) buf[len-1]=0;
        else if (key>=32 && key<127 && len+1<limit) {
            buf[len]=key;
            buf[len+1]=0;
        }
        return -1;
    }
};
void flush_prev_message() {}
void mprf(int,const char*,...) {}
struct mouse_control { explicit mouse_control(int mode){assert(mode==MOUSE_MODE_PROMPT);} };
int cancellable_get_line(char *s,int size) {
    ++read_line;
    snprintf(s,size,"%s",typed.c_str());
    return typed.empty();
}
struct MenuEntry {
    string text;
    bool enabled=true;
    int colour=0;
    vector<int> hotkeys;
    MenuEntry(string s,int,int=0,int k=0):text(s){if(k)hotkeys.push_back(k);}
    virtual string _get_text_preface() const {return "key"; }
    void set_enabled(bool b){ enabled=b; }
    void wrap_text() {}
    virtual ~MenuEntry()=default;
};
struct Text { void set_wrap_text(bool){} };
struct Menu {
    Text title;
    struct {Text *title;} m_ui{&title};
    vector<MenuEntry*> rows;
    int hovered=-1,last=0;
    string question;
    function<int(int)> f_keyfilter;
    Menu(int flags,string,int context) {
        assert((flags&MF_SINGLESELECT) && context==KMC_CONFIRM);
    }
    ~Menu(){for(auto r:rows)delete r;}
    void add_entry(MenuEntry* r){rows.push_back(r);}
    void set_title(string s){question=s;}
    void set_title(MenuEntry* q){question=q->text;delete q;}
    void set_more(const string&){}
    void set_hovered(int index){hovered=min(index,int(rows.size())-1);}
    int getkey()const{return last;}
    vector<MenuEntry*> show(){
        ++popups;
        assert(question=="Danger for a test character?" && rows.size()==3);
        if(hovered!=0) ++focus_errors;
        assert(rows[0]->text=="Cancel" && rows[0]->enabled);
        assert(rows[1]->text.find(uppercase_string(expected))!=string::npos);
        assert(rows[1]->enabled==(popups==1) && rows[2]->enabled==(popups==2));
        assert(popups<=2 && f_keyfilter);
        while(!events.empty()){
            int e=events.front(); events.erase(events.begin());
            if(e==HANGUP){crawl_state.seen_hups=true;return {};}
            if(e==LATE_HANGUP){crawl_state.seen_hups=true;e=CONFIRM;}
            if(e>=CANCEL && e<=CONFIRM){
                hovered=e-CANCEL;
                if(!rows[hovered]->enabled)continue;
                assert(!rows[hovered]->hotkeys.empty());
                e=CK_MOUSE_B1;
            }
            last=f_keyfilter(e);
            if(last==CK_ESCAPE)return {};
            if(last==CK_MOUSE_B1 || last==CK_ENTER || last==' ')return {rows[hovered]};
            for(auto r:rows)if(r->enabled&&r->hotkeys[0]==last)return {r};
        }
        return {}; // Test stops at an unanswered prompt.
    }
};
''' + code + r'''
void test(const char *label, vector<int> input, bool answer, int count, string keyboard="") {
    ++total;
    read_line=popups=0;
    crawl_state.seen_hups=false;
    events=input;
    typed=keyboard;
    bool got=confirm_prompt(expected.c_str(),"Danger for %s?","a test character");
#ifdef REVIVAL_IOS
    bool route=popups==count && !read_line;
#else
    bool route=popups==0 && read_line==1;
#endif
    if(got!=answer || !route){
        fprintf(stderr,"FAIL %s %s answer=%d popups=%d line=%d\n",
                expected.c_str(),label,got,popups,read_line);
        ++failures;
    }
}
int main(){
    for(string word:{"yes","quit","wiz","explore"}){
        expected=word;
        string mixed=word;
        mixed.front()=toupper(mixed.front());
        vector<int> keys(mixed.begin(),mixed.end());
        keys.push_back(CK_ENTER);
#ifdef REVIVAL_IOS
        test("two deliberate taps",{WORD,CONFIRM},true,2);
        test("first alone",{WORD},false,2);
        test("repeat same row",{WORD,WORD,WORD,CANCEL},false,2);
        test("disabled confirm",{CONFIRM,CONFIRM,CANCEL},false,1);
        test("cancel",{CANCEL},false,1);
        test("cancel second",{WORD,CANCEL},false,2);
        test("escape",{CK_ESCAPE},false,1);
        test("escape second",{WORD,CK_ESCAPE},false,2);
        test("return",{CK_ENTER,WORD,CONFIRM},false,1);
        test("invalid Return closes",{'!',CK_ENTER,WORD,CONFIRM},false,1);
        test("Ctrl-G cancels",{7,WORD,CONFIRM},false,1);
        test("Ctrl-G after word",{WORD,7,CONFIRM},false,2);
        auto split=keys;
        split.insert(split.begin()+1,WORD);
        test("typing cannot cross a touch step",split,false,2);
        test("return second",{WORD,CK_ENTER,CK_ENTER},false,2);
        test("space",{WORD,' ',' ',CANCEL},false,2);
        test("outside",{CK_MOUSE_CLICK,CK_REDRAW,WORD,CK_MOUSE_CLICK,CANCEL},false,2);
        test("right click",{WORD,CK_MOUSE_B2},false,2);
        test("hangup",{HANGUP},false,1);
        test("hangup second",{WORD,HANGUP},false,2);
        test("late hangup",{WORD,LATE_HANGUP},false,2);
        test("unrelated hotkeys",{'1','2','3','y',CK_ENTER},false,1);
        test("one initial",{word[0],CK_ENTER},false,1);
        test("typed after touch",{WORD,word[0],CK_ENTER},false,2);
        auto corrected=keys;
        corrected.insert(corrected.begin(),{'x',CK_BKSP});
        test("backspace",corrected,true,1);
        for (int ctrl:{21,23}) {
            auto erased=keys;
            erased.insert(erased.end()-1,ctrl);
            test("erase before Return",erased,false,1);
        }
#endif
        test("full word",keys,true,1,mixed);
        test("wrong word",{'n','o',CK_ENTER},false,1,"no");
        test("cancel keyboard",{CK_ESCAPE},false,1);
    }
    if(focus_errors){fprintf(stderr,"FAIL default Cancel focus on %d menu shows\n",focus_errors);++failures;}
    printf("%d/%d passed\n",total-failures,total);
    return failures!=0;
}
'''
with tempfile.TemporaryDirectory(prefix="word-confirm-") as tmp:
    source = Path(tmp) / "word.cpp"
    source.write_text(program)
    for label, flags in (("ordinary", []), ("ios", ["-DREVIVAL_IOS=1"])):
        exe = Path(tmp) / label
        subprocess.run(["clang++", "-std=c++14", *flags, str(source), "-o", str(exe)],
                       check=True)
        print(label, flush=True)
        subprocess.run([str(exe)], check=True, timeout=10)
