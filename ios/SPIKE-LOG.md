# Stone Soup Revival iOS spike log

## Run 2 — 22 Dec 2026

### Preflight

- Read `CODEX-V1-SPIKE-BRIEF.md` in full, including the Run 2 addendum.
- Confirmed branch `revival/0.35.0-ios` at `637dde951e`; working tree was clean.
- Studied the sibling Wesnoth `ios/build-ios.sh`, `package-app.sh`, `sign-and-install.sh`, and `toolchain-ios.cmake` patterns.
- Confirmed internal free space at approximately 16 GiB and external Mac-Development free space at approximately 529 GiB. No files were deleted.
- Fresh Mac Code status at 09:46 UTC reported an empty queue, no running job, no reservation, and no prepared phase. Its shared internal floor is 10 GiB.
- The independent queue coordinator status still reports its latest sample as 10 Dec 2026 and a `stale-sample` current issue. That observation cannot establish current queue/storage safety for admission. The Mac Code status is fresh but does not itself create an admitted job or prepared phase.

### Outcome

Stopped before Stage 1. The installed Mac Code route requires an owner-prepared and admitted exact execution contract; no phase for this spike exists, and the stale coordinator observer issue has not been reconciled. No build, signing, install, device launch, or upstream source edits were attempted. This is the run 2 admission blocker, not a build result. Resume after the observer issue is resolved and the exact stage contract can be admitted through the supported queue. Preserve this log and the clean source baseline.

## Run 3 — 22 Dec 2026

### Reconciled preflight

- Read the Run 3 addendum and verified the live coordinator sample at `2026-12-22T09:52:05Z` (age under 180 seconds at check), with 0 queued/running jobs, no reservation, and 16,845,676,544 internal bytes free. Mac Code status independently read at `09:53:12Z` also showed an empty queue and no reservation. The internal volume is above the 10 GiB floor; external SSD has approximately 529 GiB free.
- The queue telemetry observer is sampling live again. No cleanup or deletion was performed.
- Reviewed `PREPARED-PHASES.md`: each execution requires an exact registered phase contract with pinned executable/controller/source inputs, declared outputs and growth, finite eligibility, and an actual owner controller. The repo currently contains only this log; no iOS scripts, source controller, prepared phase, or prior build-stage artifacts exist.

### Outcome

The Run 2 telemetry blocker is resolved. Stage 1 is still not admitted: a fresh empty queue observation is not an execution contract, and no exact dependency-build controller/source manifest or phase has been prepared for the spike. No build or source changes were made in this run. This remains an admission boundary, not a technical build failure. Next action is to prepare the Stage 1 controller and exact phase contract in the repository, register it through the supported Mac Code route, and continue only after actual admission.

## Direct-route run — 22 Dec 2026 (Aydin's ruling: "the Wesnoth way")

Aydin ruled at ~21:06 AEDT that DCSS runs DIRECT on the Mac mini — SSH/GUI
session, local tooling, no mac_code_host queue, no phase contracts — exactly
as the Wesnoth Revival rounds were run. This run executed the v1 spike brief
that way. One Muse agent worked the mini end to end in a single evening
session.

### Outcome: EXIT CRITERION MET

The native SDL2 tiles build **boots on a real iOS device (iPhone 16 Pro Max)
into a playable dungeon level with tap movement working.**

Evidence (in `ios/evidence/`):

- `title-screen.png` — the final build booting to the full title screen:
  "Loading complete, press any key to start."
- `dungeon-after-tap-move.png` — Dungeon:1 in play: Spike the Minotaur
  Fighter (Health 19/19, Place: Dungeon:1), tiles, stats, inventory and
  message log rendered; the log's "You open the door." records the character
  having path-found across the entry room in response to a tap.
- `dungeon-second-tap.png` — a second tap registered on the map (targeting
  cursor visible beside the player).
- Launch log line from the device console: `Dungeon Crawl Stone Soup
  0.35.0-3-g9689b45c6c (SDL Tiles)`.

Character creation was driven by the game's own `-name` / `-species` /
`-background` command-line options plus synthetic SDL input events (menu
confirmation, then two map taps) injected by a temporary verification
harness in the iOS entry shim — the same events a player's taps produce.
The harness was removed after verification; the shipped shim keeps only two
harmless mouse-motion wake events (see fix 6). A later run also proved save
persistence: the same Spike save reloaded with "Welcome back".

### The build

