#!/usr/bin/env python3
"""Host probe for the production new-character name collision flow."""
from pathlib import Path
import os
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
source = (root / "crawl-ref/source/newgame.cc").read_text()


def extract(text, marker):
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
    raise AssertionError("unterminated C++ definition: " + marker)


choose = extract(source, "static void _choose_name(newgame_def& ng, newgame_def& choice)")
button_event = extract((Path(__file__).resolve().parents[2] / 'crawl-ref/source/outer-menu.cc').read_text(), 'bool MenuButton::on_event(const Event& event)')
helper_marker = "static bool _confirm_name_overwrite("
helper = extract(source, helper_marker) if helper_marker in source else ""
add_marker = "static void _add_menu_sub_item(shared_ptr<OuterMenu>& menu, int x, int y, const string& text"
add_item = extract(source[source.rindex(add_marker):], add_marker)

program = r'''
#include <algorithm>
#include <cstdio>
#include <cstring>
#include <deque>
#include <functional>
#include <memory>
#include <set>
#include <string>
#include <vector>
using namespace std;
enum
{
    CK_NO_KEY = 0,
    CK_MOUSE_CLICK = 1001,
    CK_MOUSE_CMD = 1002,
    CK_ESCAPE = 27,
    CK_ENTER = 13,
    CK_END = 14,
    CK_BKSP = 8,
    CONTROL_U = 21,
    BROWN = 1,
    LIGHTRED = 2,
    CYAN = 3,
    LIGHTGREY = 4,
    DARKGRAY = 5,
    STARTUP_HIGHLIGHT_CONTROL = 6,
    MAX_NAME_LENGTH = 32
};
#define CONTROL(c) CONTROL_U
struct newgame_def
{
    int species = 1, job = 2;
    string name, filename;
};
// newgame.cc's REVIVAL_IOS declaration is outside the extracted functions.
void RevivalSetPromptTextInput(bool) {}
namespace species
{
string name(int)
{
    return "Human";
}
} // namespace species
string get_job_name(int)
{
    return "Fighter";
}
bool is_vowel(char)
{
    return false;
}
string chop_string(string s, int, bool)
{
    return s;
}
bool is_good_name(const string &s, bool)
{
    return !s.empty();
}
void trim_string(string &s)
{
}
string get_save_filename(const string &s)
{
    return s + ".cs";
}
set<string> saved;
bool save_exists(const string &s)
{
    return saved.count(s);
}
string newgame_random_name()
{
    return "Random";
}
struct formatted_string
{
    string s;
    formatted_string() {}
    formatted_string(string v, int = 0) : s(v) {}
    template <class... A> void cprintf(const char *, A &&...) {}
    void textcolour(int) {}
};
struct Widget
{
    enum
    {
        HORZ,
        VERT,
        CENTER,
        STRETCH
    };
    virtual ~Widget() = default;
    void set_cross_alignment(int) {}
    void set_margin_for_sdl(int, int, int = 0, int = 0) {}
    void set_margin_for_crt(int, int, int, int) {}
};
struct Text : Widget
{
    void set_wrap_text(bool) {}
    void set_wrap_long_words(bool) {}
    Text() {}
    Text(const char *) {}
    Text(const formatted_string &) {}
    void set_text(const formatted_string &) {}
};
struct Box : Widget
{
    vector<shared_ptr<Widget>> children;
    Box(int) {}
    void add_child(shared_ptr<Widget> x) { children.push_back(x); }
};
#define USE_TILE_LOCAL 1
struct Event
{
    enum class Type
    {
        MouseEnter,
        MouseLeave,
        MouseDown,
        MouseUp,
        FocusIn,
        FocusOut,
        KeyDown
    };
    Type t;
    Type type() const { return t; }
};
struct MouseEvent : Event
{
    enum class Button
    {
        Left,
        Right
    };
    MouseEvent(Type t) : Event{t} {}
    Button button() const { return Button::Left; }
};
struct KeyEvent : Event
{
    int k;
    KeyEvent(int key) : Event{Type::KeyDown}, k(key) {}
    int key() const { return k; }
};
struct Bin
{
    bool on_event(const Event &) { return false; }
};
enum
{
    MOUSE_CURSOR_POINTER,
    MOUSE_CURSOR_ARROW,
    DRAG_OFF = -1,
    RELEASE_ONLY = -2
};
int numpad_to_regular(int k, bool)
{
    return k;
}
struct WM
{
    void set_mouse_cursor(int) {}
} window_manager;
auto wm = &window_manager;
struct MenuButton : Widget, Bin
{
    int id = 0, hotkey = 0, highlight_colour = 0;
    string description;
    void set_child(shared_ptr<Widget>) {}
    bool active = false, focused = false, hovered = false;
    function<bool()> send;
    bool activate() { return send(); }
    void _queue_allocation() {}
    bool on_event(const Event &);
    void on_activate_event(function<bool(const struct ActivateEvent &)> f) { callback = f; }
    function<bool(const struct ActivateEvent &)> callback;
};
''' + button_event + r'''

struct ActivateEvent
{
    shared_ptr<Widget> w;
    shared_ptr<Widget> target() const { return w; }
};
struct OuterMenu : Widget
{
    function<bool(const ActivateEvent &)> activation;
    vector<shared_ptr<MenuButton>> buttons;
    OuterMenu(bool, int, int) {}
    void add_button(shared_ptr<MenuButton> b, int, int) { buttons.push_back(b); }
    void on_activate_event(function<bool(const ActivateEvent &)> f) { activation = f; }
    void choose(int id)
    {
        for (auto b : buttons)
            if (b->id == id)
            {
                ActivateEvent e{b};
                if (b->callback && b->callback(e))
                    return;
                if (activation)
                    activation(e);
                return;
            }
    }
};
struct Popup : Widget
{
    function<bool(const KeyEvent &)> down, hotkey;
    shared_ptr<Widget> child;
    Popup(shared_ptr<Widget> w) : child(w) {}
    void on_keydown_event(function<bool(const KeyEvent &)> f) { down = f; }
    void on_hotkey_event(function<bool(const KeyEvent &)> f) { hotkey = f; }
};
struct Input
{
    bool touch;
    int value;
    int focused = 0;
};
deque<Input> inputs;
int aborts = 0, layout_depth = 0;
struct CrawlState
{
    bool seen_hups = false;
} crawl_state;
struct Abort
{
};
namespace game_exit
{
enum
{
    abort = 1
};
}
void game_ended(int)
{
    ++aborts;
    throw Abort{};
}
struct resumable_line_reader
{
    char *buf;
    resumable_line_reader(char *b, size_t) : buf(b) {}
    int putkey(int k)
    {
        if (k == CONTROL_U)
        {
            buf[0] = 0;
            return k;
        }
        if (k >= 32 && k < 127)
        {
            string s = buf;
            s.push_back(char(k));
            strcpy(buf, s.c_str());
        }
        return k;
    }
};
namespace ui
{
using Popup = ::Popup;
bool key_exits_popup(int k, bool)
{
    return k == CK_ESCAPE || k == CK_MOUSE_CMD;
}
vector<shared_ptr<Popup>> layouts;
void push_layout(shared_ptr<Popup> p)
{
    layouts.push_back(p);
    ++layout_depth;
}
void pop_layout()
{
    layouts.pop_back();
    --layout_depth;
}
void pump_events()
{
    if (inputs.empty())
    {
        crawl_state.seen_hups = true;
        return;
    }
    auto in = inputs.front();
    inputs.pop_front();
    auto p = layouts.back();
    auto box = dynamic_pointer_cast<Box>(p->child);
    shared_ptr<OuterMenu> m;
    for (auto c : box->children)
        if (auto q = dynamic_pointer_cast<OuterMenu>(c))
            m = q;
    if (m)
        for (auto b : m->buttons)
        {
            b->send = [&]()
            {
                ActivateEvent event{b};
                if (b->callback && b->callback(event))
                    return true;
                return m->activation && m->activation(event);
            };
            if (in.touch && b->id == in.value)
            {
                using Type = Event::Type;
                b->on_event(MouseEvent(Type::MouseEnter));
                if (in.focused != RELEASE_ONLY)
                    b->on_event(MouseEvent(Type::MouseDown));
                if (in.focused == DRAG_OFF)
                {
                    b->on_event(MouseEvent(Type::MouseLeave));
                    b->on_event(MouseEvent(Type::MouseEnter));
                }
                b->on_event(MouseEvent(Type::MouseUp));
                return;
            }
        }
    if (in.touch)
        return;
    if (p->hotkey && p->hotkey(KeyEvent{in.value}))
        return;
    if (m)
        for (auto b : m->buttons)
            if (b->hotkey == in.value)
            {
                m->choose(b->id);
                return;
            }
    if (m && in.focused)
        for (auto b : m->buttons)
            if (b->id == in.focused)
            {
                b->send = [&]()
                {
                    m->choose(b->id);
                    return true;
                };
                b->on_event(Event{Event::Type::FocusIn});
                if (b->on_event(KeyEvent{in.value}))
                    return;
            }
    if (p->down)
        p->down(KeyEvent{in.value});
}
void run_layout(shared_ptr<Popup> p, bool &done)
{
    push_layout(p);
    while (!done && !crawl_state.seen_hups)
        pump_events();
    pop_layout();
}
} // namespace ui
struct Switcher : Widget
{
    int selected = 0, align_y = 0;
    int &current() { return selected; }
    void add_child(shared_ptr<Widget>) {}
};
''' + add_item + "\n" + helper + "\n" + choose + r'''

int main()
{
    int fails = 0, passes = 0;
    auto check = [&](bool ok, const char *s)
    {
        if (ok)
        {
            ++passes;
            printf("PASS %s\n", s);
        }
        else
        {
            ++fails;
            printf("FAIL %s\n", s);
        }
    };
    auto run = [&](vector<Input> ev, string existing = "")
    {
        inputs = deque<Input>(ev.begin(), ev.end());
        saved.clear();
        if (!existing.empty())
            saved.insert(existing + ".cs");
        crawl_state.seen_hups = false;
        aborts = 0;
        layout_depth = 0;
        newgame_def ng, choice;
        try
        {
            _choose_name(ng, choice);
        }
        catch (Abort &)
        {
        }
        if (layout_depth || !ui::layouts.empty())
            throw "layout leaked";
        return pair<string, string>{ng.name, ng.filename};
    };
    auto r = run({{false, CK_ENTER}});
    check(r.first == "Random" && r.second == "Random.cs",
          "ordinary Enter with empty name selects random name");
    r = run({{true, CK_ENTER}});
    check(r.first == "Random", "touch Begin with empty name selects random name");
    r = run({{false, 'A'}, {false, CK_ENTER}, {true, CK_ENTER}, {true, CK_ENTER}}, "A");
    check(aborts == 1, "repeated Begin never confirms collision");
    r = run({{false, 'A'}, {false, CK_ENTER}, {false, 'y'}}, "A");
    check(aborts == 1, "lowercase y does not overwrite");
    r = run({{false, 'A'}, {false, CK_ENTER}, {false, 'Y'}}, "A");
    check(r.first == "A" && r.second == "A.cs" && aborts == 0 && !crawl_state.seen_hups,
          "uppercase Y confirms existing name");
    r = run({{false, 'A'}, {false, CK_ENTER}, {true, 'Y'}}, "A");
    check(r.first == "A" && r.second == "A.cs" && aborts == 0 && !crawl_state.seen_hups,
          "deliberate touch Overwrite confirms collision");
    r = run({{false, 'A'},
             {false, CK_ENTER},
             {true, 'n'},
             {false, CONTROL_U},
             {false, 'B'},
             {false, CK_ENTER}},
            "A");
    check(r.first == "B" && r.second == "B.cs" && aborts == 0,
          "Edit returns to name entry");
    r = run({{true, CK_ESCAPE}});
    check(aborts == 1, "touch cancel exits name entry");
    r = run({{false, 'A'}, {false, CK_ENTER}, {false, CK_ENTER, 'Y'}}, "A");
    check(aborts == 1, "hovered Return cannot confirm collision");
    r = run({{false, 'A'}, {false, CK_ENTER}, {false, ' ', 'Y'}}, "A");
    check(aborts == 1, "hovered Space cannot confirm collision");
    r = run({{false, 'A'}, {false, CK_ENTER}}, "A");
    check(aborts == 1, "interrupt leaves collision unconfirmed");
    r = run({{false, 'A'}, {true, CK_ENTER}, {true, 'n'}, {true, '*'}, {true, CK_ENTER}},
            "A");
    check(!aborts && r.first == "Random" && r.second == "Random.cs",
          "touch edit then random keeps prior name free");
    r = run({{false, 'A'},
             {true, CK_ENTER},
             {false, CK_MOUSE_CLICK},
             {true, 'n'},
             {true, CK_ESCAPE}},
            "A");
    check(aborts == 1, "outside click cannot replace");
    r = run({{false, 'A'}, {false, ' ', CK_ENTER}, {false, 'B'}, {true, CK_ENTER}});
    check(!aborts && r.first == "A B", "hovered Begin leaves a space in the custom name");
    r = run({{false, 'A'}, {true, CK_ENTER}, {false, CK_ESCAPE}, {true, 'Y'}}, "A");
    check(aborts == 1 && !crawl_state.seen_hups && inputs.size() == 1,
          "one Escape cancels character creation on collision");
    for (auto input : {Input{false, 'y'}, Input{false, ' ', 'Y'},
                       Input{false, CK_ENTER, 'Y'}, Input{true, 'n'}})
    {
        r = run({{false, 'A'}, {true, CK_ENTER}, input, {false, 'B'}, {true, CK_ENTER}},
                "A");
        check(!aborts && !crawl_state.seen_hups && r.first == "AB" && r.second == "AB.cs",
              "refusal preserves the editor and accepts a different name");
    }
    for (int gesture : {DRAG_OFF, RELEASE_ONLY})
    {
        r = run({{false, 'A'},
                 {true, CK_ENTER},
                 {true, 'Y', gesture},
                 {true, 'n'},
                 {false, 'B'},
                 {true, CK_ENTER}},
                "A");
        check(!aborts && !crawl_state.seen_hups && r.first == "AB",
              "a drag-off or stale release cannot overwrite");
    }
    printf("name collision checks: %d passed, %d failed\n", passes, fails);
    return fails ? 1 : 0;
}
'''

tmpdir = Path(os.environ.get("TMPDIR", "")).resolve()
if not tmpdir.is_dir() or not str(tmpdir).startswith("/Volumes/Mac-Development/"):
    raise SystemExit("TMPDIR must be on the external Mac-Development volume")
with tempfile.TemporaryDirectory(prefix="name-collision-", dir=tmpdir) as td:
    cpp = Path(td) / "collision.cc"
    exe = Path(td) / "collision"
    cpp.write_text(program)
    subprocess.run(["clang++", "-std=c++14", "-DREVIVAL_IOS=1", "-Wall", str(cpp), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], timeout=10, check=True)
