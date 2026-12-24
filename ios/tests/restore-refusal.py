#!/usr/bin/env python3
"""Exercise restore refusal and menu routing with a synthetic package double."""
from pathlib import Path
import subprocess
import tempfile

game = Path(__file__).resolve().parents[2] / "crawl-ref/source"


def function(file, signature):
    source = (game / file).read_text()
    assert source.count(signature) == 1
    start = source.index(signature)
    return source[start:source.index("\n}", start) + 2] + "\n"


restore = function("files.cc", "bool restore_game(const string& filename)")
restart = function("end.cc", "bool crawl_should_restart(game_exit exit)")
bypass = function("startup.cc", "static bool _exit_type_allows_menu_bypass(game_exit exit)")
driver = r'''
#include "game-exit-type.h"
#include <cstdio>
#include <string>
#include <stdexcept>
using std::string;
enum { GAME_TYPE_UNSPECIFIED, GAME_TYPE_SPRINT, GAME_TYPE_TUTORIAL };
struct { int last_type; bool bypassed_startup_menu; } crawl_state;
struct Setting { bool to_bool(bool) const { return false; } };
struct { Setting restart_after_game; bool restart_after_save, newgame_after_quit; } Options;
static int questions, opened, aborted, destroyed, written, removed, calls;
static bool late, approve, success;
struct corrupted_save : std::runtime_error { using std::runtime_error::runtime_error; };
struct Fatal {};
[[noreturn]] void fail(const char *) { throw Fatal{}; }
[[noreturn]] void game_ended(game_exit why, const string & = "") { throw why; }
string make_stringf(const char *fmt, const char *) { return fmt; }
bool yesno(const char *msg, bool lowercase, int answer) {
    if (answer != 'n' || !lowercase || string(msg).find("delete") == string::npos)
        throw std::logic_error("missing default-No deletion question");
    ++questions;
    return approve;
}
struct package {
    bool discard = false;
    package() { ++opened; }
    void abort() { discard = true; ++aborted; }
    void unlink() { discard = true; ++removed; }
    ~package() { if (!discard) ++written; ++destroyed; }
};
struct { package *save; } you;
bool _restore_game(const string &file) {
    if (++calls != 1 || file != "QA.cs") throw std::logic_error("unexpected restore");
    if (success) return true;
    if (late) you.save = new package;
    throw corrupted_save("synthetic incomplete record");
}
''' + restore + restart + bypass + r'''
int main() {
    int failures = 0;
    for (int previous : {GAME_TYPE_UNSPECIFIED, GAME_TYPE_SPRINT, GAME_TYPE_TUTORIAL})
    for (bool after_open : {false, true}) {
        late = after_open;
        calls = questions = opened = aborted = destroyed = written = removed = 0;
        crawl_state.last_type = previous;
        crawl_state.bypassed_startup_menu = true;
        bool menu = false;
        try { (void)restore_game("QA.cs"); }
        catch (const Fatal &) {
#ifndef REVIVAL_IOS
            menu = true; // historical non-iOS behavior
#endif
        }
        catch (game_exit why) {
#ifdef REVIVAL_IOS
            menu = why == game_exit::abort && crawl_should_restart(why)
                   && !_exit_type_allows_menu_bypass(why)
                   && crawl_state.last_type == GAME_TYPE_UNSPECIFIED;
#endif
        }
        bool safe = menu && calls == 1 && questions == 1 && !removed && !written;
#ifdef REVIVAL_IOS
        safe = safe && opened == int(late) && aborted == opened
               && destroyed == opened && !you.save;
#endif
        if (!safe) {
            std::printf("FAIL refusal previous=%d opened=%d menu=%d aborts=%d releases=%d\n",
                        previous, opened, menu, aborted, destroyed);
            ++failures;
        }
        if (you.save) { you.save->abort(); delete you.save; you.save = nullptr; }
    }
    calls = questions = removed = 0;
    late = false;
    approve = true;
    if (restore_game("QA.cs") || questions != 1 || calls != 1) ++failures;
    calls = questions = 0;
    success = true;
    if (!restore_game("QA.cs") || questions || calls != 1) ++failures;
    return failures ? 1 : 0;
}
'''
with tempfile.TemporaryDirectory(prefix="restore-refusal-") as folder:
    cpp = Path(folder) / "refusal.cc"
    cpp.write_text(driver)
    for label, flags in (("ordinary", []), ("iOS", ["-DREVIVAL_IOS=1"])):
        exe = cpp.with_suffix("")
        subprocess.run(["clang++", "-std=c++14", "-I", str(game), *flags,
                        str(cpp), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True, timeout=10)
        print("PASS", label, "six restore refusals and two dispatch controls")
