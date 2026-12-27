#!/usr/bin/env python3
"""Check Phase 2 display routes and automatic free-text keyboard ownership."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "crawl-ref/source"


def block(source, marker):
    start = source.index(marker)
    brace = source.index("{", start)
    depth = 0
    for pos in range(brace, len(source)):
        if source[pos] == "{":
            depth += 1
        elif source[pos] == "}":
            depth -= 1
            if depth == 0:
                return source[start:pos + 1]
    raise AssertionError(f"unterminated block: {marker}")


commands = (SRC / "tilereg-cmd.h").read_text()
tiles = block((SRC / "tilepick.cc").read_text(), "tileidx_t tileidx_command(")
adjust = block((SRC / "adjust.cc").read_text(), "void adjust_item(")
message = block((SRC / "message.cc").read_text(), "int msgwin_get_line(")
menu = (SRC / "menu.cc").read_text()
title_prompt = block(menu, "bool Menu::title_prompt(")
menu_ctor = block(menu, "Menu::Menu(")
controls = (ROOT / "ios/ios_controls.mm").read_text()
newgame = (SRC / "newgame.cc").read_text()

system = commands.split("ct_system_commands[]", 1)[1].split("};", 1)[0]
checks = [
    ("gold, jewellery, armour, runes, and make-note are System rows",
     all(cmd in system for cmd in ("CMD_LIST_GOLD", "CMD_LIST_JEWELLERY",
                                   "CMD_LIST_ARMOUR", "CMD_DISPLAY_RUNES",
                                   "CMD_MAKE_NOTE"))),
    ("filtered lists reuse the inventory tile", all(
        f"case CMD_LIST_{name}:" in tiles for name in ("GOLD", "JEWELLERY", "ARMOUR"))
     and "return TILEG_CMD_DISPLAY_INVENTORY;" in tiles),
    ("runes and notes reuse known-items and message-history tiles",
     "case CMD_DISPLAY_RUNES:" in tiles and "return TILEG_CMD_KNOWN_ITEMS;" in tiles
     and "case CMD_MAKE_NOTE:" in tiles and "return TILEG_CMD_REPLAY_MESSAGES;" in tiles),
    ("bag Adjust presents letter destinations as a touch picker",
     "revival_touch_pick(\"Adjust to which letter?\"" in adjust
     and "adjust-inventory-slot" in adjust and "index_to_letter(i)" in adjust),
    ("free-text SDL line prompts own the keyboard for their full lifetime",
     "RevivalSetPromptTextInput(true)" in message
     and "~prompt_text_input_scope() { RevivalSetPromptTextInput(false); }" in message),
    ("custom-name TextEntry owns the keyboard and yields it during overwrite confirmation",
     "RevivalSetPromptTextInput(true);" in newgame
     and "RevivalSetPromptTextInput(false);" in newgame
     and newgame.index("RevivalSetPromptTextInput(false);", newgame.index("if (overwrite_prompt)"))
         < newgame.index("_confirm_name_overwrite(ng.name, cancel)")),
    ("menu search has a touch entry and automatic text input",
     "m_revival_search_touch->add(\"Search\"" in menu_ctor
     and "process_command(CMD_MENU_SEARCH);" in menu_ctor
     and "RevivalSetPromptTextInput(true)" in title_prompt
     and "~prompt_text_input_scope() { RevivalSetPromptTextInput(false); }" in title_prompt),
    ("native prompt bridge uses SDL text-input start and stop",
     "void RevivalSetPromptTextInput(bool active)" in controls
     and "SDL_StartTextInput();" in controls and "SDL_StopTextInput();" in controls),
]

failures = 0
for label, passed in checks:
    print(f"{'PASS' if passed else 'FAIL'} {label}")
    failures += not passed
print(f"{len(checks) - failures}/{len(checks)} checks passed")
raise SystemExit(int(bool(failures)))
