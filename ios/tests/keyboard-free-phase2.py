#!/usr/bin/env python3
"""Check touch routes added for keyboard-free Phase 2 gaps 5 through 9."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "crawl-ref/source"


def block(source, marker):
    start = source.index(marker)
    brace = source.index("{", start)
    depth = 0
    for pos in range(brace, len(source)):
        if source[pos] == "{":
            depth += 1
        elif source[pos] == "}":
            depth -= 1
            if depth == 0:
                return source[start:pos + 1]
    raise AssertionError(f"unterminated block: {marker}")


def main():
    grid_h = (SRC / "tilereg-grid.h").read_text()
    grid = (SRC / "tilereg-grid.cc").read_text()
    spl = (SRC / "tilereg-spl.cc").read_text()
    skl = (SRC / "tilereg-skl.cc").read_text()
    abl = (SRC / "tilereg-abl.cc").read_text()
    menu = (SRC / "menu.cc").read_text()
    commands = (SRC / "tilereg-cmd.h").read_text()
    pick = (SRC / "tilepick.cc").read_text()
    directn = (SRC / "directn.cc").read_text()
    command_defs = (SRC / "command-type.h").read_text()
    checks = []

    spell = block(spl, "int SpellRegion::handle_mouse")
    skill = block(skl, "int SkillRegion::handle_mouse")
    ability = block(abl, "int AbilityRegion::handle_mouse")
    menu_event = block(menu, "bool UIMenu::on_event")
    chooser = block(directn, "command_type target_options()")
    cycle_page = chooser.split("case cycle_targets:", 1)[1].split("case features:", 1)[0]
    tile_lookup = block(pick, "tileidx_t tileidx_command(")

    checks += [
        ("spell-cell hold tracks touch duration", "milliseconds(500)" in grid
         and "m_revival_touch_started" in grid_h),
        ("spell tap stays normal and hold describes", "cast_a_spell(false, spell)" in spell
         and "describe_spell(held)" in spell),
        ("skill tap stays training and hold describes", "set_training_status(skill" in skill
         and "describe_skill(held)" in skill),
        ("ability tap stays activation and hold describes", "activate_talent(tal)" in ability
         and "describe_ability(held)" in ability),
        ("in-menu hold maps to the existing examine command", "milliseconds(500)" in menu_event
         and "? CK_MOUSE_B2 : CK_MOUSE_B1" in menu_event),
        ("forced cast is in Action palette", "CMD_FORCE_CAST_SPELL" in commands),
        ("forced cast uses the standard cast tile", "case CMD_FORCE_CAST_SPELL:" in tile_lookup
         and "return TILEG_CMD_CAST_SPELL;" in tile_lookup),
    ]
    palette = ("CMD_DROP_LAST", "CMD_WEAPON_SWAP", "CMD_CYCLE_QUIVER_FORWARD",
               "CMD_CYCLE_QUIVER_BACKWARD", "CMD_SWAP_QUIVER_RECENT", "CMD_SHOUT")
    checks += [(f"{cmd} is in Action palette", cmd in commands.split("ct_action_commands[]", 1)[1].split("};", 1)[0])
               for cmd in palette]
    checks.append(("autopickup is in System palette",
                   "CMD_TOGGLE_AUTOPICKUP" in commands.split("ct_system_commands[]", 1)[1].split("};", 1)[0]))
    checks += [
        ("Find/Aim pages link to compact target cycling page",
         'add("Target cycling...", cycle_targets)' in chooser
         and 'add("More find options...", find_more)' in chooser),
        ("target cycling page exposes beam cycling", '"Cycle beam path", CMD_TARGET_CYCLE_BEAM' in cycle_page),
        ("target cycling page exposes forward object cycling", '"Next object", CMD_TARGET_OBJ_CYCLE_FORWARD' in cycle_page),
        ("target cycling page exposes backward object cycling", '"Previous object", CMD_TARGET_OBJ_CYCLE_BACK' in cycle_page),
        ("all newly routed commands exist", all(name in command_defs for name in (
            "CMD_FORCE_CAST_SPELL,", "CMD_DROP_LAST,", "CMD_WEAPON_SWAP,",
            "CMD_CYCLE_QUIVER_FORWARD,", "CMD_CYCLE_QUIVER_BACKWARD,",
            "CMD_SWAP_QUIVER_RECENT,", "CMD_SHOUT,", "CMD_TOGGLE_AUTOPICKUP,",
            "CMD_TARGET_CYCLE_BEAM,", "CMD_TARGET_OBJ_CYCLE_BACK,",
            "CMD_TARGET_OBJ_CYCLE_FORWARD,"))),
    ]
    failures = 0
    for label, passed in checks:
        print(f"{'PASS' if passed else 'FAIL'} {label}")
        failures += not passed
    print(f"{len(checks) - failures}/{len(checks)} checks passed")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
