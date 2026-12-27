#!/usr/bin/env python3
"""Build 25: '@' character status is captured in player.cc and shown in
the description popup (describe.cc show_char_status_popup) instead of
being dumped into the message area. Non-iOS behaviour must be unchanged:
the capture sink only exists under the iOS guard, and the routing
helpers fall back to plain mpr/mprf when it is not set."""
from pathlib import Path

root = Path(__file__).resolve().parents[2]
player = (root / "crawl-ref/source/player.cc").read_text()
describe = (root / "crawl-ref/source/describe.cc").read_text()
header = (root / "crawl-ref/source/describe.h").read_text()

GUARD = "#if defined(USE_TILE_LOCAL) && defined(REVIVAL_IOS)"

# --- player.cc: capture machinery, guarded ---
cap = player.index("static string *_revival_char_status_capture = nullptr;")
assert player.rindex(GUARD, 0, cap) > player.rindex("#endif", 0, cap)
assert "static void _char_status_mpr(const string &msg)" in player
assert "static void _char_status_mprf(const char *fmt, ...)" in player
assert "*_revival_char_status_capture += msg;" in player
assert '*_revival_char_status_capture += "\\n";' in player

# --- player.cc: every char-status line routes through the helpers ---
start = player.index("static void _display_char_status(int value")
end = player.index("bool player::clarity(", start)
body = player[start:end]
assert "mpr(" not in body.replace("_char_status_mpr(", "").replace(
    "_char_status_mprf(", ""), "direct mpr left in char-status functions"
assert "mprf(" not in body.replace("_char_status_mprf(", "")
for line in ('"Your attack delay is about %.1f%s%s."',
             '"Your damage rating with %s is about %s"',
             '"Your base attributes are Str %d, Int %d, Dex %d."',
             '"You are illuminated by a large divine halo."'):
    assert line in body, line
assert body.count("_char_status_mpr") >= 10

# --- player.cc: display_char_status brackets the body with the capture ---
disp = player[player.index("void display_char_status()"):end]
assert "_revival_char_status_capture = &captured_status;" in disp
assert "_revival_char_status_capture = nullptr;" in disp
assert "show_char_status_popup(captured_status);" in disp
assert disp.index("show_char_status_popup(captured_status);") > disp.index(
    "_revival_char_status_capture = nullptr;")

# --- describe.h: declaration, guarded ---
decl = header.index("void show_char_status_popup(const string &status_text);")
assert header.rindex(GUARD, 0, decl) > header.rindex("#endif", 0, decl)

# --- describe.cc: the popup itself ---
pstart = describe.index("void show_char_status_popup(const string &status_text)")
pend = describe.index("#endif", pstart)
popup = describe[pstart:pend]
assert describe.rindex(GUARD, 0, pstart) > describe.rindex("#endif", 0, pstart)
assert "make_shared<Scroller>()" in popup
assert "make_shared<Text>(formatted_string(status_text))" in popup
assert "text->set_wrap_text(true);" in popup
assert "scroller->set_child(text);" in popup
assert 'touch_targets->add("Scroll up"' in popup
assert 'touch_targets->add("Scroll down"' in popup
assert 'touch_targets->add("Close", [&]() {' in popup
assert "touch_targets->disarm();" in popup
assert "ui::key_exits_popup(ev.key(), true)" in popup
assert "scroller->on_event(ev)" in popup
assert "ui::run_layout(std::move(popup), done);" in popup
assert 'formatted_string("Character status")' in popup

print("PASS: char-status lines are captured under the iOS guard only")
print("PASS: no direct mpr/mprf remains in the char-status functions")
print("PASS: captured text is shown verbatim in a scroller popup with")
print("      Scroll up / Scroll down / Close touch targets and Esc exit")
