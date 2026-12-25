#!/usr/bin/env python3
"""Fail-closed offline fixture rehearsal and device-session gate plan.

The device phase is deliberately not invoked by this host harness. It requires
an approved manifest and a separately captured device identity/restore receipt.
"""
import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

TEST_BUNDLE = "com.pebblerocket.dcssrevival.uitests"


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def fail(message):
    raise SystemExit("restore-gate refused: " + message)


def load_manifest(path):
    data = json.loads(path.read_text())
    required = {"schema", "bundle_id", "files", "provenance", "character", "approved"}
    if set(data) != required or data["schema"] != 1:
        fail("manifest schema or fields differ")
    if data["bundle_id"] != TEST_BUNDLE or data["approved"] is not True:
        fail("manifest is not an approved uitests fixture")
    if not isinstance(data["files"], dict) or not data["files"]:
        fail("empty fixture inventory")
    return data


def verify_tree(root, files):
    for rel, expected in files.items():
        p = root / rel
        if not p.is_file() or p.is_symlink() or sha(p) != expected:
            fail(f"fixture hash mismatch: {rel}")


def offline(args):
    manifest = load_manifest(args.manifest)
    files = manifest["files"]
    fixture = args.manifest.parent / "files"
    verify_tree(fixture, files)
    run = args.run
    if run.exists():
        fail("run destination already exists")
    backup, working, restored = run / "backup", run / "working", run / "restored"
    for target in (backup, working):
        target.mkdir(parents=True, mode=0o700)
        for rel in files:
            dst = target / rel
            dst.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            shutil.copyfile(fixture / rel, dst)
    verify_tree(backup, files)
    verify_tree(working, files)
    rel = sorted(files)[0]
    with (working / rel).open("ab") as f:
        f.write(b"\nintentional rehearsal mutation\n")
    try:
        verify_tree(working, files)
    except SystemExit as e:
        refused = str(e)
        if "fixture hash mismatch" not in refused:
            raise
    else:
        fail("modified working copy was accepted")
    restored.mkdir(mode=0o700)
    for rel in files:
        dst = restored / rel
        dst.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        shutil.copyfile(backup / rel, dst)
    verify_tree(restored, files)
    evidence = {"schema": 1, "manifest": str(args.manifest), "bundle_id": TEST_BUNDLE,
                "files": files, "working_copy_refused": True,
                "restore_hashes_match": True, "scope": "offline host rehearsal only"}
    args.evidence.parent.mkdir(parents=True, exist_ok=True)
    args.evidence.write_text(json.dumps(evidence, indent=2) + "\n")
    print("PASS offline fixture mutation refusal, restore and SHA-256 equality")
    print("device phase remains gated until a matching restore proof is supplied")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("offline")
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "offline":
        offline(args)


if __name__ == "__main__":
    main()
