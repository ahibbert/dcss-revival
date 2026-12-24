import hashlib
import json
import tempfile
import unittest
import uuid
from pathlib import Path

import sys
import os
import plistlib
import subprocess
from unittest.mock import patch

module = Path(__file__).resolve().parents[1] / "fixtures"
sys.path.insert(0, str(module))
import dcss_fixture as fx


class FixtureSafetyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source = self.root / "seed"
        self.source.mkdir()
        (self.source / "saves").mkdir()
        (self.source / "saves" / "sentinel.cs").write_bytes(b"HARmless test sentinel\x00")
        (self.source / "unknown.fixture").write_bytes(b"opaque test bytes")
        self.files = {
            "saves/sentinel.cs": hashlib.sha256((self.source / "saves" / "sentinel.cs").read_bytes()).hexdigest(),
            "unknown.fixture": hashlib.sha256((self.source / "unknown.fixture").read_bytes()).hexdigest(),
        }
        self.manifest = self.root / "approved.json"
        self.write_manifest()

    def tearDown(self):
        self.tmp.cleanup()

    def write_manifest(self, **changes):
        data = {"schema": 1, "bundle_id": fx.ALLOWLISTED_BUNDLE,
                "run_id": str(uuid.uuid4()), "fixture_id": str(uuid.uuid4()), "files": self.files}
        data.update(changes)
        self.manifest.write_text(json.dumps(data), encoding="utf-8")

    def test_stage_and_verified_restore_are_three_distinct_trees(self):
        run = self.root / "run"
        fx.stage(self.manifest, self.source, run, fx.ALLOWLISTED_BUNDLE)
        self.assertTrue((run / "backup").is_dir())
        self.assertTrue((run / "working").is_dir())
        self.assertNotEqual((run / "backup" / "saves" / "sentinel.cs"), (run / "working" / "saves" / "sentinel.cs"))
        restored = self.root / "restored"
        fx.restore(run, restored, fx.ALLOWLISTED_BUNDLE)
        fx.verify_tree(restored, self.files)
        self.assertEqual((restored / "unknown.fixture").read_bytes(), b"opaque test bytes")

    def test_rejects_wrong_bundle_ids(self):
        with self.assertRaises(fx.FixtureError):
            fx.stage(self.manifest, self.source, self.root / "run", "com.pebblerocket.dcssrevival")
        self.write_manifest(bundle_id="com.pebblerocket.dcssrevival")
        with self.assertRaises(fx.FixtureError):
            fx.load_manifest(self.manifest)

    def test_rejects_missing_extra_and_mixed_entries(self):
        (self.source / "extra.save").write_bytes(b"canary")
        with self.assertRaisesRegex(fx.FixtureError, "extra"):
            fx.verify_tree(self.source, self.files)
        (self.source / "extra.save").unlink()
        (self.source / "unknown.fixture").unlink()
        with self.assertRaisesRegex(fx.FixtureError, "missing"):
            fx.verify_tree(self.source, self.files)

    def test_rejects_digest_mismatch_and_traversal(self):
        bad = dict(self.files)
        bad["unknown.fixture"] = "0" * 64
        with self.assertRaisesRegex(fx.FixtureError, "mismatch"):
            fx.verify_tree(self.source, bad)
        self.write_manifest(files={"../escape": "0" * 64})
        with self.assertRaisesRegex(fx.FixtureError, "unsafe"):
            fx.load_manifest(self.manifest)

    def test_rejects_symlink(self):
        outside = self.root / "outside"
        outside.write_bytes(b"outside")
        link = self.source / "linked"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation unavailable on this host")
        with self.assertRaises(fx.FixtureError):
            fx.verify_tree(self.source, self.files)

    def test_rejects_existing_restore_destination(self):
        run = self.root / "run"
        fx.stage(self.manifest, self.source, run, fx.ALLOWLISTED_BUNDLE)
        existing = self.root / "occupied"
        existing.mkdir()
        with self.assertRaisesRegex(fx.FixtureError, "overwriting"):
            fx.restore(run, existing, fx.ALLOWLISTED_BUNDLE)

    def test_refuses_existing_run_directory(self):
        run = self.root / "run"
        run.mkdir()
        with self.assertRaisesRegex(fx.FixtureError, "already exists"):
            fx.stage(self.manifest, self.source, run, fx.ALLOWLISTED_BUNDLE)

    def test_rejects_uuid_case_aliases_and_equal_ids(self):
        data = json.loads(self.manifest.read_text(encoding="utf-8"))
        first = self.root / "first-namespace"
        first.mkdir()
        fx.stage(self.manifest, self.source, first / "one", fx.ALLOWLISTED_BUNDLE)
        data["run_id"] = data["run_id"].upper()
        data["fixture_id"] = data["fixture_id"].upper()
        self.manifest.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(fx.FixtureError):
            fx.stage(self.manifest, self.source, first / "two", fx.ALLOWLISTED_BUNDLE)
        data["run_id"] = data["fixture_id"]
        self.manifest.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(fx.FixtureError):
            fx.load_manifest(self.manifest)

    def test_rejects_duplicate_json_members_at_any_level(self):
        raw = json.dumps(json.loads(self.manifest.read_text(encoding="utf-8")))
        self.manifest.write_text(raw.replace('"schema": 1', '"schema": 999, "schema": 1'), encoding="utf-8")
        with self.assertRaises(fx.FixtureError):
            fx.load_manifest(self.manifest)
        self.write_manifest()
        raw = self.manifest.read_text(encoding="utf-8").replace('"unknown.fixture":', '"unknown.fixture":')
        raw = raw.replace('"files": {', '"files": {"unknown.fixture": "' + self.files["unknown.fixture"] + '", ')
        self.manifest.write_text(raw, encoding="utf-8")
        with self.assertRaises(fx.FixtureError):
            fx.load_manifest(self.manifest)

    def test_rejects_windows_unsafe_and_case_colliding_paths(self):
        for name in ("C:/sentinel", "C:sentinel", "sentinel:stream", "NUL", "sentinel.", "CON.txt"):
            self.write_manifest(files={name: "0" * 64})
            with self.subTest(name=name), self.assertRaises(fx.FixtureError):
                fx.load_manifest(self.manifest)
        self.write_manifest(files={"Save/file": "0" * 64, "save/FILE": "1" * 64})
        with self.assertRaises(fx.FixtureError):
            fx.load_manifest(self.manifest)

    def test_rejects_linked_ancestors_for_manifest_and_source(self):
        linked = self.root / "alias"
        try:
            linked.symlink_to(self.root, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation unavailable on this host")
        with self.assertRaises(fx.FixtureError):
            fx.load_manifest(linked / self.manifest.name)
        with self.assertRaises(fx.FixtureError):
            fx.verify_tree(linked / self.source.name, self.files)

    def test_rejects_explicit_directory_traversal(self):
        with self.assertRaises(fx.FixtureError):
            fx.verify_tree(self.root / ".." / self.source.name, self.files)
        with self.assertRaises(fx.FixtureError):
            fx.stage(self.manifest, self.source, self.root / ".." / "outside", fx.ALLOWLISTED_BUNDLE)


class OfflineIsolationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="fixture-gate-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.run_id = str(uuid.uuid4())
        self.build = "a" * 40
        self.seed = self.root / "seeds" / self.run_id
        self.run = self.root / "runs" / self.run_id
        self.restored = self.root / "restores" / self.run_id
        for folder in (self.root / "seeds", self.root / "runs", self.root / "restores",
                       self.seed, self.seed / "files"):
            folder.mkdir(mode=0o700)
        self.source = self.seed / "files/sentinel"
        self.source.write_bytes(b"generated offline fixture")
        self.manifest = self.seed / "manifest.json"
        self.manifest.write_text(json.dumps(dict(
            schema=1, bundle_id=fx.ALLOWLISTED_BUNDLE, run_id=self.run_id,
            fixture_id=str(uuid.uuid4()), files={"sentinel": fx._hash(self.source)})))
        self.approval = fx._hash(self.manifest)

    def invoke(self, action, **overrides):
        args = dict(root=self.root, action=action, run_id=self.run_id, approved=self.approval,
                    build=self.build, executable="b" * 64, device=self.root.stat().st_dev)
        return fx.run_action(**dict(args, **overrides))

    def test_independent_restore(self):
        original = self.source.read_bytes()
        self.invoke("stage")
        (self.run / "working/sentinel").write_bytes(b"changed")
        self.source.unlink()
        self.manifest.unlink()
        command = """import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from dcss_fixture import run_action
root=Path(sys.argv[2])
run_action(root,'restore',sys.argv[3],sys.argv[4],sys.argv[5],'b'*64,root.stat().st_dev)
"""
        subprocess.run([sys.executable, "-B", "-c", command, str(module), str(self.root),
                        self.run_id, self.approval, self.build], check=True, timeout=10)
        self.assertEqual((self.restored / "sentinel").read_bytes(), original)
        self.assertTrue(self.invoke("verify")["verified"])
        (self.restored / "sentinel").write_bytes(b"damaged")
        with self.assertRaises(fx.FixtureError):
            self.invoke("verify")

    def test_start_requires_pristine_working_copy_and_rehearsed_restore(self):
        self.invoke("stage")
        with self.assertRaises((fx.FixtureError, OSError)):
            self.invoke("verify-start")
        self.invoke("restore")
        self.assertTrue(self.invoke("verify-start")["verified"])
        (self.run / "working/sentinel").write_bytes(b"not approved")
        self.assertTrue(self.invoke("verify")["verified"])
        with self.assertRaisesRegex(fx.FixtureError, "mismatch"):
            self.invoke("verify-start")

    def test_refuses_hardlinked_input(self):
        os.link(self.source, self.root / "alias")
        with self.assertRaisesRegex(fx.FixtureError, "shared"):
            self.invoke("stage")
        self.assertFalse(self.run.exists())

    def test_refuses_unapproved_or_different_run(self):
        with self.assertRaises(fx.FixtureError):
            self.invoke("stage", approved="f" * 64)
        with self.assertRaises(fx.FixtureError):
            self.invoke("stage", run_id="../unapproved")
        m = json.loads(self.manifest.read_text())
        m["run_id"] = str(uuid.uuid4())
        self.manifest.write_text(json.dumps(m))
        with self.assertRaisesRegex(fx.FixtureError, "another run"):
            self.invoke("stage", approved=fx._hash(self.manifest))
        self.assertFalse(self.run.exists())

    def test_refuses_broad_permissions_foreign_device_or_link(self):
        with self.assertRaises(fx.FixtureError):
            self.invoke("stage", device=-1)
        self.seed.chmod(0o755)
        with self.assertRaises(fx.FixtureError):
            self.invoke("stage")
        self.seed.chmod(0o700)
        real = self.root / "outside"
        self.seed.rename(real)
        self.seed.symlink_to(real, target_is_directory=True)
        with self.assertRaises(fx.FixtureError):
            self.invoke("stage")
        self.assertFalse(self.run.exists())

    def test_interrupted_stage_preserved_and_never_accepted(self):
        copy = fx._copy_tree
        def interrupt(source, destination, files):
            if destination.name == "working":
                raise OSError("simulated interruption")
            copy(source, destination, files)
        with patch.object(fx, "_copy_tree", interrupt), self.assertRaises(OSError):
            self.invoke("stage")
        self.assertTrue((self.run / "backup/sentinel").is_file())
        self.assertFalse((self.run / "staged.json").exists())
        with self.assertRaises(fx.FixtureError):
            self.invoke("restore")
        with self.assertRaises(fx.FixtureError):
            self.invoke("stage")
        self.assertFalse(self.restored.exists())

    def test_rejects_modified_missing_or_wrong_build_backup(self):
        self.invoke("stage")
        for mismatch in (dict(build="c"*40), dict(executable="d"*64)):
            with self.assertRaises(fx.FixtureError):
                self.invoke("restore", **mismatch)
        file = self.run / "backup/sentinel"
        file.write_bytes(b"wrong")
        with self.assertRaises(fx.FixtureError):
            self.invoke("restore")
        file.unlink()
        with self.assertRaises(fx.FixtureError):
            self.invoke("restore")
        self.assertFalse(self.restored.exists())

    def test_simulator_build_identity(self):
        receipts = self.root / "src/ios/evidence"
        receipts.mkdir(parents=True)
        app = self.root / "dist-sim/StoneSoupRevival.app"
        app.mkdir(parents=True)
        binary = app / "StoneSoupRevival"
        binary.write_bytes(b"synthetic executable")
        digest = fx._hash(binary)
        receipt = receipts / f"build-{self.build[:10]}.json"
        target = dict(id=fx.ALLOWLISTED_BUNDLE, sha256=digest)
        receipt.write_text(json.dumps(dict(head=self.build, targets=dict(iphonesimulator=target))))
        good = dict(CFBundleIdentifier=fx.ALLOWLISTED_BUNDLE, CFBundleExecutable=binary.name,
                    CFBundleSupportedPlatforms=["iPhoneSimulator"])
        for change in (dict(CFBundleIdentifier="com.pebblerocket.dcssrevival"),
                       dict(CFBundleExecutable="Other"), dict(CFBundleSupportedPlatforms=["iPhoneOS"]),
                       dict(CFBundleSupportedPlatforms=["iPhoneSimulator","iPhoneOS"])):
            (app / "Info.plist").write_bytes(plistlib.dumps(dict(good, **change)))
            with self.assertRaises(fx.FixtureError):
                fx.check_package(self.root, self.build)
        (app / "Info.plist").write_bytes(plistlib.dumps(good))
        self.assertEqual(fx.check_package(self.root, self.build),digest)
        binary.write_bytes(b"unapproved")
        with self.assertRaises(fx.FixtureError):
            fx.check_package(self.root, self.build)


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=1).run(
        unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    if not result.wasSuccessful() or result.skipped:
        raise SystemExit(1)
    print(f"PASS {result.testsRun} offline fixture, bundle identity and independent restore tests")
