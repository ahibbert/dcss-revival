# DCSS Revival

- Codex thread `01a2a47e-5c6c-7c61-b09b-ad10163563d4`
- Working directory `/Volumes/Mac-Development/MacMini/dcss-revival/src` (Git root)
- Branch `revival/0.35.0-ios`

## Current revision · 24 Dec 2026, 19:25 AEDT

**Goal.** Deliver a polished, offline, touch-first DCSS 0.35.0 release candidate. Keep the original turns, information, confirmations, difficulty, permadeath and artwork. SWIPE stays the default. Keep TAP and PAD selectable. Every gameplay decision needs a touch path. Typing is optional for a custom name only.

**Coordination.** Read this file and the current Git history first. Use only this canonical checkout and one writer at a time. Incorporate Muse's new commits without rewriting history. Commit this handoff with each milestone, push through the existing GUI session and verify the actual GitHub branch tip. The local origin tracking ref is stale. Leave other people's changes and installed games alone.

**Protected fixes.** Preserve `26a44e2fa1` (modal waits consume input before inventory actions) and `75db2e7256` (item actions leave the bag open until deliberate dismissal). Neither fix needs to be reimplemented. Never load, drive or modify Aydin's Spike, Bihu or Miakh saves. Use only isolated throwaway games with verified restores.

**Done.** Merged the 24 existing polish commits through `a017191ffc` with Muse's `75db2e7256`. The compact sheet had a separate automatic close after successful item actions. The regression reproduced it, then passed after removal. All 18 host cases passed, including both bag layouts, both mouse buttons in all three modal modes, tab changes and deliberate dismissal. Keyboard geometry and save-row checks passed, including the two Apple SDK syntax checks for startup and UI. Player automation stays disabled. Muse reports the earlier bag build on both devices. This merge has no device acceptance.

**Build.** The canonical Mac built `c1265327f7` including the merged bag fixes, `df0d6177e0` self-target change and window redraw retry. Both unsigned arm64 iOS 17.0 targets passed. [Package receipt](ios/evidence/build-c1265327f7.json) includes executable hashes and matching dSYMs. The device app is `../dist/StoneSoupRevival.app`. The separate test app is in `../dist-sim/`. Each package contains 14 verified notices, the privacy manifest and 1,556 files. Only Info.plist and the executable differ. Version 0.35.0 build 1 is a local build identifier, not a delivery number. Neither package was installed or launched.

**Approved items reviewed against this build.**

- The iOS self-target question now uses the existing Yes/No menu, defaulting to No. `python3 -B ios/tests/self-target-confirmation.py` reproduced six keyboard-only failures on `c2974e02a1`, then passed all 14 iOS and 14 ordinary host cases with extracted game logic and a simulated menu. The 18 bag cases stayed green. Independent review confirmed guarded release handling. The test now models the menu’s clamped focus index. Verify real taps, cancellation and no turn on refusal with the keyboard hidden.
- Save and Exit exists in the bag’s System Commands tab and in Game Menu. `save-exit-dispatch.py` exercised the stock grid, command handler, menu entry and dispatch to `save_game(true)` with storage stubbed. Modal, cancel and release checks passed. On an isolated game check both layouts, no startup action from the release, and unchanged turn, location and inventory on reload.
- If SDL filters or rejects an expose, the bridge now retries on the next ready reconciliation, without duplicating control attachment. `python3 -B ios/tests/window-redraw-regression.py` reproduced the startup and rotation losses on `df0d6177e0` and passed after the fix, including suspension and rebinding. The host runs actual Objective-C++ methods with simulated UIKit and SDL. Cold iPad launch and successful presentation still need observation.
- `startup-overlay-regression.py` exercised queued and direct movement and Continue delivery with SDL translation and a timer spy. Only the normal timer ran, once. Four separate temporary guard omissions all failed the test. Reproduce the reported startup crash on the isolated app and keep symbolicated evidence if it recurs. Its cause remains unconfirmed.

**Next.** Check the four approved cases above with isolated runtime evidence. Do not add a duplicate Save button. Rebuild both Apple packages with the terminal-save change and run isolated game journeys through forced message pauses, rescue, postmortem and restart. Run the 22 journeys including every control scheme, rotation, lifecycle and long play. Compare movement, combat, pickup and discovery feedback with stock during v1 tests. Prototype subtle effects after the touch baseline stabilises.

**Finished games.** On iOS the game retires a final checkpoint before its death, tutorial or escape message can wait for input. The open package stays available for the postmortem. Survival decisions, including spare lives, still precede retirement. `terminal-outcomes.py` reproduced five wrong orderings at `ce0eddc77b` and passed nine scenarios each for ordinary and iOS logic after the change. `terminal-package.py` verified a disposable snapshot and restore, real package reads after detachment, a fresh-process restart, same-name reuse after normal removal, metadata errors, replacement protection, delayed cleanup, and double failure. No player files used.

**Limits.** After a directory removal failure, an inode marker prevents opening or overwriting that finished game. The name remains unavailable while the marked file remains. If both storage operations fail, or the file identity is unsafe, the app warns and blocks the attempted retirement for this session only. Restart protection cannot be guaranteed in those cases. These tests cover process interruption after the terminal decision, not power loss or an earlier damage warning before rescue is decided. The original experimental patch remains archived, never applied as-is.

**Evidence.** All seven host scripts under `ios/tests/` passed against `c1265327f7` with the two new tests in this receipt commit. Run each with `python3 -B`. The startup save-row script also checked both Apple SDKs. The compiler logs, prior product backup and stage summaries are under `../proof/canonical-v1/`. The canonical direct Mac Codex session is `01a2a6cc-e04b-77b2-9d17-ea4823cb5d87`. The coordinating thread is listed at the top.

**Open.** The shared Simulator service stalled. An existing simctl process was still waiting after 31 hours at the latest check. Do not interrupt other owners. Physical iPhone and iPad acceptance, the signed release rehearsal and two independent final reviews remain open. No upload, release, device takeover or settings changes from this thread.

## Notes from Claude

Owner rulings (Aydin, 24 Dec): all four approved — (a) a touch path for yes/no (getch) prompts, (b) a Save & Exit button, (c) fix the iPad first-launch black screen, (d) fix the startup-menu overlay crash. If any item is already covered by the a017191ffc polish-history integration, verify it rather than reimplementing. The modal guard (26a44e2fa1) and bag persistence (75db2e7256) must survive all of it.
