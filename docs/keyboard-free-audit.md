# Keyboard-Free Audit — DCSS Revival (iOS)

**Date:** 28 December 2026 · **Build audited:** 25 (source HEAD `973c0c253e`,
branch `revival/0.35.0-ios`) · **Phase:** 1 of 2 (audit only; implementation
is Phase 2)

## Why this audit exists

Aydin's direction (28 Dec 2026, from his build-25 deep playthrough):

> "Can we do a full audit of things like 'press m' to open whatever — we
> don't want anything to need the keyboard, it was really just for
> troubleshooting. If there's a menu we need it to be accessible graphically."

The on-screen **KB button is a troubleshooting fallback only**. No gameplay
function may require it. This audit enumerates every player-facing command
in DCSS 0.35 and records, from source, how a touch player reaches it today.

## Method and scope

- Command set taken from `crawl-ref/source/command-type.h` and the default
  keymap `crawl-ref/source/cmd-keys.h`, across all keymap contexts: main
  game, targeting, level map, menus, character creation.
- Key aliases of the same `CMD_*` (numpad / vi-keys / arrows) are counted
  once. The 24 directional variants (move / run / attack × 8) are grouped
  as three rows.
- Wizard-mode commands (`CMD_WIZARD`, `CMD_TARGET_WIZARD_*`,
  `CMD_MAP_WIZARD_*`, `CMD_EXPLORE_MODE`) are excluded as a group: the
  shipped build is a non-wizard build, so none of them can occur in play.
- Classifications: **Graphical** (a touch button, gesture, tap target or
  native control exists today) · **Panel** (reachable through an existing
  graphical panel/chooser, possibly buried) · **Partial** (graphical entry,
  but a step inside the flow is still key-driven) · **GAP** (keyboard-only)
  · **Not needed** (no player function on this platform, with reasoning).

## The touch surface that already exists (verified in source)

- **Native UIKit controls** (`ios/ios_controls.mm`): Char button (`@` →
  build-25 description popup), Auto button (auto-explore, `o`), Bag button
  (opens the tabbed sheet), KB button (fallback under audit), gear button
  ("Movement and help" card: movement scheme chooser, help text, Return to
  main menu, Share diagnostics, Done), phone stat-strip toggle,
  Continue/`--more--` button, Yes/No prompt buttons, 9-way PAD cluster.
- **Movement**: Swipe (default), Tap-a-square, PAD; hold repeats
  (`RevivalMovement.h`, `ios_controls.mm`).
- **The bag sheet is the tabbed sidebar** (`tilesdl.cc` Revival panel
  code): pulling up the bag presents `TabbedRegion` with Item, Spell,
  Memorise, Ability, Monster, Skill, Command, System-Command and
  Navigation tabs. Tapping a tab icon switches tabs
  (`tilereg-tab.cc` `TabbedRegion::handle_mouse`); tapping cells in each
  region acts (`tilereg-inv/spl/mem/abl/skl/mon.cc`).
- **Command palettes** (`tilereg-cmd.h`, `tilereg-cmd.cc`): three
  tappable command-tile grids — Action commands, System commands,
  Navigation commands. A tap runs `process_command` directly.
- **Bag item popup** (`describe.cc` `describe_bag_item` /
  `_allowed_actions`): tapping an item in the bag opens its description
  popup with context actions — Read, Quaff, Evoke, Fire (missiles),
  Pickup, Quiver, Wield, Unwield, Wear/Remove armour, Wear/Remove
  jewellery, Drop (with a touch amount chooser), Adjust, Set skill
  target, Inscribe.
- **Dungeon taps** (`tilereg-dgn.cc`): tap a square to travel there
  (`click_travel` — walks, opens doors, uses stairs); tap an adjacent
  monster to attack; tap a distant monster to trigger the quiver primary
  action (fire/cast); tap your own square to pick up (menu if several),
  use stairs, or wait one turn. Minimap taps travel (`tilereg-map.cc`);
  message-area tap opens message history (`tilereg-msg.cc`); stat-area
  tap shows the resists screen (`tilereg-stat.cc`).
