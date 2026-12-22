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
