#!/usr/bin/env python3
"""Source-contract checks for native --more-- interaction box and log bounds."""
from pathlib import Path

root = Path(__file__).resolve().parents[2]
ios = (root / "ios/ios_controls.mm").read_text()
msg = (root / "crawl-ref/source/message.cc").read_text()
more = (root / "crawl-ref/source/RevivalMore.h").read_text()
tiles = (root / "crawl-ref/source/tilesdl.cc").read_text()

assert "void RevivalSetInteractionPrompt(const char *text)" in ios
assert "void RevivalClearInteractionPrompt()" in ios
assert "RevivalSetInteractionPrompt(prompt_text.c_str());" in msg
assert "RevivalClearInteractionPrompt();" in msg
assert "context().begin();" in more and "context().end();" in more
assert "revival_more::context().finish()" in msg
assert "event.user.code = revival_more::event_code;" in ios
assert "SDL_PushEvent(&event) <= 0" in ios

# Placement uses UIKit safe insets and the actual native button cluster top;
# it no longer asks the engine's dungeon-only button_rect() for permission.
placement = ios[ios.index("CGFloat clusterTop = CGRectGetMaxY(bounds) - safe.bottom;"):
                ios.index("- (void)setMorePromptText:(NSString *)text\n{")]
assert "CGRectGetMinY(view.frame)" in placement
assert "safe.top" in placement and "safe.bottom" in placement
assert "boxBottom = MIN" in placement and "clusterTop - 10" in placement
assert "button_rect(" not in placement
assert "_moreButton.userInteractionEnabled = YES;" in placement

# The game renderer bounds all content/layout height by the native cluster top.
assert "m_revival_content_bottom = bag_geometry.matched" in tiles
assert "geometry.cluster_top" in tiles
assert "const int layout_height = m_revival_content_bottom - revival_top;" in tiles
print("PASS: forced and ordinary --more-- waits publish/clear native prompt")
print("PASS: Continue reuses generation-checked SDL RVAC dismissal event")
print("PASS: safe-area/cluster placement and portrait message bound")
