#!/usr/bin/env python3
"""Pin host-verifiable doll-editor structure and keyboard-free entry evidence."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "crawl-ref/source"

doll = (SRC / "tilereg-doll.cc").read_text()
ui = (SRC / "ui.cc").read_text()
menu = (SRC / "main.cc").read_text()
commands = (SRC / "tilereg-cmd.h").read_text()

assert "class UIDollEditor : public Widget" in doll
assert "void UIDollEditor::_render()" in doll
assert "vbox->add_child(doll_ui);" in doll
assert "popup->on_keydown_event(" in doll
assert "int DollEditRegion::handle_mouse(wm_mouse_event &/*event*/)\n{\n    return 0;" in doll
editor = doll[doll.index("class UIDollEditor : public Widget"):doll.index("void DollEditRegion::run()")]
assert "on_event" not in editor and "on_mouse" not in editor
assert "deliver_event(mouse_event)" in ui
assert "CMD_GAME_MENU" in commands.split("ct_system_commands[]", 1)[1].split("};", 1)[0]
assert '"Edit player tile"' in menu and "CMD_EDIT_PLAYER_TILE" in menu

print("PASS: editor is hosted in the UI popup and responds to key commands")
print("PASS: Game Menu entry is reachable from the System palette by taps")
print("PASS: source has no editor mouse handler; graphical editing is not proven")
print("PASS: runtime presentation and creation-screen entry remain device-only")