- **Targeting cluster** (native, `RevivalAim.h`, `directn.cc`): Select /
  Cancel / More / Next / Prev, plus the paged `target_options()` chooser
  (examine square; find target/feature/stairs; aim options incl.
  show/hide path, endpoint, beyond-range, compass directions; actions and
  help; look-mode exclusion cycling).
- **Level-map cluster** (native, `viewmap.cc`): Select / Exit / More /
  Find / Look, plus the paged `map_options()` chooser (find
  feature/stash/waypoint/altar, change level, set waypoint, travel
  exclusions, annotate level, zoom, map memory, map help). Entering map
  mode auto-activates the Navigation tab (`tilesdl.cc`).
- **Menus**: the game's `Menu` UI handles mouse press/release as
  select/confirm keys (`menu.cc`), scrolls via UI widgets (`ui.cc`), and
  Revival pickers add touch footers (`revival-touch-picker.h`).
- **Pinch zoom** (`ios_controls.mm` `handlePinch` → Ctrl+= / Ctrl+−).

## Headline finding

The command that prompted this audit — **`m`, skills — is already
graphical**: the bag sheet's Skill tab toggles training per skill on tap
(`tilereg-skl.cc`), and both command palettes carry a
`CMD_DISPLAY_SKILLS` tile. The same is true of spells, abilities,
religion, mutations, the overmap, interlevel travel and the full map.
The dominant problem is **discoverability, not absence**: these routes
live behind an unlabelled tab bar inside the bag sheet, and nothing in
the game tells a touch player they are there. (The gear card's help text
is the only pointer: "Open the bag for commands. Under Navigation, open
the map.") Phase 2 is therefore mostly *surfacing* existing routes, plus
a short list of genuinely missing ones below.

## Summary counts

Main-game context (74 rows in the table below; aliases merged,
directional families grouped):

| Classification | Count |
|---|---|
| Graphical (incl. covered in substance by a graphical equivalent) | 43 |
| Panel (graphical but buried) | 3 |
| Partial (graphical entry, key-driven step inside) | 3 |
| GAP — keyboard-only | 21 |
| Not needed / not applicable on iOS | 4 |

Targeting context: every primary function is graphical (aim cluster,
tap-to-aim, `target_options()` chooser); 3 gaps, all minor/obscure.
Level-map context: every command is graphical or panel via the map
cluster, `map_options()` and the Navigation palette.
Menus: graphical, with two exceptions (in-menu examine, menu search).
Character creation: graphical except name entry (sanctioned text, below).

## Main-game table

| Key | Command | Route today | Class | Evidence |
|---|---|---|---|---|
| dirs | CMD_MOVE_* ×8 | Swipe / tap square / PAD | Graphical | ios_controls.mm; RevivalMovement.h |
| Shift-dirs | CMD_RUN_* ×8 | Tap distant square = travel | Graphical | tilereg-dgn.cc `tile_click_cell` |
| Ctrl-dirs | CMD_ATTACK_* ×8 | Tap adjacent monster attacks; attack toward an empty square is key-only | Partial | tilereg-dgn.cc |
| `.` `s` | CMD_WAIT | Tap own square (empty floor); PAD centre | Graphical | tilereg-dgn.cc; ios_controls.mm |
| `5` | CMD_REST | Action palette tile | Graphical | tilereg-cmd.h |
| `o` | CMD_EXPLORE | Native Auto button; Action tile | Graphical | ios_controls.mm `startAutoExplore` |
| `v` | CMD_PRIMARY_ATTACK | Tap adjacent monster | Graphical | tilereg-dgn.cc |
| `f` | CMD_FIRE | Tap distant monster (quiver primary); bag popup Fire | Graphical | tilereg-dgn.cc `_handle_distant_monster`; describe.cc |
| `p` | CMD_AUTOFIRE | — | **GAP** (minor) | cmd-keys.h only |
| Tab | CMD_AUTOFIGHT | — | **GAP** (core loop) | cmd-keys.h only |
| `z` | CMD_CAST_SPELL | Spells tab: tap spell casts | Graphical | tilereg-spl.cc |
| `Z` | CMD_FORCE_CAST_SPELL | — | **GAP** (minor) | cmd-keys.h only |
| `I` | CMD_DISPLAY_SPELLS | Spells tab (the list itself) | Graphical | tilereg-spl.cc (describing one spell is right-click only — minor note) |
| `M` | CMD_MEMORISE_SPELL | Memorise tab: tap spell learns it; Action tile | Graphical | tilereg-mem.cc |
| `a` | CMD_USE_ABILITY | Abilities tab: tap ability activates | Graphical | tilereg-abl.cc |
| `m` | CMD_DISPLAY_SKILLS | Skill tab: tap skill toggles training; Action + System tiles | Graphical | tilereg-skl.cc; tilereg-cmd.h |
| `i` | CMD_DISPLAY_INVENTORY | Native Bag button (Item tab) | Graphical | ios_controls.mm `toggleBag` |
| `g` `,` | CMD_PICKUP | Tap own square / floor-item tap / popup Pickup | Graphical | tilereg-dgn.cc; tilereg-inv.cc; describe.cc |
| `d` | CMD_DROP | Action tile (drop menu); popup Drop + amount chooser | Graphical | tilereg-cmd.h; describe.cc |
| `D` | CMD_DROP_LAST | — | **GAP** (minor; popup drop covers the need) | cmd-keys.h only |
| `e` | CMD_EQUIP | Popup Wield/Wear actions per item | Graphical (substance) | describe.cc `_allowed_actions` |
| `c` | CMD_UNEQUIP | Popup Unwield/Remove actions per item | Graphical (substance) | describe.cc `_allowed_actions` |
| `w` | CMD_WIELD_WEAPON / CMD_UNWIELD_WEAPON | Popup actions | Graphical | describe.cc `_allowed_actions` |
| `W` `T` | CMD_WEAR_ARMOUR / CMD_REMOVE_ARMOUR | Popup actions | Graphical | describe.cc `_allowed_actions` |
| `P` `R` | CMD_WEAR_JEWELLERY / CMD_REMOVE_JEWELLERY | Popup actions | Graphical | describe.cc `_allowed_actions` |
| `q` | CMD_QUAFF | Popup action (potions) | Graphical | describe.cc `_allowed_actions` |
| `r` | CMD_READ | Popup action (scrolls) | Graphical | describe.cc `_allowed_actions` |
| `V` | CMD_EVOKE | Popup action (evokables) | Graphical | describe.cc `_allowed_actions` |
| `Q` | CMD_QUIVER_ITEM | Popup action | Graphical | describe.cc `_allowed_actions` |
| `'` | CMD_WEAPON_SWAP | — | **GAP** (minor; popup wield covers the need) | cmd-keys.h only |
| `(` `)` `]` | CMD_CYCLE_QUIVER_FORWARD / BACKWARD, CMD_SWAP_QUIVER_RECENT | In-targeting equivalents exist (chooser Tools page); main context key-only | **GAP** (minor) | directn.cc `target_options`; cmd-keys.h |
| `O` | CMD_OPEN_DOOR | Tap adjacent closed door (travel handles it) | Graphical | tilereg-dgn.cc `click_travel` |
| `C` | CMD_CLOSE_DOOR | Tap adjacent open door | Graphical | tilereg-dgn.cc `click_travel` |
| `<` `>` | CMD_GO_UPSTAIRS / CMD_GO_DOWNSTAIRS | Tap stairs square, or tap own square on stairs | Graphical | tilereg-dgn.cc |
| `X` | CMD_DISPLAY_MAP | Navigation palette tile (minimap right-click route is unreachable by touch) | Panel | tilereg-cmd.h; tilereg-map.cc |
| `x` | CMD_LOOK_AROUND | — (in-mode controls exist once entered; map-mode Look covers inspection in substance) | **GAP** (entry point) | directn.cc; viewmap.cc |
| `@` | CMD_DISPLAY_CHARACTER_STATUS | Native Char button → description popup | Graphical | ios_controls.mm `showCharacterInfo` |
| `%` | CMD_RESISTS_SCREEN | System palette tile; stat-area tap | Graphical | tilereg-cmd.h; tilereg-stat.cc |
| `^` | CMD_DISPLAY_RELIGION | System palette tile | Graphical | tilereg-cmd.h |
| `A` | CMD_DISPLAY_MUTATIONS | System palette tile | Graphical | tilereg-cmd.h |
| `\` | CMD_DISPLAY_KNOWN_OBJECTS | System palette tile | Graphical | tilereg-cmd.h |
| Ctrl-O | CMD_DISPLAY_OVERMAP | System palette tile | Graphical | tilereg-cmd.h |
| `G` | CMD_INTERLEVEL_TRAVEL | Action palette tile | Graphical | tilereg-cmd.h |
| Ctrl-F | CMD_SEARCH_STASHES | Action palette tile | Graphical | tilereg-cmd.h |
| Ctrl-P | CMD_REPLAY_MESSAGES | System palette tile; message-area tap | Graphical | tilereg-cmd.h; tilereg-msg.cc |
| `?` | CMD_DISPLAY_COMMANDS / CMD_LOOKUP_HELP | System + Action palette tiles (opens help menu) | Graphical | tilereg-cmd.h |
| `~` F1 | CMD_GAME_MENU | System palette tile; gear card covers save-and-exit | Graphical | tilereg-cmd.h; ios_controls.mm |
| `S` | CMD_SAVE_GAME | Game menu / gear "Return to main menu" (`~` then `S`) | Graphical (substance) | ios_controls.mm |
| Ctrl-S | CMD_SAVE_GAME_NOW | System palette tile | Graphical | tilereg-cmd.h |
| Ctrl-Q | CMD_QUIT | Game menu Quit entry | Graphical (substance) | cmd-keys.h; Menu |
| `}` | CMD_DISPLAY_RUNES | — (runes also shown on the overmap screen) | **GAP** (minor) | cmd-keys.h only |
| `$` `"` `[` | CMD_LIST_GOLD / CMD_LIST_JEWELLERY / CMD_LIST_ARMOUR | — (bag grid shows all items, unfiltered) | **GAP** (minor) | cmd-keys.h only |
| `#` | CMD_CHARACTER_DUMP | — (morgues/dumps already sync via iCloud) | **GAP** (obscure) | cmd-keys.h only |
| `E` | CMD_EXPERIENCE_CHECK | — (Char popup shows level/XP in substance) | **GAP** (minor) | cmd-keys.h only |
| `;` | CMD_INSPECT_FLOOR | — (Examine square / map Look cover inspection) | **GAP** (minor) | cmd-keys.h only |
| `\|` | CMD_SHOW_TERRAIN | — | **GAP** (obscure) | cmd-keys.h only |
| `=` | CMD_ADJUST_INVENTORY | Popup Adjust action opens the flow; the letter-choice step inside is key-driven | Partial | describe.cc `_allowed_actions` |
| `{` | CMD_INSCRIBE_ITEM | Popup Inscribe action opens the flow; then free-text entry | Partial (text) | describe.cc `_allowed_actions` |
| `:` | CMD_MAKE_NOTE | — | **GAP** (entry + text) | cmd-keys.h only |
| `!` | CMD_ANNOTATE_LEVEL | Map chooser "Annotate level" opens it; then free-text entry | Panel (text step) | viewmap.cc `map_options` |
| (popup) | CMD_SET_SKILL_TARGET | Popup action; numeric target step inside | Graphical (minor numeric step) | describe.cc `_allowed_actions` |
| `t` | CMD_SHOUT | — | **GAP** (minor) | cmd-keys.h only |
| Ctrl-A | CMD_TOGGLE_AUTOPICKUP | — | **GAP** (minor) | cmd-keys.h only |
| Ctrl-C | CMD_CLEAR_MAP | — (map-mode equivalent exists in the map chooser) | **GAP** (obscure) | cmd-keys.h only |
| Ctrl-T | CMD_IGNORE_INVISIBLE | — | **GAP** (obscure) | cmd-keys.h only |
| Ctrl-W | CMD_FIX_WAYPOINT | — (setting waypoints is graphical in the map chooser) | **GAP** (obscure) | cmd-keys.h only |
| Ctrl-X | CMD_FULL_VIEW | — (targeting equivalent covered by "Target list") | **GAP** (obscure) | cmd-keys.h only |
| `` ` `` `0` | CMD_PREV_CMD_AGAIN / CMD_REPEAT_CMD | — | **GAP** (obscure) | cmd-keys.h only |
| `-` | CMD_EDIT_PLAYER_TILE | Doll editor is a UI widget (`UIDollEditor`); entry from creation/menus | Panel (verify on device) | tilereg-doll.cc |
| Ctrl-`+`/`-` | CMD_ZOOM_IN / CMD_ZOOM_OUT | Pinch gesture | Graphical | ios_controls.mm `handlePinch` |
| Ctrl-R | CMD_REDRAW_SCREEN | — | Not needed | SDL renderer redraws continuously |
| Ctrl-Z | CMD_SUSPEND_GAME | — | Not needed | iOS app switching suspends; saves sync via iCloud |
| Ctrl-D / Ctrl-E | CMD_MACRO_MENU / CMD_MACRO_ADD | — | Not needed (deliberate) | Macros automate physical-keyboard sequences; the port's premise is keyboard-free play |
| F11 / F12 | CMD_TOGGLE_TAB_ICONS / CMD_TOGGLE_KEYBOARD | Android-only bindings | Not applicable | KB is a native button on iOS |

## Targeting context (entered graphically via cast / fire / quiver flows)

Graphical via the aim cluster + tap-to-aim + `target_options()` chooser
(`directn.cc`): cursor movement (tap), Select, Cancel, Next/Prev target,
Examine square, Target list (full describe), targeting help, Show/Hide
path (beam toggle), Select as endpoint, Select beyond range / endpoint
beyond range, straight-line compass directions, Find you / trap / portal
/ altar / upstairs / downstairs, Travel-or-mark for pickup, look-mode
Cycle exclusion, Choose action, Previous/Next action (quiver cycling).

Gaps inside targeting (all minor/obscure):

| Key | Command | Note |
|---|---|---|
| Ctrl-C | CMD_TARGET_CYCLE_BEAM | Cycles beam-path variants; no chooser entry |
| `'` `;` `/` `*` | CMD_TARGET_OBJ_CYCLE_FORWARD / BACK | Object cycling; no chooser entry |

