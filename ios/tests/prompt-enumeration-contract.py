#!/usr/bin/env python3
"""Keep the handoff prompt inventory tied to live blocking entry points."""
from pathlib import Path

root = Path(__file__).resolve().parents[2]
handoff = (root / "HANDOFF.md").read_text()
prompt = (root / "crawl-ref/source/prompt.cc").read_text()
message = (root / "crawl-ref/source/message.cc").read_text()
cio = (root / "crawl-ref/source/cio.cc").read_text()
items = (root / "crawl-ref/source/items.cc").read_text()

section = handoff.split("**Blocking input audit.**", 1)[1].split("`ios/tests/prompt-enumeration-contract.py`", 1)[0]
for name in ("readkey_more", "yesno", "confirm_prompt", "prompt_for_quantity",
             "prompt_for_int", "prompt_for_float", "cancellable_get_line",
             "Pickup confirmation"):
    assert name in section, f"handoff missing prompt category: {name}"
assert "static void readkey_more(bool user_forced)" in message
assert "int yesno(const char *str" in prompt
assert "bool confirm_prompt(const char* require" in prompt
assert "int prompt_for_quantity(const char *prompt)" in prompt
assert "int prompt_for_int(const char *prompt" in prompt
assert "double prompt_for_float(const char* prompt)" in prompt
assert "int cancellable_get_line(char *buf" in cio
assert "mouse_control mc(MOUSE_MODE_YESNO);" in items
assert "Yes/no with null text" in section and "COVERED" in section
assert "KEYBOARD-ONLY" in section and "GAP pending audit" not in section
print("PASS: HANDOFF enumerated prompt entry points exist in source with verdicts")
