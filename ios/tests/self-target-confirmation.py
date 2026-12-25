#!/usr/bin/env python3
"""Exercise extracted self-target and yes/no prompt routes on a host."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
GAME = ROOT / "crawl-ref/source"


def block_after(text, marker):
    start = text.index(marker)
    brace = text.index("{", start)
    depth = 0
    for pos in range(brace, len(text)):
        if text[pos] == "{":
            depth += 1
        elif text[pos] == "}":
            depth -= 1
            if depth == 0:
                return text[start:pos + 1]
    raise AssertionError(f"unterminated block: {marker}")


def main():
    directn = block_after((GAME / "directn.cc").read_text(),
                          "bool direction_chooser::move_is_ok() const")
    yesno = block_after((GAME / "prompt.cc").read_text(),
                        "int yesno(const char *str, bool allow_lowercase")
    header = (GAME / "prompt.h").read_text()
    start = header.index("int yesno(")
    declaration = header[start:header.index(";", start) + 1]
    program = r'''#include <algorithm>
#include <cctype>
#include <climits>
#include <functional>
#include <iostream>
#include <map>
#include <string>
#include <vector>
using std::string; using std::vector;
enum { ESCAPE=27, MSGCH_PROMPT=1, MSGCH_EXAMINE_FILTER=2, MF_SINGLESELECT=1,
 MF_ANYPRINTABLE=2, MF_ALLOW_FORMATTING=4, MF_ARROWS_SELECT=8,
 MEL_ITEM=1, MEL_TITLE=2, KMC_CONFIRM=3, LOS_NO_TRANS=0, MOUSE_MODE_YESNO=4,
 TILEG_PROMPT_YES=5, TILEG_PROMPT_NO=6 };
enum class confirm_prompt_type { none, cancel, prompt };
enum class easy_confirm_type { all, safe, none };
namespace { struct Opt { bool prompt_menu=true;
 confirm_prompt_type allow_self_target=confirm_prompt_type::prompt;
 easy_confirm_type easy_confirm=easy_confirm_type::none; } Options;
struct State { bool seen_hups=false,need_save=true; bool is_repeating_cmd(){return false;}
 bool game_is_hints_tutorial(){return false;} } crawl_state; }
int lua_answer = -1;
struct maybe_bool {
    bool is_bool() const { return lua_answer >= 0; }
    operator bool() const { return lua_answer == 1; }
};
struct Clua { maybe_bool callmaybefn(const char*, const char*, const char*) { return {}; } } clua;
struct unwind_bool { unwind_bool(bool&,bool){} };
namespace activity_interrupt { enum { force=0 }; }
void interrupt_activity(int){}
string make_stringf(const char *fmt, ...) { return fmt; }
void mprf(int,const char*,...){}
void clear_messages(){}
string get_last_messages(int, bool) { return "last prompt"; }
void RevivalSetYesNoInteractionPrompt(const char*) {}
void RevivalClearYesNoInteractionPrompt() {}
int toupper_safe(int c){return std::toupper(static_cast<unsigned char>(c));}
bool isaalpha(int c){return std::isalpha(static_cast<unsigned char>(c));}
bool key_is_escape(int c){return c==ESCAPE;}
using explicit_keymap=std::map<int,int>;
struct MenuEntry {
    string label;
    vector<int> hotkeys;
    MenuEntry(const string& text, int, int=0, int key=0) : label(text) {
        if (key) hotkeys.push_back(key);
    }
    void add_hotkey(int key) { hotkeys.push_back(key); }
    void add_tile(int) {}
    void wrap_text() {}
};
int tile_def(int) { return 0; }
int input, menu_shows, keyboard_reads;
bool in_layout = true;
struct Menu {
    std::function<int(int)> f_keyfilter;
    vector<MenuEntry*> entries;
    int flags, context, hovered = 0;
    Menu(int f, const char*, int kmc) : flags(f), context(kmc) {}
    bool is_set(int f) { return (flags & f) != 0; }
    void set_title(MenuEntry*) {}
    void add_entry(MenuEntry* e) { entries.push_back(e); }
    void set_hovered(int i) {
        // Menu::set_hovered clamps the requested index to the last row.
        hovered = std::min(i, static_cast<int>(entries.size()) - 1);
    }
    void set_more(const string&) {}
    void show() {
        if (++menu_shows > 1 || context != KMC_CONFIRM || entries.size() != 2
            || entries[0]->label != "Yes" || entries[0]->hotkeys.at(0) != 'Y'
            || entries[1]->label != "No" || entries[1]->hotkeys.at(0) != 'N'
            || hovered != 1)
            throw "Invalid confirmation rows, focus or repeated menu";
    }
    vector<MenuEntry*> selected_entries() {
        if (input == ESCAPE) return {};
        if (input == '\r') return {entries.at(hovered)};
        return {entries.at(input == 'Y' ? 0 : 1)};
    }
    int getkey() { return input == ESCAPE ? ESCAPE : UCHAR_MAX + 1; }
};
namespace ui {
    bool has_layout() { return in_layout; }
    int getch(int) {
        if (++keyboard_reads > 1) throw "Repeated keyboard wait";
        return input;
    }
}
struct mouse_control { explicit mouse_control(int){} };
''' + declaration + '\n' + yesno + r'''
struct Moves { bool isCancel=false,isTarget=true,interactive=true,isValid=true; };
struct Behaviour { bool targeted()const{return true;} };
struct HitFunc { bool can_affect_unseen()const{return false;} };
struct You { int current_vision=1; int pos()const{return 1;} bool see_cell(int)const{return true;} } you;
bool cell_see_cell(int,int,int){return true;} int grid_distance(int,int){return 0;}
struct direction_chooser { Moves moves; Behaviour *behaviour; confirm_prompt_type self;
 bool unrestricted=false,harmful_to_player=false; HitFunc *hitfunc=nullptr;
 direction_chooser(Moves m,Behaviour*b,confirm_prompt_type s):moves(m),behaviour(b),self(s){}
 int target()const{return 1;} bool looking_at_you()const{return true;}
 bool targets_objects()const{return false;} bool targets_enemies()const{return true;}
 bool move_is_ok() const;
};
''' + directn + r'''
int main() {
#ifdef REVIVAL_IOS
    const bool ios = true;
#else
    const bool ios = false;
#endif
    using Policy = confirm_prompt_type;
    int bad = 0, checks = 0;
    Behaviour behaviour;
    auto check = [&](const char *name, int key, bool expected, bool prompt,
                     Policy self = Policy::prompt, bool interactive = true) {
        input = key;
        menu_shows = keyboard_reads = 0;
        Moves m;
        m.interactive = interactive;
        direction_chooser d(m, &behaviour, self);
        bool accepted = d.move_is_ok();
        ++checks;
        if (accepted != expected || menu_shows != (prompt && ios)
            || keyboard_reads != (prompt && !ios)) {
            ++bad;
            std::cerr << "FAIL " << name << " menus=" << menu_shows
                      << " keyboard=" << keyboard_reads << " accepted=" << accepted << '\n';
        }
    };
    check("Yes", 'Y', true, true);
    check("No", 'N', false, true);
    check("Default No", '\r', false, true);
    check("Cancel", ESCAPE, false, true);
    Options.prompt_menu = false; // Targeting already has a layout.
    check("Targeting layout", 'Y', true, true);
    Options.prompt_menu = true;
    in_layout = false;
    check("Tile menu option", 'Y', true, true);
    in_layout = true;
    crawl_state.seen_hups = true;
    check("Hangup", 'Y', false, false);
    crawl_state.seen_hups = false;
    check("Automatic targeting", 'Y', false, false, Policy::prompt, false);
    check("Forbidden", 'Y', false, false, Policy::cancel);
    check("Allowed", 'N', true, false, Policy::none);
    Options.allow_self_target = Policy::cancel;
    check("Option forbids", 'Y', false, false);
    Options.allow_self_target = Policy::none;
    check("Option allows", 'N', true, false);
    Options.allow_self_target = Policy::prompt;
    lua_answer = 0;
    check("Lua denies", 'Y', false, false);
    lua_answer = 1;
    check("Lua approves", 'N', true, false);
    std::cout << (ios ? "REVIVAL_IOS" : "ordinary") << ": "
              << (checks - bad) << "/" << checks << " passed\n";
    return bad != 0;
}
'''
    with tempfile.TemporaryDirectory(prefix="self-target-") as td:
        cpp = Path(td) / "self-target.cpp"
        cpp.write_text(program)
        for label, define in (("baseline", []), ("REVIVAL_IOS", ["-DREVIVAL_IOS=1"])):
            exe = Path(td) / label
            subprocess.run(["clang++", "-std=c++14", "-Wall", "-Wextra", *define,
                            str(cpp), "-o", str(exe)], check=True)
            subprocess.run([str(exe)], check=True, timeout=10)


if __name__ == "__main__":
    main()
