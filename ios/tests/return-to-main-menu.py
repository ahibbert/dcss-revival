#!/usr/bin/env python3
"""Host source-contract check for the native Return to main menu action."""
from pathlib import Path

root = Path(__file__).resolve().parents[2]
controls = (root / "ios/ios_controls.mm").read_text()
tiles = (root / "crawl-ref/source/tilesdl.cc").read_text()
keys = (root / "crawl-ref/source/cmd-keys.h").read_text()
main = (root / "crawl-ref/source/main.cc").read_text()

def body(source: str, signature: str) -> str:
    start = source.index(signature)
    opening = source.index("{", start)
    depth = 0
    for end in range(opening, len(source)):
        if source[end] == "{":
            depth += 1
        elif source[end] == "}":
            depth -= 1
            if depth == 0:
                return source[opening + 1:end]
    raise AssertionError(f"unterminated {signature}")

active = body(tiles, "bool revival_game_in_progress()")
action = body(controls, "static void RevivalReturnToMainMenuCommand()")
button = body(controls, "- (void)returnToMainMenu\n{")

assert "s_revival_game_active.load()" in active
assert "if (!revival_game_in_progress())\n        return;" in action
assert action.index("RevivalPushKey(SDLK_BACKQUOTE, KMOD_SHIFT)") < action.index(
    "RevivalPushKey(SDLK_s, KMOD_SHIFT)")
assert "{'~', CMD_GAME_MENU}" in keys
assert "MEL_ITEM, 'S', CMD_SAVE_GAME_NOW" in main
assert "case CMD_SAVE_GAME_NOW:" in main and "save_game(true);" in main
assert "[self closeSettings];" in button
assert "RevivalReturnToMainMenuCommand();" in button

# The no-game branch leaves the already visible startup/title menu in place:
# closing this native settings overlay sends no game command.
guard = action.index("if (!revival_game_in_progress())")
return_at = action.index("return;", guard)
assert return_at < action.index("RevivalPushKey(", return_at)
print("PASS: active route queues shifted ~ then S into stock save_game(true); ")
print("PASS: inactive route emits no game command; settings overlay closes")
