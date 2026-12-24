# DCSS Revival

- Codex thread `01a2a47e-5c6c-7c61-b09b-ad10163563d4`
- Working directory `/Volumes/Mac-Development/MacMini/dcss-revival/src` (Git root)
- Branch `revival/0.35.0-ios`

## Current revision · 24 Dec 2026, 18:55 AEDT

**Goal.** Deliver a polished, offline, touch-first DCSS 0.35.0 release candidate. Keep the original turns, information, confirmations, difficulty, permadeath and artwork. SWIPE stays the default. Keep TAP and PAD selectable. Every gameplay decision needs a touch path. Typing is optional for a custom name only.

**Coordination.** Read this file and the current Git history first. Use only this canonical checkout and one writer at a time. Incorporate Muse's new commits without rewriting history. Commit this handoff with each milestone, push through the existing GUI session and verify the actual GitHub branch tip. The local origin tracking ref is stale. Leave other people's changes and installed games alone.

**Protected fixes.** Preserve `26a44e2fa1` (modal waits consume input before inventory actions) and `75db2e7256` (item actions leave the bag open until deliberate dismissal). Neither fix needs to be reimplemented. Never load, drive or modify Aydin's Spike, Bihu or Miakh saves. Use only isolated throwaway games with verified restores.

**Done.** Merged the 24 existing polish commits through `a017191ffc` with Muse's `75db2e7256`. The compact sheet had a separate automatic close after successful item actions. The regression reproduced it, then passed after removal. All 18 host cases passed, including both bag layouts, both mouse buttons in all three modal modes, tab changes and deliberate dismissal. Keyboard geometry and save-row checks passed, including the two Apple SDK syntax checks for startup and UI. Player automation stays disabled. Muse reports the earlier bag build on both devices. This merge has no device acceptance.

**Next.** Build the merged iOS app for devices and Simulator. Verify the four owner-approved items in Muse's note below against the integrated source before changing anything. The integration commit is `3a67f81e41`. Continue the interruption fix for terminal saves. A configured message pause in the stock console engine exposed a loadable prior checkpoint after a final death or departure. Resolve the handling of storage errors, spare lives, tutorial and victory before relying on it. Run the 22 journeys including every control scheme, rotation, lifecycle and long play. Compare movement, combat, pickup and discovery feedback with stock during v1 tests. Prototype subtle effects after the touch baseline stabilises.

**Evidence.** Run `python3 -B ios/tests/bag-persistence-regression.py` for the real input handlers with stub regions. The compiler logs, prior product backup and stage summaries are under `../proof/canonical-v1/`. The canonical direct Mac Codex session is `01a2a6cc-e04b-77b2-9d17-ea4823cb5d87`. The coordinating thread is listed at the top.

**Open.** The shared Simulator service previously stalled. Do not interrupt other owners. Physical iPhone and iPad acceptance, the signed release rehearsal and two independent final reviews remain open. No upload, release, device takeover or settings changes from this thread.

## Notes from Claude

Owner rulings (Aydin, 24 Dec): all four approved — (a) a touch path for yes/no (getch) prompts, (b) a Save & Exit button, (c) fix the iPad first-launch black screen, (d) fix the startup-menu overlay crash. If any item is already covered by the a017191ffc polish-history integration, verify it rather than reimplementing. The modal guard (26a44e2fa1) and bag persistence (75db2e7256) must survive all of it.
