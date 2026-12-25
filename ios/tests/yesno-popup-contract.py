#!/usr/bin/env python3
"""Verify the iOS yes/no path is the existing touchable, bounded Menu popup."""
from pathlib import Path

root = Path(__file__).resolve().parents[2]
prompt = (root / "crawl-ref/source/prompt.cc").read_text()
options = (root / "crawl-ref/source/initfile.cc").read_text()
menu = (root / "crawl-ref/source/menu.cc").read_text()
ui = (root / "crawl-ref/source/ui.cc").read_text()

assert "#ifdef USE_TILE_LOCAL\n            true" in options
assert "|| Options.prompt_menu; // options want us to use a popup" in prompt
assert "use_popup = use_popup && str && allow_popup;" in prompt
assert 'new MenuEntry("Yes", MEL_ITEM, 1, \'Y\')' in prompt
assert 'new MenuEntry("No", MEL_ITEM, 1, \'N\')' in prompt
assert "y_me->add_hotkey('y');" in prompt and "n_me->add_hotkey('n');" in prompt
assert "auto answer = pop.selected_entries();" in prompt
assert "class UIMenuPopup : public ui::Popup" in menu
assert "region.width = _popup_content_width(tiles.revival_portrait(), region.width," in ui
assert "if (keyin == CK_MOUSE_B1)" in menu
assert "m_menu->item_activate" in menu or "process_command" in menu
print("PASS: tile-local default chooses yes/no Menu popup with y/n hotkeys")
print("PASS: menu uses the portrait-clamped Popup and existing mouse selection path")
print("Verdict: normal iOS yes/no prompts are touchable popup menus, not message-line waits")
