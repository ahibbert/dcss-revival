# Offline disposable fixtures

This tool verifies generated test files on the Mac mini. It never looks up a device, opens an app container, launches a game or reads a player profile. Its current evidence covers inert sentinels. A manifest digest records the approved content but cannot establish the origin of the files. Only use a deliberately generated, separately reviewed disposable seed. Never use an installed game, an export of player data or an unreviewed save as the seed.

## Preparation

Work from the canonical Git root in a login shell, with a single writer. Use the development SSD's `../proof/canonical-v1/disposable/` directory. The helper checks its physical volume UUID, the audited simulator bundle identifier, platform and executable digest. It refuses the device app. The command takes no path arguments.

- Keep the root and its `seeds`, `runs` and `restores` directories owned by the current account with mode 0700.
- Choose separate fresh lowercase UUIDv4 values for the run and fixture. Put the seed under `seeds/<run-id>/files/`. Both the run directory and its files directory must have mode 0700. Do not create either output directory for this run.
- Put the approved manifest in `seeds/<run-id>/manifest.json`. It has exactly the fields in the manifest of the [synthetic rehearsal](../evidence/fixture-51d48a30e6.json). Include every relative path and its lowercase SHA-256 digest. Use only ordinary directories and individually owned files. Links, extra entries, missing entries, reused IDs and unapproved hashes are refused.
- Keep the independently approved digest of the exact manifest bytes outside the fixture. Set `BUILD` to the full audited source commit, `RUN` to the run UUID and `APPROVED` to that digest. Do not refresh the digest in response to a mismatch.

## Rehearsal

Run each command separately, retaining its JSON result. Stop on any error. Keep partial attempts as evidence and diagnose the failure before preparing a fresh run.

```sh
python3 -B ios/fixtures/dcss_fixture.py stage --run-id "$RUN" --build "$BUILD" --manifest-sha256 "$APPROVED"
python3 -B ios/fixtures/dcss_fixture.py restore --run-id "$RUN" --build "$BUILD" --manifest-sha256 "$APPROVED"
python3 -B ios/fixtures/dcss_fixture.py verify-start --run-id "$RUN" --build "$BUILD" --manifest-sha256 "$APPROVED"
```

Staging writes separate `backup` and `working` copies under `runs/<run-id>/`. A completed stage records its exact build identity. Restore reads from the backup into a fresh `restores/<run-id>/` tree. It does not need the seed or working copy. The start check verifies all three trees against the approved manifest. The separate `verify` operation compares only backup and restored data, so it remains usable after an exercise changes the working copy. No operation overwrites or removes a prior run.

These are same-volume copies. The test does not qualify disaster recovery, power-loss durability, concurrent writers, physical devices or a live save. Before any app exercise, separately establish a dedicated disposable simulator, its exact installed test identity and effective sandbox path. Verify the intended first-boot or allowlisted playable state. Abort on any mismatch. No offline receipt authorizes use of the player bundle.
