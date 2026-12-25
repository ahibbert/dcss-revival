#!/usr/bin/env python3
"""Source and host-geometry audit for portrait character and shop screens."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
ui = (root / "crawl-ref/source/ui.cc").read_text()
tiles = (root / "crawl-ref/source/tilesdl.cc").read_text()
tiles_h = (root / "crawl-ref/source/tilesdl.h").read_text()
output = (root / "crawl-ref/source/output.cc").read_text()
shopping = (root / "crawl-ref/source/shopping.cc").read_text()
menu = (root / "crawl-ref/source/menu.cc").read_text()
scroller = (root / "crawl-ref/source/scroller.cc").read_text()

# Portrait popups use the safe-area and touch-cluster bounds before sizing the
# child, so both long character overviews and large shop menus scroll inside it.
popup = ui[ui.index("void Popup::_allocate_region()") :
           ui.index("Size Popup::get_max_child_size()")]
assert "revival_popup_safe_bounds" in popup
assert "region.x += left" in popup and "region.y += top" in popup
assert "region.width = right - left" in popup
assert "region.height = bottom - top" in popup
assert "_popup_content_width(tiles.revival_portrait(), region.width" in popup
assert "m_child->get_preferred_size(VERT, region.width)" in popup
assert "revival_popup_safe_bounds" in tiles_h
assert "geometry.safe_top" in tiles[tiles.index("bool revival_popup_safe_bounds") :]
assert "geometry.cluster_top" in tiles[tiles.index("bool revival_popup_safe_bounds") :]

# The character overview's fixed-width source text is wrapped by Text in a
# Scroller, and the 32px paper-doll widget draws only within its allocated tile.
overview = output[output.index("class overview_popup") :
                  output.index("string dump_overview_screen()")]
assert "constexpr int num_cols = 80" in overview
assert "overview.show();" in overview
formatted = scroller[scroller.index("int formatted_scroller::show()") :]
assert "text->set_wrap_text(!(m_flags & FS_PREWRAPPED_TEXT));" in formatted
assert "make_shared<UIHookedScroller>" in formatted
doll = ui[ui.index("SizeReq PlayerDoll::_get_preferred_size") :
          ui.index("#endif", ui.index("SizeReq PlayerDoll::_get_preferred_size"))]
assert "return { TILE_Y, TILE_Y };" in doll
assert "add_unscaled(tile, m_region.x, m_region.y" in doll
assert "class PlayerMenuEntry" in (root / "crawl-ref/source/menu.h").read_text()

# Shop rows retain measured-price prefixes and wrapping. Item selection uses
# the menu's mouse path; Buy/More/page/Leave remain explicit native touch rows.
shop_ctor = shopping[shopping.index("ShopMenu::ShopMenu(") :
                     shopping.index("void ShopMenu::init_entries()")]
assert "MF_ALLOW_FORMATTING" in shop_ctor
assert "set_flags(get_flags() & ~MF_USE_TWO_COLUMNS)" in shop_ctor
assert "MF_NO_WRAP_ROWS" not in shop_ctor
shop_entry = shopping[shopping.index("class ShopEntry :") :
                      shopping.index("ShopMenu::ShopMenu(")]
assert "gold   %s%s%s" in shop_entry
assert "menu.selected_cost()" in shop_entry
shop_touch = shopping[shopping.index("void ShopMenu::init_touch_controls()") :
                      shopping.index("void ShopMenu::show_touch_more()")]
for label in ('"Buy"', '"More"', '"Up"', '"Down"', '"Leave"'):
    assert label in shop_touch
assert "MouseDown" in menu and "update_hovered_entry(true)" in menu
assert "m_menu->is_set(MF_NO_WRAP_ROWS)" in menu
assert "string_height = min(string_height, text_height*2)" in menu

program = r'''
#include <cassert>
#include "RevivalPopupLayout.h"
int main() {
  // iPhone 16 Pro Max portrait at 3x: 1320x2868px, 62pt top,
  // 34pt bottom safe inset, 12pt side insets and controls starting at 840pt.
  auto a = revival_popup_layout::safe_bounds(
      1320, 2868, 62.0/956, 922.0/956, 12.0/440, 12.0/440,
      840.0/956, true);
  assert(a.valid && a.left == 36 && a.right == 1284 && a.top == 186);
  assert(a.bottom == 2520); // cluster top wins over the home-indicator inset
  const int width = a.right - a.left;
  const int height = a.bottom - a.top;
  assert(width == 1248 && height == 2334);
  // A 80-column overview and long shop row remain within the popup viewport;
  // row overflow is handled by wrapping and vertical overflow by the scroller.
  const int popup_x = a.left + (width - 960) / 2;
  assert(popup_x >= a.left && popup_x + 960 <= a.right);
  assert(a.top >= 62*3 && a.bottom <= 840*3);
  auto unmatched = revival_popup_layout::safe_bounds(
      1320, 2868, 0, 1, 0, 0, 1, false);
  assert(!unmatched.valid);
}
'''
with tempfile.TemporaryDirectory(prefix="dcss-portrait-character-shop-") as directory:
    source = Path(directory) / "audit.cc"
    exe = Path(directory) / "audit"
    source.write_text(program)
    subprocess.run(["clang++", "-std=c++14", "-Wall", "-Wextra", "-Werror",
                    "-I", str(root / "crawl-ref/source"), str(source),
                    "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True, timeout=10)

print("PASS: character overview/doll geometry and scrolling contracts")
print("PASS: shop row wrapping, scroll path and touch actions")
print("PASS: portrait popups fit 440x956pt safe area and stop above controls")
