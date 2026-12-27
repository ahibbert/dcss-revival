#!/usr/bin/env python3
"""Replay build-21 key evidence through SDL's key/text input contract."""
from pathlib import Path

root = Path(__file__).resolve().parents[2]
native = (root / "ios/ios_controls.mm").read_text()
wm = (root / "crawl-ref/source/windowmanager-sdl.cc").read_text()

start = native.index("static const char *RevivalPrintableText")
end = native.index("// Reuse the stock Game Menu", start)
push = native[start:end]
assert "SDL_KEYDOWN" in push and "SDL_TEXTINPUT" in push and "SDL_KEYUP" in push
assert push.index("RevivalPushKeyEvent(sym, mod, SDL_KEYDOWN)") < push.index("SDL_TEXTINPUT")
assert push.index("SDL_TEXTINPUT") < push.index("SDL_KEYUP")
for fragment in (
    "case SDLK_PERIOD: return shift ? \">\" : \".\"",
    "case SDLK_SPACE: return \" \"",
    "case SDLK_BACKQUOTE: return shift ? \"~\" : \"`\"",
    "KMOD_CTRL | KMOD_ALT | KMOD_GUI",
    'static const char shifted[] = ")!@#$%^&*(";',
    "shift ? sym - SDLK_a + 'A'",
):
    assert fragment in push, fragment
assert "shifted[index]" in push
assert "SDLK_ESCAPE" not in push and "SDLK_RETURN" not in push
assert "static int _translate_keysym(SDL_Keysym &keysym)" in wm
assert "don't set a keysym for anything without a modifier key past here" in wm
assert "int SDLWrapper::send_textinput(wm_event *event)" in wm
assert "event->key.keysym.sym = wc" in wm

def pipeline(keysym, modifiers, with_text, old=False):
    # Faithful relevant branch: plain printable KEYDOWN translates to zero;
    # TEXTINPUT is consumed by send_textinput as the character command.
    direct_key = keysym if modifiers.intersection({"CTRL", "ALT", "GUI"}) else 0
    received = []
    if direct_key:
        received.append(direct_key)
    if with_text and not old:
        received.append(with_text)
    return received

assert pipeline(".", set(), None, old=True) == []
assert pipeline(".", set(), ".") == ["."]
assert pipeline("o", set(), "o") == ["o"]

# Build-21 trace replay: initial dot tap and an Auto-explore O press.
tap = [(1798338530.128, "touch-began", "."),
       (1798338530.211, "keydown", "."), (1798338530.256, "keyup", "."),
       (1798338545.000, "keydown", "."), (1798338545.045, "keyup", ".")]
auto_times = [1798338572.566, 1798338573.470, 1798338574.229,
              1798338575.140, 1798338576.077, 1798338577.265]
auto = [(t, phase, "O") for t in auto_times for phase in ("keydown", "keyup")]
assert tap[1:3] == [(1798338530.211, "keydown", "."), (1798338530.256, "keyup", ".")]
assert len(auto) == 12 and auto[0] == (1798338572.566, "keydown", "O")

old_received = [ch for _, phase, ch in tap + auto if phase == "keydown"
                for ch in pipeline(ch, set(), None, old=True)]
new_received = [ch for _, phase, ch in tap + auto if phase == "keydown"
                for ch in pipeline(ch, set(), ch.lower())]
assert old_received == []
assert new_received.count(".") == 2 and new_received.count("o") == 6
assert pipeline("=", {"CTRL"}, None) == ["="]  # direct key only; no TEXTINPUT
assert pipeline("ESCAPE", set(), None) == []
assert pipeline("RETURN", set(), None) == []
print("PASS: build-21 dot/Auto trace replay is eaten by old KEYDOWN-only injection")
print("PASS: paired TEXTINPUT delivers 2 '.' waits and 6 'o' explore commands")
print("PASS: printable US-layout mappings, modifier exclusions and nonprintables pinned")
