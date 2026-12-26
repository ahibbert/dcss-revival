#!/usr/bin/env python3
"""Geometry and input audit for inventory, spell/ability menus and descriptions."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
tiles = (root / "crawl-ref/source/tilesdl.cc").read_text()
menu = (root / "crawl-ref/source/menu.cc").read_text()
spell = (root / "crawl-ref/source/spl-cast.cc").read_text()
ability = (root / "crawl-ref/source/ability.cc").read_text()
describe = (root / "crawl-ref/source/describe.cc").read_text()

assert "| MF_NO_WRAP_ROWS" not in spell[spell.index("SpellMenu()") : spell.index("// selector is")]
assert "MF_NO_WRAP_ROWS" not in ability[ability.index("int choose_ability_menu") : ability.index("int choose_ability")]
assert "if (!m_menu->is_set(MF_NO_WRAP_ROWS))" in menu
assert "m_ui.scroller = make_shared<UIMenuScroller>();" in menu
assert "if (event.type() == Event::Type::MouseDown)" in menu or "CK_MOUSE_B1" in menu
assert "text->set_wrap_text(true);" in describe[describe.index("command_type describe_item_popup") :]
assert "auto scroller = make_shared<Scroller>();" in describe[describe.index("command_type describe_item_popup") :]
assert 'add_touch_target("Scroll up"' in describe and 'add_touch_target("Scroll down"' in describe
assert '"Wield"' in describe and '"Wear armour"' in describe
popup = describe[describe.index("command_type describe_item_popup") :]
assert 'add_touch_target("Pick up"' in popup
assert 'find(actions.begin(), actions.end(), CMD_PICKUP) != actions.end()' in popup
assert 'action = CMD_PICKUP;' in popup
assert 'desc = _format_item_popup_description(std::move(desc));' in popup
assert 'Stash search prefixes:' in describe and 'Menu/colouring prefixes:' in describe
assert 'formatted += "\\n\\n<darkgrey>";' in describe
assert 'lines[i].find("Damage rating:")' in describe
assert 'lines[i].find("Current attack delay:")' in describe
assert 'const string equipped_delay = _desc_attack_delay(*equipped);' in describe
assert 'const string damage = damage_rating(equipped);' in describe
assert 'desc.insert(end, " [equipped:" + delay + "]");' in describe
assert 'you.equipment.get_first_slot_item(slot)' in describe
assert 'property(*equipped, PARM_AC)' in describe
assert "m_revival_layout_bag_open = !m_map_mode_enabled && revival_panels_bag_open();" in tiles
assert "m_revival_bag_layout = revival_bag_layout::plan_bag_layout(" in tiles

program = r'''
#include <cassert>
#include "RevivalBagLayout.h"
int main() {
  // 440x956pt at 3x; safe left/right are 12pt inset and bottom is
  // bounded by cluster top (host layout measured at 868pt).
  revival_bag_layout::usable_area a{};
  a.matched=true; a.safe_left=36; a.safe_right=1284; a.bottom=2604;
  auto sheet=revival_bag_layout::plan_bag_layout(a,500,2800,9,false,999);
  assert(sheet.sheet_x==36 && sheet.sheet_width==1248);
  assert(sheet.toolbar_visible && sheet.mode==revival_bag_layout::bag_mode::scrolling);
  assert(sheet.sheet_y>=500 && sheet.clip_y==sheet.toolbar_y+44);
  assert(sheet.clip_y+sheet.visible_rows*44<=a.bottom);
  assert(sheet.row_offset<=sheet.logical_rows-sheet.visible_rows);
  auto hit=revival_bag_layout::toolbar_hit(sheet,false,sheet.sheet_x+sheet.sheet_width-1,sheet.toolbar_y+1);
  assert(hit==revival_bag_layout::control::close);
}
'''
with tempfile.TemporaryDirectory(prefix="dcss-portrait-menus-") as directory:
    source=Path(directory)/"audit.cc"; exe=Path(directory)/"audit"
    source.write_text(program)
    subprocess.run(["clang++","-std=c++14","-Wall","-Wextra","-Werror",
                    "-I",str(root/"crawl-ref/source"),str(source),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True,timeout=10)
print("PASS: 440pt portrait bag sheet fits safe width and cluster-bounded height")
print("PASS: spell/ability rows wrap; item description wraps, scrolls and has touch actions")
print("PASS: ground pickup is present in the fixed popup action cluster")
print("PASS: popup formatting separates stat lines and de-emphasises search metadata")
print("PASS: like-for-like weapon and worn-armour comparisons are conditional")