Three stages, all scripts in `ios/`, modelled on the Wesnoth Revival
tooling: `gen-host.sh` (upstream's own code generators + host tilegen),
`build-libs-ios.sh` (vendored Lua with `-DLUA_USE_IOS` — its POSIX path
calls `system()`, which iOS forbids — and the SQLite amalgamation), and
`build-game-ios.sh` (the 316 game sources listed by upstream's Android.mk,
compiled for arm64-apple-ios17.0; SDL2/SDL2_image/FreeType reused from the
Wesnoth vcpkg install root). Signing/install follows the Wesnoth pattern:
ASC-API dev profile ("Stone Soup Revival Dev"), a GUI-session LaunchAgent
does codesign + `devicectl` install. Bundle `com.pebblerocket.dcssrevival`.

### Porting fixes (the actual spike findings)

Upstream changes are exactly three small patches; everything else lives in
the `ios/` tooling:

1. `main.cc` — the "Reveal in Finder" branch was guarded by
   `#ifdef TARGET_OS_MACOSX`, which is also true on iOS, where `system()`
   does not exist. Now `#if defined(TARGET_OS_OSX) && TARGET_OS_OSX`.
2. `glwrapper-ogl.cc` `load_texture` — the `glTexImage2D` internalformat
   was the component count `4` on every platform except Android. Desktop
   GL accepts that; OpenGL ES rejects it with `GL_INVALID_OPERATION`, so
   **every texture upload silently failed** and the game rendered black.
   Now `GL_RGBA` for all `USE_GLES` builds.
3. `glwrapper-ogl.cc` `reset_view_for_resize` — the non-Android GLES
   branch called `glOrthox`, the ES 1.0 *fixed-point* entry point, which
   reads its arguments as GLfixed and collapsed the projection to a sliver
   at the origin, clipping every draw. Now `glOrthof` for all GLES.

Build/entry-shim level (no upstream change):

4. **ES 1.1 context.** Upstream requests an ES 1.0 context only on Android;
   elsewhere SDL hands back its default ES 2.0 context, in which the
   fixed-function renderer is meaningless. `SDL_GL_SetAttribute` is a
   no-op until the video subsystem exists, so the shim calls
   `SDL_InitSubSystem(SDL_INIT_VIDEO)` first, then requests ES 1 +
   `SDL_GL_CONTEXT_PROFILE_ES`. Device reports the result as
   "OpenGL ES-CM 1.1 Metal".
5. **`dir_exists` / `HAVE_STAT`.** Startup died with "Save directory …
   does not exist and I can't create it": `_create_directory`'s
   `dir_exists()` uses `stat()` only under `HAVE_STAT`, which nothing
   defines; the `opendir()` fallback works on desktop/Android but the iOS
   sandbox denies `opendir()` on ancestor paths outside the container
   (`/var`), while `stat()` is allowed. `ios-prefix.h` defines
   `HAVE_STAT 1`.
6. **First frame.** The tiles UI draws on demand when an event arrives;
   iOS delivers no initial window event, so the startup screen waited
   forever on a black buffer. The shim posts two synthetic mouse-motion
   events a few seconds after launch to wake the loop (a real first touch
   does the same job, but the menu must be visible to be touched).
7. **Window geometry.** On iOS, SDL keeps the window size the game
   requests while the UIKit window/GL drawable follow the landscape-only
   scene; the game was laying out for a 440x956 portrait canvas stretched
   over a 2868x1320 drawable. The shipped `init.txt` sets
   `tile_window_width = 956` / `tile_window_height = 440` (the 16 Pro
   Max's landscape points) so the requested size matches the drawable.

### iPad

The same signed build installs to the iPad Air M3 via the sign script.
Launch verification is still outstanding: the iPad was asleep/locked each
time it was tried tonight (its developer tunnel had also dropped). Pick up
in the v1 remainder when it is next unlocked.

### Known leftovers for the v1 remainder (not spike blockers)

- Tiles render small on the phone — a `game_scale`/tile-scaling pass is
  wanted for playability.
- `init.txt`'s window size is currently the 16 Pro Max's; per-device
  sizing (or a first-run probe) is needed for other devices, iPad first.
- On-screen keyboard input story (name entry, text prompts), suspend/
  resume behaviour, and save management are untested beyond basic
  persistence.
- Non-fatal console noise: SDL's indirect-input hint warning and two
  "Unbalanced calls to begin/end appearance transitions" warnings.

## v1 remainder — zoom + control-scheme comparison — 23 Dec 2026

Direction from Aydin's hands-on play of the spike build (04:35 AEDT, his
screenshot: Spike in Dungeon:1 after killing an endoplasm):

1. "Definitely needs to be zoomed in a bit more."
2. Tap-to-move is "kinda annoying / clunky" — build alternative control
   schemes side by side for comparison: (a) tap baseline, (b) a native
   transparent d-pad (his example), (c) swipe-to-move per direction
   (specified by Aydin at 04:39: "swipe to move per direction which I
   think could also be good for mobile", 8-way).
3. Plus the standing remainder items: per-device window sizing,
   on-screen keyboard story, iPad launch check.

Run direct on the mini per Aydin's earlier ruling (no queue).

### Zoom

Root cause of the small tiles: upstream `do_layout()` in tilesdl.cc
shrinks the dungeon tile size until the full LOS diameter (17 cells)
fits the window height. On the phone's 440pt-tall window that forces
~26pt tiles no matter what `tile_cell_pixels` says, and
`zoom_dungeon()`'s own cap (window height / cell / 17 ≈ 0.8) makes
zoom-IN mathematically impossible on the phone.

Fix, in two parts:

- **Default:** the shipped/shim-generated init sets
  `tile_viewport_scale = 1.3` → dungeon tiles render at 32 × 1.3 ≈ 41pt
  (vs ~26pt), at the cost of seeing ~10 rows / ~13 columns of the LOS
  instead of all 17 — the trade Aydin asked for ("zoomed in a bit
  more", "less empty black").
- **Upstream patch #4 (tilesdl.cc, marked REVIVAL):** the three
  shrink-to-fit clamps in `do_layout()` now apply only when
  `scale <= 1.0` (an explicitly set zoom is respected; default
  behaviour is byte-for-byte upstream), and `zoom_dungeon()`'s cap is
  the larger of the LOS-fit value and a 6-visible-rows floor, so the
  zoom keys actually work on short screens.
- **Adjustable:** + / − buttons in the overlay cluster inject the
  game's own zoom bindings (Ctrl+'=' / Ctrl+'−', cmd-keys.h
  CMD_ZOOM_IN/OUT), 0.1 steps, session-only (upstream does not persist
  the scale).

### Control schemes (one build, switchable in-game)

All in the new `ios/ios_controls.{h,mm}`; `ios_main.mm` only calls it.
Everything drives the game by pushing SDL events — the same path a
keyboard/mouse takes (windowmanager-sdl.cc translates SDLK_KP_1..9 to
CK_NUMPAD_*, the standard numpad movement commands). A small cluster
at the bottom-right — [+][−][KB][MOVE: …] — switches schemes; the
choice persists in NSUserDefaults and every switch is written to the
device console and to `revival-controls.log` in the crawl dir.

- **TAP** — baseline. No overlays; upstream tap-to-move/pathfinding
  untouched.
- **PAD** — 3×3 grid of semi-transparent UIKit buttons, bottom-left,
  gaps pass touches through to the game. 8 directions + centre =
  wait (KP_5). Press injects the key; holding repeats (380ms delay,
  then every 130ms), like holding a movement key on desktop.
- **SWIPE** — Aydin's spec. A transparent touch layer over the left
  64% of the screen (dungeon side; the stats/inventory sidebar keeps
  real touches). Each ~30pt of finger travel injects one step in the
  travel direction (8-way quantised), re-anchoring after each step,
  so a long swipe chains steps. **Design call on hold-repeat: none.**
  A stationary held finger never moves the character — in DCSS an
  unintended step can be fatal, so steps cost deliberate travel. A
  quick tap (<0.35s, no travel) is forwarded as a synthetic mouse
  click, so tap-to-move, targeting and menu taps still work in
  SWIPE mode.

### Per-device window sizing

The spike's init.txt hardcoded the iPhone 16 Pro Max's 956×440. The
shim now regenerates the crawl dir's init.txt on every launch
(`RevivalWriteDeviceInit`): tile_window_width/height = the running
device's landscape points (iPhone 956×440, iPad Air 1180×820), plus
tile_cell_pixels 32 and the 1.3 zoom default. Saves are not touched;
the data-version copy logic is unchanged (no marker bump, so Spike's
save survives).

### On-screen keyboard

Upstream calls `SDL_StartTextInput()` only `#ifdef __ANDROID__`
(windowmanager-sdl.cc), so on iOS the system keyboard could never
appear and SDL_TEXTINPUT events were never generated — name entry and
search fields were dead ends. The cluster's **KB** button toggles
SDL_StartTextInput/StopTextInput; the game's own TEXTINPUT handling
(windowmanager-sdl.cc `send_textinput`) then delivers typed characters
to prompts — code-verified. On-device typing still needs a hands-on
check (devices were locked this run; see below).

### Verification status — read this before claiming more

- **Verified:** clean build (0 errors) with the patch and the new
  controls file; codesign OK; **installed on BOTH devices**
  (INSTALL_EXIT=0 for iPhone 16 Pro Max and iPad Air M3).
- **Not yet verified — both devices were locked.** Aydin unplugged the
  phone at ~04:32 and went to sleep; every launch attempt this run
  was refused by the OS ("device was not, or could not be,
  unlocked"). So: first launch of this build, the zoomed rendering,
  all three schemes, and the iPad launch check are all still
  UNPROVEN on device. The install is on both home screens ready for
  his hands-on comparison.
- **Ready-made verification for the next device session:** copy a
  file containing `armed-v2` to `Documents/StoneSoupRevival/
  revival-autoverify` in the app container, then launch. The shim
  consumes it (one-shot), starts Spike (Minotaur Fighter, creation
  args), and drives title → menu → dungeon → KP_6/KP_8 steps through
  the same injection the PAD/SWIPE schemes use; a screenshot then
  shows the zoomed dungeon and the movement results in the message
  log. (A stray `revival-autoverify` file containing "test-flag" sits
  in the iPhone container from route-testing the copy; the shim will
  consume and ignore it on next launch — harmless.)

### Files changed

- `crawl-ref/source/tilesdl.cc` — patch #4 (REVIVAL, zoom clamps).
- `ios/ios_controls.h`, `ios/ios_controls.mm` — new: init generation,
  control schemes, keyboard toggle, autoverify hook.
- `ios/ios_main.mm` — calls the above; autoverify character args.
- `ios/init.txt` — fallback template with the zoom default.
- `ios/build-game-ios.sh` — compiles ios_controls.mm.
