#!/usr/bin/env python3
"""Exercise the production stat-gain loop with instrumented menu and Lua inputs."""
from pathlib import Path
import subprocess
import tempfile

game = Path(__file__).resolve().parents[2] / "crawl-ref/source"
src = (game / "player-stats.cc").read_text()
start = src.index("bool attribute_increase()")
body = src[start:src.index("static const char* descs[", start)]
program = r'''
#include <cassert>
#include <algorithm>
#include <cctype>
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <string>
#include <vector>
using namespace std;
enum { MUT_DIVINE_ATTRS, MSGCH_INTRINSIC_GAIN, HINT_CHOOSE_STAT,
       MOUSE_MODE_PROMPT, MSGCH_PROMPT, KMC_CONFIRM, MEL_ITEM, MEL_TITLE };
enum { MF_SINGLESELECT = 1, MF_ARROWS_SELECT = 2, MF_ALLOW_FORMATTING = 4,
       MF_ANYPRINTABLE = 8 };
enum { CK_ESCAPE=27, CK_MOUSE_CMD=-9998, CK_MOUSE_B1, CK_MOUSE_B2, CK_MOUSE_CLICK=-9992,
       CK_REDRAW=-9990, CK_NO_KEY, CK_ENTER=13, HUP=500, TOUCH_S, TOUCH_I, TOUCH_D };
#define CASE_ESCAPE case CK_ESCAPE:
enum stat_type { STAT_STR, STAT_INT, STAT_DEX };
enum class easy_confirm_type { all, safe };
struct { easy_confirm_type easy_confirm; } Options;
struct { bool stat_gain_prompt=false, seen_hups=false; } crawl_state;
struct {
    bool divine;
    bool has_mutation(int) const { return divine; }
    int strength() { return 12; }
    int intel() { return 13; }
    int dex() { return 14; }
} you;
int innate_stat(stat_type s) { return 10 + s; }
vector<int> input;
int changes[3], menus, reads, hooks, redraws, warnings;
string lua;
struct {
    bool callfn(const char*, int, int) { ++hooks; return !lua.empty(); }
    void fnreturns(const char*, string *s) { *s = lua; }
} clua;
int toupper_safe(int k) {
    if (k < 0 || k > 255) throw "non-character passed to C toupper";
    return toupper(k);
}
template<typename... Args> string make_stringf(const char *fmt, Args... args) {
    char buffer[256];
    snprintf(buffer, sizeof(buffer), fmt, args...);
    return buffer;
}
void mprf(int, const char *fmt, ...) {
    if (string(fmt).find("Uppercase") != string::npos) ++warnings;
}
void learned_something_new(int) {}
struct mouse_control { explicit mouse_control(int mode) { assert(mode == MOUSE_MODE_PROMPT); } };
void redraw_screen() { ++redraws; }
void update_screen() {}
void modify_stat(stat_type s, int change, bool suppress) {
    assert(change == 1 && !suppress);
    ++changes[s];
}
int next_event() {
    if (input.empty()) throw "Unexpected additional input wait";
    int key = input.front();
    input.erase(input.begin());
    if (key == HUP) { crawl_state.seen_hups = true; return CK_ESCAPE; }
    return key;
}
int getchm() {
    ++reads;
    const int k = next_event();
    // Allow baseline to finish, then fail the iOS route check.
    return k >= TOUCH_S && k <= TOUCH_D ? "SID"[k-TOUCH_S] : k;
}
struct MenuEntry {
    string text;
    vector<int> hotkeys;
    MenuEntry(string s, int, int=0, int key=0):text(s) { if (key) hotkeys.push_back(key); }
    void add_hotkey(int k) { hotkeys.push_back(k); }
    void wrap_text() {}
};
struct Menu {
    vector<MenuEntry*> entries;
    function<int(int)> f_keyfilter;
    int last=0;
    Menu(int flags, const string&, int context) {
        assert((flags & MF_SINGLESELECT) && context == KMC_CONFIRM);
    }
    void add_entry(MenuEntry* e) { entries.push_back(e); }
    void set_title(const string&) {}
    void set_more(const string&) {}
    int getkey() const { return last; }
    vector<MenuEntry*> show() {
        ++menus;
        assert(entries.size() == 3);
        const char *labels[] = {"Strength", "Intelligence", "Dexterity"};
        for (int i=0; i<3; ++i) {
            assert(entries[i]->text.find(labels[i]) != string::npos);
            assert(entries[i]->hotkeys.at(0) == "SID"[i]);
        }
        while (!crawl_state.seen_hups) {
            int key = next_event();
            int touch = (key>=TOUCH_S && key<=TOUCH_D) ? key-TOUCH_S : -1;
            last = touch<0 ? key : CK_MOUSE_B1;
            if (f_keyfilter) last = f_keyfilter(last);
            if (last == CK_ESCAPE) return {};
            if (last == CK_MOUSE_B1 && touch>=0) return {entries[touch]};
            // Simulate an already hovered row. Return must not pick it.
            if (last == CK_ENTER || last == ' ') return {entries.back()};
            for (auto e : entries)
                if (find(e->hotkeys.begin(), e->hotkeys.end(), last)!=e->hotkeys.end())
                    return {e};
        }
        return {};
    }
};
''' + body + r'''
static int failures, total;
void exercise(const char *label, vector<int> events, int stat, bool divine=false,
              string answer="", bool allow_lower=false) {
    ++total;
    input = events;
    you.divine = divine;
    lua = answer;
    Options.easy_confirm = allow_lower ? easy_confirm_type::all : easy_confirm_type::safe;
    fill(changes, changes+3, 0);
    crawl_state = {};
    hooks = reads = menus = warnings = redraws = 0;
    bool ok = attribute_increase() == (stat >= 0);
    ok &= input.empty() && hooks == 1 && crawl_state.stat_gain_prompt;
    for (int i=0; i<3; ++i)
        ok &= changes[i] == (i==stat ? (divine ? 4 : 2) : 0);
#ifdef REVIVAL_IOS
    ok &= !reads && (menus>0) == !events.empty();
#else
    ok &= !menus && (reads>0) == !events.empty();
    if (events.size() && events.front()==CK_REDRAW) ok &= redraws==1;
#endif
    if (!ok) {
        fprintf(stderr, "FAIL %s menus=%d keyboard=%d changes=%d,%d,%d\n",
                label,menus,reads,changes[0],changes[1],changes[2]);
        ++failures;
    }
}
int main() {
    for (bool divine : {false,true})
        for (int i=0; i<3; ++i)
            exercise("stat gain", {TOUCH_S+i}, i, divine);
    exercise("dismiss and retry", {CK_ESCAPE,TOUCH_D},2);
    exercise("no selection on interruption", {HUP},-1);
    exercise("Lua", {},1,false,"i");
    exercise("Lua declines", {TOUCH_D},2,true,"?");
    exercise("uppercase", {'S'},0);
    exercise("lowercase rejected", {'d','I'},1);
    exercise("lowercase allowed", {'d'},2,false,"",true);
    exercise("redraw", {CK_REDRAW,'I'},1);
    exercise("noise", {CK_ENTER,' ',CK_MOUSE_CLICK,CK_MOUSE_CMD,CK_MOUSE_B2,TOUCH_S},0);
    printf("%d/%d passed\n",total-failures,total);
    return failures != 0;
}
'''
with tempfile.TemporaryDirectory(prefix="stat-gain-") as td:
    source = Path(td) / "check.cpp"
    source.write_text(program)
    for variant, flags in (("ordinary", []), ("ios", ["-DREVIVAL_IOS=1"])):
        exe = Path(td) / variant
        subprocess.run(["clang++", "-std=c++14", *flags, str(source), "-o", str(exe)],
                       check=True)
        print(variant, flush=True)
        subprocess.run([str(exe)], check=True, timeout=10)
