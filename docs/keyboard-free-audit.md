# Keyboard-Free Audit — DCSS Revival (iOS)

**Date:** 28 December 2026 · **Build audited:** 25 (source baseline
`973c0c253e`, branch `revival/0.35.0-ios`) · **Phase:** 2 source outcomes
recorded; no new build or device verification performed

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
| Graphical (incl. covered in substance by a graphical equivalent) | 58 |
| Panel (graphical but buried) | 1 |
| Partial (graphical entry, key-driven step inside) | 2 |
| GAP — keyboard-only | 9 |
| Not needed / not applicable on iOS | 4 |

The nine remaining main-context keyboard-only rows are accepted shortcuts or
low-frequency display toggles listed under Phase 2 outcomes. The attack-toward-
empty-square variant remains Partial: tapping an adjacent monster covers normal
attacks, while deliberately attacking empty floor is a niche technique. The
doll editor is a separate source finding: its entry is tap-reachable, but its
editing controls have no source mouse handler (see Phase 2 outcomes).

Targeting context: every function is graphical after the Phase 2 chooser
additions (aim cluster, tap-to-aim, and `target_options()`).
Level-map context: every command is graphical or panel via the map
cluster, `map_options()` and the Navigation palette.
Menus: graphical, including long-press examine and the Search footer.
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
| `p` | CMD_AUTOFIRE | Action palette | Graphical | tilereg-cmd.h; P1 |
| Tab | CMD_AUTOFIGHT | Action palette | Graphical | tilereg-cmd.h; P1 |
| `z` | CMD_CAST_SPELL | Spells tab: tap spell casts | Graphical | tilereg-spl.cc |
| `Z` | CMD_FORCE_CAST_SPELL | Action palette; standard cast tile | Graphical | tilereg-cmd.h; tilepick.cc; P2 |
| `I` | CMD_DISPLAY_SPELLS | Spells tab (the list itself) | Graphical | tilereg-spl.cc (describing one spell is right-click only — minor note) |
| `M` | CMD_MEMORISE_SPELL | Memorise tab: tap spell learns it; Action tile | Graphical | tilereg-mem.cc |
| `a` | CMD_USE_ABILITY | Abilities tab: tap ability activates | Graphical | tilereg-abl.cc |
| `m` | CMD_DISPLAY_SKILLS | Skill tab: tap skill toggles training; Action + System tiles | Graphical | tilereg-skl.cc; tilereg-cmd.h |
| `i` | CMD_DISPLAY_INVENTORY | Native Bag button (Item tab) | Graphical | ios_controls.mm `toggleBag` |
| `g` `,` | CMD_PICKUP | Tap own square / floor-item tap / popup Pickup | Graphical | tilereg-dgn.cc; tilereg-inv.cc; describe.cc |
| `d` | CMD_DROP | Action tile (drop menu); popup Drop + amount chooser | Graphical | tilereg-cmd.h; describe.cc |
| `D` | CMD_DROP_LAST | Action palette | Graphical | tilereg-cmd.h; P2 |
| `e` | CMD_EQUIP | Popup Wield/Wear actions per item | Graphical (substance) | describe.cc `_allowed_actions` |
| `c` | CMD_UNEQUIP | Popup Unwield/Remove actions per item | Graphical (substance) | describe.cc `_allowed_actions` |
| `w` | CMD_WIELD_WEAPON / CMD_UNWIELD_WEAPON | Popup actions | Graphical | describe.cc `_allowed_actions` |
| `W` `T` | CMD_WEAR_ARMOUR / CMD_REMOVE_ARMOUR | Popup actions | Graphical | describe.cc `_allowed_actions` |
| `P` `R` | CMD_WEAR_JEWELLERY / CMD_REMOVE_JEWELLERY | Popup actions | Graphical | describe.cc `_allowed_actions` |
| `q` | CMD_QUAFF | Popup action (potions) | Graphical | describe.cc `_allowed_actions` |
| `r` | CMD_READ | Popup action (scrolls) | Graphical | describe.cc `_allowed_actions` |
| `V` | CMD_EVOKE | Popup action (evokables) | Graphical | describe.cc `_allowed_actions` |
| `Q` | CMD_QUIVER_ITEM | Popup action | Graphical | describe.cc `_allowed_actions` |
| `'` | CMD_WEAPON_SWAP | Action palette | Graphical | tilereg-cmd.h; P2 |
| `(` `)` `]` | CMD_CYCLE_QUIVER_FORWARD / BACKWARD, CMD_SWAP_QUIVER_RECENT | Action palette | Graphical | tilereg-cmd.h; P2 |
| `O` | CMD_OPEN_DOOR | Tap adjacent closed door (travel handles it) | Graphical | tilereg-dgn.cc `click_travel` |
| `C` | CMD_CLOSE_DOOR | Tap adjacent open door | Graphical | tilereg-dgn.cc `click_travel` |
| `<` `>` | CMD_GO_UPSTAIRS / CMD_GO_DOWNSTAIRS | Tap stairs square, or tap own square on stairs | Graphical | tilereg-dgn.cc |
| `X` | CMD_DISPLAY_MAP | Navigation palette tile (minimap right-click route is unreachable by touch) | Panel | tilereg-cmd.h; tilereg-map.cc |
| `x` | CMD_LOOK_AROUND | Action palette Look row | Graphical | tilereg-cmd.h; P1 |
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
| `}` | CMD_DISPLAY_RUNES | System palette; reuses known-items tile | Graphical | tilereg-cmd.h; tilepick.cc |
| `$` `"` `[` | CMD_LIST_GOLD / CMD_LIST_JEWELLERY / CMD_LIST_ARMOUR | System palette; each reuses inventory tile | Graphical | tilereg-cmd.h; tilepick.cc |
| `#` | CMD_CHARACTER_DUMP | — (morgues/dumps already sync via iCloud) | **GAP** (obscure) | cmd-keys.h only |
| `E` | CMD_EXPERIENCE_CHECK | — (Char popup shows level/XP in substance) | **GAP** (minor) | cmd-keys.h only |
| `;` | CMD_INSPECT_FLOOR | — (Examine square / map Look cover inspection) | **GAP** (minor) | cmd-keys.h only |
| `\|` | CMD_SHOW_TERRAIN | — | **GAP** (obscure) | cmd-keys.h only |
| `=` | CMD_ADJUST_INVENTORY | Popup Adjust action; destination letters are a touch picker | Graphical | describe.cc; adjust.cc |
| `{` | CMD_INSCRIBE_ITEM | Popup Inscribe action; free-text prompt opens the system keyboard | Graphical | describe.cc; message.cc |
| `:` | CMD_MAKE_NOTE | System palette; free-text prompt opens the system keyboard | Graphical | tilereg-cmd.h; message.cc |
| `!` | CMD_ANNOTATE_LEVEL | Map chooser; optional Edit text opens the system keyboard | Graphical | viewmap.cc; dgn-overview.cc; message.cc |
| (popup) | CMD_SET_SKILL_TARGET | Popup action; touch target stepper or Type | Graphical | describe.cc; skill-menu.cc |
| `t` | CMD_SHOUT | Action palette | Graphical | tilereg-cmd.h; P2 |
| Ctrl-A | CMD_TOGGLE_AUTOPICKUP | System palette | Graphical | tilereg-cmd.h; P2 |
| Ctrl-C | CMD_CLEAR_MAP | — (map-mode equivalent exists in the map chooser) | **GAP** (obscure) | cmd-keys.h only |
| Ctrl-T | CMD_IGNORE_INVISIBLE | — | **GAP** (obscure) | cmd-keys.h only |
| Ctrl-W | CMD_FIX_WAYPOINT | — (setting waypoints is graphical in the map chooser) | **GAP** (obscure) | cmd-keys.h only |
| Ctrl-X | CMD_FULL_VIEW | — (targeting equivalent covered by "Target list") | **GAP** (obscure) | cmd-keys.h only |
| `` ` `` `0` | CMD_PREV_CMD_AGAIN / CMD_REPEAT_CMD | — | **GAP** (obscure) | cmd-keys.h only |
| `-` | CMD_EDIT_PLAYER_TILE | Game Menu item; tap-reachable from System palette. Editor controls are key-driven in source | Partial | main.cc; tilereg-doll.cc; Phase 2 source check |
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
use the same Menu machinery. Long-press examine and the Search footer close
the two exceptions found in the original audit:

| Touch route | Command | Route | Class | Evidence |
|---|---|---|---|---|
| long press | in-menu examine (`CMD_MENU_EXAMINE`) | Long press maps to the existing examine action | Graphical | menu.cc; P2 |
| Search footer | CMD_MENU_SEARCH | Filterable menus show Search; prompt opens system keyboard | Graphical | menu.cc; message input bridge |

## Character creation

Species / background selection and all setup screens are game Menus
(touch, above). The Game Menu exposes the doll editor through a tappable
entry, but the editor's own controls are keyboard-driven in source. Name
entry is the one sanctioned use of text input (HANDOFF goal: "Typing is
optional for a custom name only" — a random name needs none); the system
keyboard now opens automatically for that field.

## Text-entry functions (a class of their own)

These need characters, not commands: character name (sanctioned),
inscribe (`{`), make note (`:`), annotate level (`!`), adjust-inventory
letter choice (`=`), skill-target number, and menu search (Ctrl-F). Genuine
free text now starts and stops the iOS system keyboard with the prompt;
single-letter and numeric steps use touch pickers or steppers. The KB
troubleshooting button remains a separate fallback.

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

**P3 — obscure or covered in substance (decisions and reasoning recorded
under Phase 2 outcomes below)**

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

## Phase 2 outcomes

### P1 and P2

- **P1 (commit `27a703552d`):** tab names, a first-open hint, and gear-card
  help surface the existing bag tabs; Look Around, Autofight, and Autofire
  are now Action palette entries. This resolves the three P1 command gaps;
  the tab-discoverability issue is also addressed.
- **P2 (commit `4f7a43fdf8`):** Force Cast, Drop Last, Weapon Swap, quiver
  cycling, Shout, and Autopickup have palette or chooser routes. Long press
  describes spell, skill, ability, and menu entries; targeting exposes beam
  and object cycling. These close the corresponding P2 gaps.

### P3 decisions

- **Implement filtered gold, jewellery, and armour lists:** each is a System
  palette row because inspecting carried currency and worn gear is normal play.
  All three reuse the inventory command tile.
- **Implement rune display:** it is a System palette row because rune progress
  is a routine display screen. It reuses the known-items tile; the overmap
  remains another graphical place to see runes.
- **Leave Experience Check keyboard-only:** the Char popup already shows level
  and XP, so a second entry to the same data is unnecessary.
- **Leave Inspect Floor keyboard-only:** square examination and the map Look
  control cover floor inspection, as noted in the audit.
- **Leave Show Terrain keyboard-only:** this is an obscure display toggle with
  no separate touch need established by the audit.
- **Leave Character Dump keyboard-only:** character morgue/dump files already
  sync through iCloud; an in-game dump command adds no required play function.
- **Leave Clear Map keyboard-only:** the Navigation map chooser already has
  the equivalent clear-map operation.
- **Leave Ignore Invisible keyboard-only:** this obscure warning preference
  has no routine touch workflow identified.
- **Leave Fix Waypoint keyboard-only:** the map chooser already sets and finds
  waypoints graphically.
- **Leave Full View keyboard-only:** the targeting Target list gives the
  relevant full target description.
- **Leave Previous Command Again and Repeat Command keyboard-only:** these are
  power-user command-repeat shortcuts, not required for the touch play loop.
- **Wire Menu Search:** filterable menus now have a touch Search footer. The
  search prompt receives automatic system-keyboard presentation, so the entry
  is fully reachable without the troubleshooting KB button.
- **Implement Make Note entry:** a System palette row opens the normal note
  command; its shared text prompt presents the system keyboard automatically.
- **Keep attack-toward-empty-square Partial:** tapping an adjacent monster
  performs normal attacks; attacking empty squares is a niche technique.

The remaining nine keyboard-only rows among the original 21 main-context GAPs
are Experience Check, Inspect Floor, Show Terrain, Character Dump, Clear Map,
Ignore Invisible, Fix Waypoint, Full View, and Previous Command Again / Repeat
Command. The accepted reason for each is recorded above. Attack-toward-empty-
square is Partial and is outside that nine-row GAP count.

### Text-entry findings and changes

- Character-name entry is a custom `ui::TextEntry` backed by a
  `resumable_line_reader` in `newgame.cc`, rather than `msgwin_get_line`. Before
  Phase 2, neither that path nor generic iOS line prompts started SDL text
  input; the native KB button was the only iOS caller. Name entry now starts
  the native system keyboard while the name field is active, closes it during
  overwrite confirmation, and restores it if name editing resumes.
- Inscribe, Make Note, and the free-text branch of level annotation use
  `msgwin_get_line` / its history wrapper. That shared path now starts system
  text input at prompt entry and stops it when the prompt returns. Menu Search
  has its own `Menu::title_prompt` / resumable reader and now has the same
  start/stop lifetime through a touch footer. Typed characters continue through
  SDL `SDL_TEXTINPUT` to the game's existing readers.
- The KB troubleshooting button was not changed; it remains an explicit
  fallback toggle.
- Bag-item Adjust now presents all candidate inventory letters and their
  assigned item (or empty-slot label) in a `revival_touch_pick` picker.
- Set Skill Target already had a touch target stepper and a Type option in
  `skill-menu.cc`; no replacement was needed. The existing host test covers the
  numeric target writes and cancellation.

### Host/source checks for the two unverified items

- **Doll editor:** source confirms `UIDollEditor` is a `Widget` in the UI
  popup, and `ui.cc` dispatches mouse events through the UI tree. However,
  `UIDollEditor` has no mouse handler and `DollEditRegion::handle_mouse` is a
  no-op; its popup behavior is driven by key commands. Its entry is reachable
  with taps through System palette → Game Menu → Edit player tile. Host source
  therefore proves a touch-reachable entry, not touch-operable editing. The
  editor's on-device rendering and any runtime gestures remain device checks;
  the source currently indicates editing itself requires keyboard input.
- **Multi-select menus:** source traces a valid mouse press/release to
  `CK_MOUSE_B1`; `Menu::get_command` maps that to
  `CMD_MENU_TOGGLE_SELECTED` for `MF_MULTISELECT`, and the command inverts the
  hovered row's selection. The existing `multi-items.py` test exercises tap
  selection and deselection in pickup/drop flows and passed 29/29. This closes
  the tap-toggle question at host/source level.

### Focused verification

Ran with `TMPDIR` set to the checkout's existing `tmp` directory:

- `keyboard-free-phase2-display-text.py` — 8/8
- `doll-editor-source-audit.py` — passed all source assertions
- `multi-items.py` — 29/29
- `pushkey-textinput.py` — passed all three trace/input assertions
- `keyboard-free-phase2.py` — 19/19
- `keyboard-free-auto-combat.py` — 5/5
- `keyboard-free-look-entry.py` — 4/4
- `keyboard-free-tab-discoverability.py` — 4/4
- `skill-target.py` — 2/2 ordinary, 284/284 iOS
- `target-chooser.py` — 315 target checks passed
- `target-buttons.py` — 1,543 native targeting checks passed
- `level-notes.py` — 581 note, branch, cancellation, byte-limit, and warning
  checks passed
- `keyboard-frame-regression.py` — passed
- `bag-persistence-regression.py` — passed all listed bag, map, and modal
  regressions (failures=0)

No full game build, packaging, installation, or device verification was run.
