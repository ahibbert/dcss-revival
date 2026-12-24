#!/usr/bin/env python3
"""Offline, fail-closed staging for explicitly manifested disposable fixtures."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import plistlib
import re
import subprocess
import shutil
import stat
import uuid
from pathlib import Path, PurePosixPath

ALLOWLISTED_BUNDLE = "com.pebblerocket.dcssrevival.uitests"
SCHEMA = 1


class FixtureError(ValueError):
    pass


def _regular(path: Path) -> None:
    _check_path(path)
    try:
        st = path.lstat()
    except OSError as e:
        raise FixtureError(f"cannot inspect {path}: {e}") from e
    if st.st_nlink != 1 or st.st_uid != os.getuid():
        raise FixtureError(f"refusing shared or foreign file: {path}")
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode) or _is_reparse(st):
        raise FixtureError(f"not a regular non-reparse file: {path}")


def _is_reparse(st: os.stat_result) -> bool:
    return bool(getattr(st, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def _check_path(path: Path) -> None:
    if ".." in path.parts:
        raise FixtureError(f"parent traversal in path: {path}")
    absolute = Path(os.path.abspath(path))
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        try:
            st = current.lstat()
        except FileNotFoundError:
            continue
        except OSError as e:
            raise FixtureError(f"cannot inspect path ancestor {current}: {e}") from e
        if stat.S_ISLNK(st.st_mode) or _is_reparse(st):
            raise FixtureError(f"linked or reparse path ancestor: {current}")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise FixtureError(f"duplicate JSON member: {key}")
        result[key] = value
    return result


def _uuid(value: object, label: str) -> str:
    if not isinstance(value, str):
        raise FixtureError(f"{label} must be a UUID")
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError) as e:
        raise FixtureError(f"{label} must be a UUID") from e
    if str(parsed) != value or parsed.version not in (4, 7):
        raise FixtureError(f"{label} must be a canonical UUIDv4 or UUIDv7")
    return str(parsed)


def load_manifest(path: Path) -> dict:
    _check_path(path)
    _regular(path)
    try:
        obj = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
    except (OSError, UnicodeError, json.JSONDecodeError) as e:
        raise FixtureError(f"invalid manifest: {e}") from e
    if not isinstance(obj, dict) or set(obj) != {"schema", "bundle_id", "run_id", "fixture_id", "files"}:
        raise FixtureError("manifest must contain exactly schema, bundle_id, run_id, fixture_id, files")
    if type(obj["schema"]) is not int or obj["schema"] != SCHEMA:
        raise FixtureError("unsupported manifest schema")
    if obj["bundle_id"] != ALLOWLISTED_BUNDLE:
        raise FixtureError("bundle identifier is not the allowlisted test bundle")
    obj["run_id"] = _uuid(obj["run_id"], "run_id")
    obj["fixture_id"] = _uuid(obj["fixture_id"], "fixture_id")
    if obj["run_id"] == obj["fixture_id"]:
        raise FixtureError("run_id and fixture_id must be distinct")
    files = obj["files"]
    if not isinstance(files, dict) or not files:
        raise FixtureError("files must be a nonempty path-to-SHA256 object")
    normalized = {}
    folded = set()
    for name, digest in files.items():
        if not isinstance(name, str):
            raise FixtureError("manifest paths must be strings")
        p = PurePosixPath(name)
        if (p.is_absolute() or not p.parts or any(part in ("", ".", "..") for part in p.parts)
                or "\\" in name or p.as_posix() != name):
            raise FixtureError(f"unsafe or noncanonical manifest path: {name!r}")
        for component in p.parts:
            stem = component.split(".", 1)[0].upper()
            reserved = stem in {"CON", "PRN", "AUX", "NUL"} or stem in {f"COM{i}" for i in range(1, 10)} or stem in {f"LPT{i}" for i in range(1, 10)}
            if (not component or component[-1] in ". " or reserved
                    or any(ord(c) < 32 or c in '<>:"|?*' for c in component)):
                raise FixtureError(f"nonportable Windows path component: {component!r}")
        key = name.casefold()
        if key in folded:
            raise FixtureError(f"case-colliding manifest path: {name!r}")
        folded.add(key)
        if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise FixtureError(f"invalid lowercase SHA256 for {name}")
        normalized[name] = digest
    folded_names = {n.casefold() for n in normalized}
    for name in folded_names:
        parts = name.split("/")
        if any("/".join(parts[:i]) in folded_names for i in range(1, len(parts))):
            raise FixtureError(f"manifest file/directory path collision: {name!r}")
    return {**obj, "files": normalized}


def _hash(path: Path) -> str:
    _regular(path)
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_tree(root: Path, files: dict[str, str]) -> None:
    _check_path(root)
    if not root.is_dir() or root.is_symlink() or _is_reparse(root.lstat()):
        raise FixtureError(f"tree root must be an existing ordinary directory: {root}")
    expected = set(files)
    actual_files: set[str] = set()
    # Walk without following links; every entry must be regular file or an implied ordinary directory.
    implied_dirs = set()
    for name in expected:
        parent = PurePosixPath(name).parent
        while str(parent) != ".":
            implied_dirs.add(str(parent))
            parent = parent.parent
    def fail_scan(error):
        raise FixtureError("incomplete fixture inventory") from error

    device = root.stat().st_dev
    if root.stat().st_uid != os.getuid():
        raise FixtureError("foreign fixture root")
    for base, dirs, names in os.walk(root, topdown=True, followlinks=False, onerror=fail_scan):
        base_path = Path(base)
        for d in list(dirs):
            p = base_path / d
            st = p.lstat()
            rel = p.relative_to(root).as_posix()
            if st.st_dev != device or st.st_uid != os.getuid():
                raise FixtureError("foreign or mounted fixture directory")
            if not stat.S_ISDIR(st.st_mode) or _is_reparse(st) or rel not in implied_dirs:
                raise FixtureError(f"unexpected, linked, or reparse directory: {rel}")
        for n in names:
            p = base_path / n
            rel = p.relative_to(root).as_posix()
            if rel not in expected:
                raise FixtureError(f"extra entry: {rel}")
            actual_files.add(rel)
            if _hash(p) != files[rel]:
                raise FixtureError(f"SHA256 mismatch: {rel}")
    missing = expected - actual_files
    if missing:
        raise FixtureError(f"missing entries: {', '.join(sorted(missing))}")


def _copy_tree(source: Path, destination: Path, files: dict[str, str]) -> None:
    destination.mkdir(mode=0o700)  # exclusive: no overwrite or existing path accepted
    for name in sorted(files):
        src = source / PurePosixPath(name)
        out = destination / PurePosixPath(name)
        out.parent.mkdir(parents=True, exist_ok=True)
        _regular(src)
        # exclusive create, no destination replacement
        with src.open("rb") as r, out.open("xb") as w:
            shutil.copyfileobj(r, w)
    verify_tree(destination, files)


def _fresh_parent(path: Path) -> None:
    _check_path(path)
    parent = path.parent
    if not parent.is_dir() or parent.is_symlink() or _is_reparse(parent.lstat()):
        raise FixtureError(f"destination parent must be an existing ordinary directory: {parent}")


def _disjoint(first: Path, second: Path) -> None:
    a, b = first.resolve(), second.resolve()
    if a == b or a in b.parents or b in a.parents:
        raise FixtureError("source and destination trees must be separate and non-overlapping")


def stage(manifest_path: Path, source: Path, run_dir: Path, bundle_id: str) -> None:
    if bundle_id != ALLOWLISTED_BUNDLE:
        raise FixtureError("refusing non-test bundle identifier")
    m = load_manifest(manifest_path)
    if m["bundle_id"] != bundle_id:
        raise FixtureError("manifest and supplied bundle identifiers differ")
    _check_path(source)
    _check_path(run_dir)
    verify_tree(source, m["files"])
    _fresh_parent(run_dir)
    _disjoint(source, run_dir)
    if run_dir.exists() or run_dir.is_symlink():
        raise FixtureError("run destination already exists; overwriting is forbidden")
    # Check only the caller-designated staging parent's direct run manifests, never fixture contents.
    if run_dir.parent.exists():
        for sibling in run_dir.parent.iterdir():
            st = sibling.lstat()
            if stat.S_ISLNK(st.st_mode) or _is_reparse(st):
                raise FixtureError(f"linked/reparse entry in staging namespace: {sibling}")
            prior = sibling / "manifest.json"
            if not prior.exists():
                continue
            old = load_manifest(prior)
            if old["run_id"] == m["run_id"] or old["fixture_id"] == m["fixture_id"]:
                raise FixtureError("run_id or fixture_id has already been staged in this namespace")
    run_dir.mkdir(mode=0o700)  # final component must be fresh; parents are caller-owned
    try:
        with (run_dir / "manifest.json").open("xb") as output:
            output.write(manifest_path.read_bytes())
        if load_manifest(run_dir / "manifest.json") != m:
            raise FixtureError("manifest changed during staging")
        _copy_tree(source, run_dir / "backup", m["files"])
        _copy_tree(source, run_dir / "working", m["files"])
        verify_tree(run_dir / "backup", m["files"])
        verify_tree(run_dir / "working", m["files"])
    except Exception:
        # Preserve partial evidence; never perform automatic cleanup or rollback.
        raise


def restore(run_dir: Path, restored: Path, bundle_id: str) -> None:
    _check_path(run_dir)
    _check_path(restored)
    if bundle_id != ALLOWLISTED_BUNDLE:
        raise FixtureError("refusing non-test bundle identifier")
    m = load_manifest(run_dir / "manifest.json")
    if m["bundle_id"] != bundle_id:
        raise FixtureError("manifest and supplied bundle identifiers differ")
    verify_tree(run_dir / "backup", m["files"])
    _fresh_parent(restored)
    _disjoint(run_dir, restored)
    if restored.exists() or restored.is_symlink():
        raise FixtureError("restore destination already exists; overwriting is forbidden")
    _copy_tree(run_dir / "backup", restored, m["files"])
    verify_tree(restored, m["files"])


# The command operates only on disposable offline data in this project.
# No container enumeration, simctl, emulator start or application launch.
VOLUME = Path("/Volumes/Mac-Development")
VOLUME_UUID = "177486B3-BD58-46E8-8732-74394525B9EE"
PROJECT = VOLUME / "MacMini/dcss-revival"


def check_volume() -> None:
    info = plistlib.loads(subprocess.check_output(
        ["/usr/sbin/diskutil", "info", "-plist", str(VOLUME)], timeout=10))
    if info.get("VolumeUUID") != VOLUME_UUID or info.get("MountPoint") != str(VOLUME):
        raise FixtureError("expected the approved development SSD")
    if Path(__file__).resolve().parents[3] != PROJECT:
        raise FixtureError("run from the canonical project")


def check_package(project: Path, build: str) -> str:
    if not re.fullmatch("[0-9a-f]{40}", build):
        raise FixtureError("expected full audited build commit")
    receipt = project / "src/ios/evidence" / f"build-{build[:10]}.json"
    app = project / "dist-sim/StoneSoupRevival.app"
    info = app / "Info.plist"
    _regular(receipt)
    _regular(info)
    audit = json.loads(receipt.read_bytes(), object_pairs_hook=_unique_object)
    target = audit["targets"]["iphonesimulator"]
    plist = plistlib.loads(info.read_bytes())
    if (audit["head"] != build or target["id"] != ALLOWLISTED_BUNDLE
            or plist.get("CFBundleIdentifier") != ALLOWLISTED_BUNDLE
            or plist.get("CFBundleExecutable") != "StoneSoupRevival"
            or plist.get("CFBundleSupportedPlatforms") != ["iPhoneSimulator"]):
        raise FixtureError("wrong build, platform or app identity")
    digest = _hash(app / "StoneSoupRevival")
    if digest != target["sha256"]:
        raise FixtureError("simulator executable changed")
    return digest


def _private(path: Path, device: int) -> None:
    _check_path(path)
    st = path.lstat()
    if (not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid()
            or st.st_mode & 0o077 or st.st_dev != device):
        raise FixtureError("expected an owner-only directory on the project volume")


def run_action(root: Path, action: str, run_id: str, approved: str,
               build: str, executable: str, device: int) -> dict:
    _uuid(run_id, "run_id")
    if action not in ("stage", "restore", "verify", "verify-start") or not re.fullmatch("[a-f0-9]{64}", approved):
        raise FixtureError("invalid operation or manifest digest")
    for folder in (root, root / "seeds", root / "runs", root / "restores"):
        _private(folder, device)
    seed = root / "seeds" / run_id
    run = root / "runs" / run_id
    restored = root / "restores" / run_id
    location = seed if action == "stage" else run
    _private(location, device)
    manifest = location / "manifest.json"
    if _hash(manifest) != approved:
        raise FixtureError("manifest differs from approval")
    m = load_manifest(manifest)
    if m["run_id"] != run_id:
        raise FixtureError("manifest belongs to another run")
    identity = dict(run_id=run_id, fixture_id=m["fixture_id"], manifest_sha256=approved,
                    build=build, executable_sha256=executable, bundle_id=ALLOWLISTED_BUNDLE,
                    file_count=len(m["files"]))
    ready = run / "staged.json"
    if action == "stage":
        _private(seed / "files", device)
        stage(manifest, seed / "files", run, ALLOWLISTED_BUNDLE)
        if _hash(run / "manifest.json") != approved:
            raise FixtureError("staged manifest changed")
        with ready.open("x", encoding="utf-8") as output:
            json.dump(identity, output, sort_keys=True)
    else:
        _regular(ready)
        if json.loads(ready.read_bytes(), object_pairs_hook=_unique_object) != identity:
            raise FixtureError("different build or incomplete stage")
        _private(run / "backup", device)
        if action == "restore":
            restore(run, restored, ALLOWLISTED_BUNDLE)
        _private(restored, device)
        verify_tree(run / "backup", m["files"])
        verify_tree(restored, m["files"])
        # A completed recovery check remains meaningful after play. Starting
        # a new exercise requires the working bytes to match as well.
        if action == "verify-start":
            _private(run / "working", device)
            verify_tree(run / "working", m["files"])
    return dict(identity, operation=action, verified=True, scope="offline disposable bytes only")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("stage", "restore", "verify", "verify-start"))
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--build", required=True)
    args = parser.parse_args()
    try:
        check_volume()
        executable = check_package(PROJECT, args.build)
        root = PROJECT / "proof/canonical-v1/disposable"
        result = run_action(root, args.operation, args.run_id, args.manifest_sha256,
                            args.build, executable, VOLUME.stat().st_dev)
    except (FixtureError, OSError, ValueError, KeyError, TypeError, plistlib.InvalidFileException,
            subprocess.SubprocessError) as error:
        parser.exit(2, f"fixture refused: {error}\n")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
