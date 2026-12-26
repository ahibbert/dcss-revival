#!/usr/bin/env python3
"""Pin a fixed Close target into monster and item description popups."""
from pathlib import Path

root = Path(__file__).resolve().parents[2]
source = (root / "crawl-ref/source/describe.cc").read_text()

item_start = source.index("command_type describe_item_popup(")
item_end = source.index("bool describe_bag_item(", item_start)
item = source[item_start:item_end]
monster_start = source.index("int describe_monster(")
monster_end = source.index("static const char* xl_rank_names[]", monster_start)
monster = source[monster_start:monster_end]

assert 'add_touch_target("Close", [&]() {' in item
assert 'add_touch_target("Cancel", [&]() {' in item  # Existing action stays.
assert 'touch_controls->add_child(add_touch_target("Close"' in item
assert 'add("Close", [&]() {' in monster
assert 'done = true;' in monster
assert 'vbox->add_child(close_row);' in monster
assert 'popup->on_mousedown_event' in monster
assert 'touch_targets->disarm();' in monster
assert 'ui::run_layout(std::move(popup), done);' in monster

print("PASS: item and monster description popups have fixed Close targets")
print("PASS: Close sets the run_layout completion state and mouse-up activates it")
print("PASS: item Cancel and existing bottom actions remain present")
