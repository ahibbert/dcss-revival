#!/usr/bin/env python3
"""Check labels and first-open guidance for the bag-sheet tabs."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TABS = ROOT / "crawl-ref/source/tilesdl.cc"
TAB_REGION = ROOT / "crawl-ref/source/tilereg-tab.cc"
HELP = ROOT / "ios/ios_controls.mm"


def main():
    tabs = TABS.read_text()
    region = TAB_REGION.read_text()
    controls = HELP.read_text()
    expected = [
        "TAB_ITEM", "TAB_SPELL", "TAB_ABILITY", "TAB_COMMAND", "TAB_COMMAND2",
        "TAB_NAVIGATION", "TILEG_TAB_MEMORISE", "TILEG_TAB_MONSTER", "TILEG_TAB_SKILL",
    ]
    registered = all(token in tabs for token in expected)
    visible_labels = ("tab.reg->name()" in region
                      and "m_tag_font->render_string" in region
                      and "labels_width" in region)
    hint = ("Tap a tab to browse items, spells, skills and commands." in region
            and "_bag_hint_dismissed" in region
            and "m_tabs.size() > 1" in region)
    help_text = all(label in controls for label in [
        "Items (gear and supplies)", "Spells (cast)", "Memorise (learn)",
        "Abilities (powers)", "Monsters (nearby foes)", "Skills (training)",
        "Commands has actions", "System Commands has status", "Navigation opens the map",
    ])
    checks = [
        ("all nine bag tabs are registered", registered),
        ("tab names render beside their icons", visible_labels),
        ("first-open sheet hint remains until selection", hint),
        ("Movement and help explains each tab", help_text),
    ]
    failures = 0
    for label, passed in checks:
        print(f"{'PASS' if passed else 'FAIL'} {label}")
        failures += not passed
    print(f"{len(checks) - failures}/{len(checks)} checks passed")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
