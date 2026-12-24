#!/usr/bin/env python3
"""Check touch dispatch up to save_game(true). No game or storage is opened."""
from pathlib import Path
import subprocess
import tempfile

game = Path(__file__).resolve().parents[2] / "crawl-ref/source"


def cut(name, marker, start, end):
    s = (game / name).read_text()
    i = s.index(start, s.index(marker))
    return s[i:s.index(end, i)]


system = cut("tilereg-cmd.h", "ct_system_commands", "ct_system_commands", "};")
place = cut("tilereg-grid.cc", "bool GridRegion::place_cursor(wm_mouse_event",
            "bool GridRegion::place_cursor(wm_mouse_event", "\n}")
handle = cut("tilereg-cmd.cc", "int CommandRegion::handle_mouse",
             "int CommandRegion::handle_mouse", "\n}")
entry = cut("main.cc", "// n.b. CMD_SAVE_GAME_NOW", "add_entry(",
            'add_entry(new CmdMenuEntry("Generate and view')
dispatch = cut("main.cc", "void process_command(command_type cmd", "if (cmd == CMD_GAME_MENU)",
               "switch (cmd)")
save = cut("main.cc", "void process_command(command_type cmd", "case CMD_SAVE_GAME_NOW:",
           "case CMD_QUIT:")
program = r'''
#include <cassert>
#include <cstdio>
#include <string>
#include <vector>
#define USE_TILE_LOCAL 1
#include "command-type.h"
static const command_type ''' + system + r'''};
enum { MOUSE_MODE_COMMAND, MOUSE_MODE_YESNO, MOUSE_MODE_MORE, MOUSE_MODE_PROMPT,
       NO_CURSOR = -1, CK_MOUSE_CMD = 99, MEL_ITEM = 1 };
static int mode = MOUSE_MODE_COMMAND, saves, openMenus;
static bool restart, cancel;
struct mouse_control { static int current_mode() { return mode; } };
struct wm_mouse_event { enum { LEFT, RIGHT, PRESS, RELEASE }; int px, py, button, event; };
struct coord_def { int x; coord_def(int x, int) : x(x) {} };
struct Item { int idx; bool empty() const { return idx < 0; } };
struct GridRegion {
    std::vector<Item> m_items;
    int cursor = NO_CURSOR;
    bool mouse_pos(int x, int y, int &cx, int &cy) { cx=x; cy=y; return x>=0 && y==0; }
    void place_cursor(int c) { cursor=c; }
    void place_cursor(coord_def c) { cursor=c.x; }
    unsigned cursor_index() { return cursor; }
    bool place_cursor(wm_mouse_event&, unsigned&);
};
struct CommandRegion : GridRegion {
    int m_last_clicked_item = -1;
    int handle_mouse(wm_mouse_event&);
};
struct Tiles { bool get_map_display() { return false; } } tiles;
void process_map_command(command_type) { assert(false); }
enum class game_exit { save };
bool crawl_should_restart(game_exit) { return restart; }
struct CmdMenuEntry {
    command_type cmd;
    CmdMenuEntry(std::string label, int, int, command_type c, bool popup) : cmd(c) {
        assert(!popup && c == CMD_SAVE_GAME_NOW);
        assert(label == (restart ? "Save and return to main menu" : "Save and exit"));
    }
};
struct GameMenu {
    command_type cmd = CMD_NO_CMD;
    GameMenu() { ++openMenus; }
    ~GameMenu() { --openMenus; }
    void add_entry(CmdMenuEntry *item) {
        if (!cancel) cmd = item->cmd;
        delete item;
    }
    void show() {
''' + entry + r'''
    }
};
void mpr(const char*) {}
void save_game(bool leave) { assert(leave && !openMenus); ++saves; }
void process_command(command_type cmd) {
''' + dispatch + r'''
    switch (cmd) {
''' + save + r'''
        default: assert(false);
    }
}
''' + place + '\n}\n' + handle + r'''
}
int main() {
    CommandRegion r;
    int covered = 0;
    for (auto cmd : ct_system_commands) r.m_items.push_back({cmd});
    for (int x=0; x < int(r.m_items.size()); ++x) {
        int id = r.m_items[x].idx;
        if (id != CMD_SAVE_GAME_NOW && id != CMD_GAME_MENU) continue;
        ++covered;
        wm_mouse_event tap{x, 0, wm_mouse_event::LEFT, wm_mouse_event::PRESS};
        int before = saves;
        for (int modal : {MOUSE_MODE_YESNO, MOUSE_MODE_MORE, MOUSE_MODE_PROMPT}) {
            mode = modal;
            assert(!r.handle_mouse(tap) && saves == before);
        }
        mode = MOUSE_MODE_COMMAND;
        tap.button = wm_mouse_event::RIGHT;
        assert(!r.handle_mouse(tap) && saves == before);
        tap.button = wm_mouse_event::LEFT;
        if (id == CMD_GAME_MENU) {
            cancel = true;
            assert(r.handle_mouse(tap) == CK_MOUSE_CMD && saves == before);
            cancel = false;
        }
        for (bool back : {false, true}) {
            restart = back;
            tap.event = wm_mouse_event::PRESS;
            assert(r.handle_mouse(tap) == CK_MOUSE_CMD);
            ++before;
            assert(saves == before);
            tap.event = wm_mouse_event::RELEASE;
            assert(!r.handle_mouse(tap) && saves == before);
        }
    }
    assert(covered == 2 && saves == 4);
    puts("PASS system Save and Game Menu dispatch, modal guards, cancel and release");
}
'''
with tempfile.TemporaryDirectory(prefix="save-touch-") as tmp:
    source = Path(tmp) / "save.cpp"
    source.write_text(program)
    exe = source.with_suffix("")
    subprocess.run(["clang++", "-std=c++14", "-I", str(game), str(source),
                    "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True, timeout=10)
