#!/usr/bin/env python3
"""Regression check for graphical entry to CMD_LOOK_AROUND."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMANDS = ROOT / "crawl-ref/source/tilereg-cmd.h"
COMMAND_REGION = ROOT / "crawl-ref/source/tilereg-cmd.cc"
CONTROLS = ROOT / "ios/ios_controls.mm"


def function_block(source, marker):
    start = source.index(marker)
    brace = source.index("{", start)
    depth = 0
    for position in range(brace, len(source)):
        if source[position] == "{":
            depth += 1
        elif source[position] == "}":
            depth -= 1
            if depth == 0:
                return source[start:position + 1]
    raise AssertionError(f"unterminated function: {marker}")


def main():
    commands = COMMANDS.read_text()
    region = COMMAND_REGION.read_text()
    controls = CONTROLS.read_text()
    action_start = commands.index("static const command_type ct_action_commands[]")
    action_end = commands.index("};", action_start)
    actions = commands[action_start:action_end]
    handler = function_block(region, "int CommandRegion::handle_mouse")
    hold = function_block(controls, "- (void)holdTimerFired:(NSTimer *)timer\n{")

    checks = [
        ("Action palette includes look-around", "CMD_LOOK_AROUND" in actions),
        ("palette tap dispatches its command", "process_command(cmd);" in handler),
        ("palette tap returns handled input", "return CK_MOUSE_CMD;" in handler),
        ("SWIPE hold remains a square-description gesture",
         "RevivalPushRightTap(" in hold),
    ]
    failures = 0
    for label, passed in checks:
        print(f"{'PASS' if passed else 'FAIL'} {label}")
        failures += not passed
    print(f"{len(checks) - failures}/{len(checks)} checks passed")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
