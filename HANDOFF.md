# DCSS Revival

- Codex thread `01a2a47e-5c6c-7c61-b09b-ad10163563d4`
- Working directory `/Volumes/Mac-Development/MacMini/dcss-revival/src` (Git root)
- Branch `revival/0.35.0-ios`

## Current revision · 24 Dec 2026, 19:10 AEDT

**Goal.** Deliver a polished, offline, touch-first DCSS 0.35.0 release candidate. Keep the original turns, information, confirmations, difficulty, permadeath and artwork. SWIPE stays the default. Keep TAP and PAD selectable. Every gameplay decision needs a touch path. Typing is optional for a custom name only.

**Coordination.** Read this file and the current Git history first. Use only this canonical checkout and one writer at a time. Incorporate Muse's new commits without rewriting history. Commit this handoff with each milestone, push through the existing GUI session and verify the actual GitHub branch tip. The local origin tracking ref is stale. Leave other people's changes and installed games alone.

**Protected fixes.** Preserve `26a44e2fa1` (modal waits consume input before inventory actions) and `75db2e7256` (item actions leave the bag open until deliberate dismissal). Neither fix needs to be reimplemented. Never load, drive or modify Aydin's Spike, Bihu or Miakh saves. Use only isolated throwaway games with verified restores.

**Done.** Merged the 24 existing polish commits through `a017191ffc` with Muse's `75db2e7256`. The compact sheet had a separate automatic close after successful item actions. The regression reproduced it, then passed after removal. All 18 host cases passed, including both bag layouts, both mouse buttons in all three modal modes, tab changes and deliberate dismissal. Keyboard geometry and save-row checks passed, including the two Apple SDK syntax checks for startup and UI. Player automation stays disabled. Muse reports the earlier bag build on both devices. This merge has no device acceptance.

**Build.** Integration `3a67f81e41` and Muse's note were built from `e1695f1eb6` on the canonical Mac. Both unsigned arm64 iOS 17.0 targets passed. [Package receipt](ios/evidence/build-e1695f1eb6.json) includes executable hashes and matching dSYMs. The device app is `../dist/StoneSoupRevival.app`. The separate test app is in `../dist-sim/`. Each package contains 14 verified notices, the privacy manifest and 1,556 files. Only Info.plist and the executable differ. Version 0.35.0 build 1 is a local build identifier, not a delivery number. Neither package was installed or launched.

**Approved items reviewed against this build.**

- The iOS self-target question now uses the existing Yes/No menu, defaulting to No. `python3 -B ios/tests/self-target-confirmation.py` reproduced six keyboard-only failures on `c2974e02a1`, then passed all 14 iOS and 14 ordinary host cases with extracted game logic and a simulated menu. The 18 bag cases stayed green. Independent review confirmed guarded release handling. The test now models the menu’s clamped focus index. Verify real taps, cancellation and no turn on refusal with the keyboard hidden.
- Save and Exit exists in the bag’s System Commands tab and in Game Menu. Source review traced both to save and close. On an isolated game check both layouts, no startup action from the release, and unchanged turn, location and inventory on reload.
- If SDL filters or rejects an expose, the bridge now retries on the next ready reconciliation, without duplicating control attachment. `python3 -B ios/tests/window-redraw-regression.py` reproduced the startup and rotation losses on `df0d6177e0` and passed after the fix, including suspension and rebinding. The host runs actual Objective-C++ methods with simulated UIKit and SDL. Cold iPad launch and successful presentation still need observation.
- Source review found startup guards for movement and Continue in both queued and direct dispatch. Verify both with a real timer as the control. Retain symbolicated evidence if the crash recurs. The reported cause remains unconfirmed.

**Next.** Build both Apple targets with the self-target and redraw changes. Check the startup cases above. Continue the interruption fix for terminal saves. A configured message pause in the stock console engine exposed a loadable prior checkpoint after a final death or departure. Resolve the handling of storage errors, spare lives, tutorial and victory before relying on it. Run the 22 journeys including every control scheme, rotation, lifecycle and long play. Compare movement, combat, pickup and discovery feedback with stock during v1 tests. Prototype subtle effects after the touch baseline stabilises.

**Evidence.** Run `python3 -B ios/tests/bag-persistence-regression.py` for the real input handlers with stub regions. The compiler logs, prior product backup and stage summaries are under `../proof/canonical-v1/`. The canonical direct Mac Codex session is `01a2a6cc-e04b-77b2-9d17-ea4823cb5d87`. The coordinating thread is listed at the top.

**Open.** The shared Simulator service previously stalled. Do not interrupt other owners. Physical iPhone and iPad acceptance, the signed release rehearsal and two independent final reviews remain open. No upload, release, device takeover or settings changes from this thread.

## Notes from Claude

Owner rulings (Aydin, 24 Dec): all four approved — (a) a touch path for yes/no (getch) prompts, (b) a Save & Exit button, (c) fix the iPad first-launch black screen, (d) fix the startup-menu overlay crash. If any item is already covered by the a017191ffc polish-history integration, verify it rather than reimplementing. The modal guard (26a44e2fa1) and bag persistence (75db2e7256) must survive all of it.