## Level-map context (entered via the Navigation palette)

Graphical via the map cluster (Select = go to target, Exit, Look =
describe, Find/More = `map_options()`) and the Navigation palette:
cursor by tap, go to target, exit, describe, find
upstair/downstair/you/portal/trap/altar/stash/waypoint/excluded,
previous/next/choose level, set waypoint, exclusions (cycle, radius,
find, clear with confirmation), annotate level, zoom in/out, map memory
(find unexplored, clear, forget with confirmation, restore), map help,
explore-from-map. No gaps found in this context. (`CMD_MAP_TOGGLE_TITLE`
is console-only — `#ifndef USE_TILE_LOCAL` — and cannot occur here.)

## Menus

Game menus are touch-operable: tap an entry to select/confirm
(`menu.cc` mouse handling), scroll and page via UI widgets (`ui.cc`),
with Revival picker footers (Cancel / Up / Down) on Revival-built
pickers (`revival-touch-picker.h`). Multi-select menus (drop, pickup)
use the same Menu machinery. Two exceptions:

| Key | Command | Note |
|---|---|---|
| right-click | in-menu examine (`CMD_MENU_EXAMINE`) | Mouse examine is the right button (CK_MOUSE_B2); touch supplies left only — **GAP** (minor) |
| Ctrl-F | CMD_MENU_SEARCH | Free-text search inside menus — **GAP** (minor, text) |

