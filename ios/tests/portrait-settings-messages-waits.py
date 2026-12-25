#!/usr/bin/env python3
"""Host source-contract audit for portrait settings, logs and blocking input."""
from pathlib import Path

root = Path(__file__).resolve().parents[2]
native = (root / "ios/ios_controls.mm").read_text()
tiles = (root / "crawl-ref/source/tilesdl.cc").read_text()
prompt = (root / "crawl-ref/source/prompt.cc").read_text()
message = (root / "crawl-ref/source/message.cc").read_text()
scroller = (root / "crawl-ref/source/scroller.cc").read_text()

settings = native[native.index("- (void)layoutSettingsPanel") :
                  native.index("- (void)refreshSchemeHighlight")]
assert "UIEdgeInsetsInsetRect(_hostWindow.bounds, _hostWindow.safeAreaInsets)" in settings
assert "MIN(420, CGRectGetWidth(safe) - 16)" in settings
assert "maxHeight = CGRectGetHeight(safe) - 16" in settings
assert "_settingsBody.contentSize" in settings
assert "_settingsReturnToMenu.frame" in settings
assert "_settingsDone.frame" in settings
assert '"Return to main menu"' in native
assert "addTarget:self action:@selector(returnToMainMenu)" in native

# The portrait message band still computes its content bottom from the
# cluster-bounded geometry, and history uses the safe-bounded Popup + Scroller.
assert "m_revival_content_bottom =" in tiles
assert "m_region_msg->resize_to_fit" in tiles
assert "m_region_msg->place(0, revival_top" in tiles
assert "make_shared<UIHookedScroller>" in scroller
assert "text->set_wrap_text(!(m_flags & FS_PREWRAPPED_TEXT));" in scroller

# --more-- has its native interaction control. Message-line yes/no remains a
# keyboard wait in this source state; this assertion records the audit gap.
assert "RevivalSetInteractionPrompt(prompt_text.c_str())" in message
yesno = prompt[prompt.index("int yesno(") : prompt.index("int prompt_for_quantity")]
assert "tmp = ui::getch(KMC_CONFIRM)" in yesno
assert "allow_popup" in yesno

# Inventory/command waits identified by the audit must remain source-addressable
# so a source review can verify each classification in HANDOFF.
for path in ("god-prayer.cc", "macro.cc", "items.cc", "wiz-item.cc", "dbg-maps.cc"):
    source = (root / "crawl-ref/source" / path).read_text()
    assert "getch_ck()" in source, path

print("PASS: settings card and Return to Main Menu stay in safe, scrollable bounds")
print("PASS: message log/history retain bounded scroller paths")
print("AUDIT GAP: message-line yes/no has no native Yes/No interaction-box hook")
