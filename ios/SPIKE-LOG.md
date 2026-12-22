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