## Character creation

Species / background selection and all setup screens are game Menus
(touch, above). The doll editor (`-`) is a UI widget
(`tilereg-doll.cc` `UIDollEditor`) built from UI controls with mouse
event handling (`ui.cc`) — graphical by construction; on-device
verification is a Phase 2 test item. Name entry is the one sanctioned
use of text input (HANDOFF goal: "Typing is optional for a custom name
only" — a random name needs none).

## Text-entry functions (a class of their own)

These need characters, not commands: character name (sanctioned),
inscribe (`{`), make note (`:`), annotate level (`!` — graphical
entry), adjust-inventory letter choice (`=` — a single letter),
skill-target number, menu search (Ctrl-F). Proposal for Phase 2:
single-character and numeric choices go through the existing touch
picker (`revival-touch-picker.h`); genuine free text presents the iOS
system keyboard automatically when the game reaches a text prompt —
that is a designed text UI, distinct from the KB troubleshooting
button, which stays a fallback only.

## Gap list, in priority order (Phase 2 scope)

**P1 — core loop and surfacing**

1. **Discoverability of the bag-sheet tabs.** Skills, spells, abilities
   and both command palettes are graphical but hidden behind an
   unlabelled tab bar inside the bag sheet; Aydin's "press m" question
   is the symptom. *Route:* label the tabs / add a first-open hint in
   the sheet, and extend the gear card's help to name the tabs.
2. **CMD_LOOK_AROUND (`x`) entry.** No touch way to enter look mode
   from the dungeon view (its in-mode controls already exist).
   *Route:* a native "Look" entry — e.g. long-press a square to enter
   look mode there, or a button beside the aim cluster pattern.
3. **CMD_AUTOFIGHT (Tab).** The standard fight-until-interrupted loop
   has no touch route. *Route:* add to the Action palette as a
   Revival row, or a native combat button.
4. **CMD_AUTOFIRE (`p`).** Repeat the quiver action without re-aiming.
   *Route:* same surface as autofight.

**P2 — in-run commands**

5. **CMD_FORCE_CAST_SPELL (`Z`).** *Route:* long-press a spell in the
   Spells tab, or a chooser entry in the cast flow.
6. **Right-click describes in tab regions** (describe spell / skill /
   ability). *Route:* long-press a cell opens its description,
   mirroring the bag popup pattern.
7. **In-menu examine** (right-click in menus). *Route:* long-press a
   menu entry, or an Examine footer button in Revival menu handling.
8. **CMD_DROP_LAST (`D`), CMD_WEAPON_SWAP (`'`), main-context quiver
   cycling (`(` `)` `]`), CMD_SHOUT (`t`), CMD_TOGGLE_AUTOPICKUP
   (Ctrl-A). *Route:* Revival rows in the Action/System palettes, or
   bag popup additions where item-scoped.
9. **Targeting object/beam cycling** (CMD_TARGET_OBJ_CYCLE_*,
   CMD_TARGET_CYCLE_BEAM). *Route:* add rows to the `target_options()`
   Find/Aim pages.

**P3 — obscure or covered in substance (decision recorded per item in
Phase 2; default is to leave keyboard-only with the reasoning here)**

10. Filtered lists (`$` `"` `[`), runes (`}`), experience check (`E`),
    inspect floor (`;`), show terrain (`|`), character dump (`#`),
    clear map (Ctrl-C), ignore invisible (Ctrl-T), fix waypoint
    (Ctrl-W), full view (Ctrl-X), repeat/again (`` ` `` `0`), menu
    search (Ctrl-F), make note entry (`:` — text class above),
    attack-toward-empty-square (Ctrl-dirs). Each is either a filtered
    view of data already on a graphical screen, a display toggle, or a
    keyboard-power-user shortcut whose underlying need has a graphical
    route named in the table.

## Corrections to the coordinator's starting inventory

- The brief that commissioned this audit listed the sidebar tabs as
  unverified; they are verified above — the spell, ability, skill,
  memorise and monster tabs all act on tap, and the three command
  palettes are full graphical command surfaces in their own right.
- Full-map entry is not keyboard-only: the minimap's right-click route
  is unreachable, but the Navigation palette's `CMD_DISPLAY_MAP` tile
  enters the map graphically. It is a discoverability gap (P1.1), not a
  missing function.
- No verified route in the coordinator's inventory was found to be
  absent or broken.
