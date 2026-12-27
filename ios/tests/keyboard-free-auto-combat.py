#!/usr/bin/env python3
"""Check graphical Action palette routes for autofight and autofire."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMANDS = ROOT / "crawl-ref/source/tilereg-cmd.h"
COMMAND_REGION = ROOT / "crawl-ref/source/tilereg-cmd.cc"
TILE_PICK = ROOT / "crawl-ref/source/tilepick.cc"
ENUMS = ROOT / "crawl-ref/source/command-type.h"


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
    enums = ENUMS.read_text()
    pick = TILE_PICK.read_text()
    region = COMMAND_REGION.read_text()
    action_start = commands.index("static const command_type ct_action_commands[]")
    action_end = commands.index("};", action_start)
    actions = commands[action_start:action_end]
    tile_lookup = function_block(pick, "tileidx_t tileidx_command(")
    handler = function_block(region, "int CommandRegion::handle_mouse")

    checks = [
        ("autofight is in the Action palette", "CMD_AUTOFIGHT" in actions),
        ("autofire is in the Action palette", "CMD_AUTOFIRE" in actions),
        ("both commands are defined", all(name in enums for name in
                                           ("CMD_AUTOFIGHT,", "CMD_AUTOFIRE,"))),
        ("both palette tiles have a command graphic",
         "case CMD_AUTOFIGHT:" in tile_lookup
         and "case CMD_AUTOFIRE:" in tile_lookup
         and "return TILEG_CMD_AUTOFIGHT;" in tile_lookup),
        ("palette taps dispatch the selected command", "process_command(cmd);" in handler),
    ]
    failures = 0
    for label, passed in checks:
        print(f"{'PASS' if passed else 'FAIL'} {label}")
        failures += not passed
    print(f"{len(checks) - failures}/{len(checks)} checks passed")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
