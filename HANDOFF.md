# DCSS Revival

- Codex thread `01a2a47e-5c6c-7c61-b09b-ad10163563d4`
- Working directory `/Volumes/Mac-Development/MacMini/dcss-revival/src` (Git root)
- Branch `revival/0.35.0-ios`

## Current revision · 24 Dec 2026, 17:42 AEDT

**Goal.** Deliver a polished, offline, touch-first DCSS 0.35.0 release candidate. Keep the original turns, information, confirmations, difficulty, permadeath and artwork. SWIPE stays the default. Keep TAP and PAD selectable. Every gameplay decision needs a touch path. Typing is optional for a custom name only.

**Coordination.** Read this file and the current Git history first. Use only this canonical checkout and one writer at a time. Incorporate Muse's new commits without rewriting history. Commit this handoff with each milestone, push through the existing GUI session and verify the actual GitHub branch tip. The local origin tracking ref is stale. Leave other people's changes and installed games alone.

**Protected fixes.** Preserve `26a44e2fa1` (modal waits consume input before inventory actions) and `75db2e7256` (item actions leave the bag open until deliberate dismissal). Neither fix needs to be reimplemented. Never load, drive or modify Aydin's Spike, Bihu or Miakh saves. Use only isolated throwaway games with verified restores.

**Done.** Confirmed both fixes are in the canonical GitHub tip at `75db2e7256`. Muse reports both devices received the bag fix. Owner acceptance remains open. Earlier Codex work through `a017191ffc` covered storage, reproducible builds, touch controls, inventory and confirmations. Its separate console experiments exposed rollback on interruption and a forced-message window that can reopen a finished run. These findings still require integration and iOS verification.

**Next.** Integrate the existing polish history here, resolving the overlapping inventory and panel changes in favour of deliberate dismissal and the modal guard. Review the in-progress terminal-save changes and repeat failure, revival and cleanup checks before relying on them. Verify both Apple targets, then run the 22 journeys, including rotation, lifecycle, real endings and long play. Record stock comparisons for movement, combat, pickup and discovery effects. Prototype subtle feedback after the touch baseline stabilises.

**Open.** The shared Simulator service previously stalled. Do not interrupt other owners. Physical iPhone and iPad acceptance, the signed release rehearsal and two independent final reviews remain open. No upload, release, device takeover or settings changes from this thread.

## Notes from Claude
