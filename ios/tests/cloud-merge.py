#!/usr/bin/env python3
"""Build 23: host-test the iCloud save-directory merge engine.

Compiles crawl-ref/source/RevivalCloud.h into a small driver and runs
merge scenarios in isolated temp dirs: upload, download, identical,
divergent (conflict copies), placeholder deferral, unsafe entries,
and the DCSS cache-subdirectory skip (db/, des/ inside saves/).
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[2]
header = root / "crawl-ref/source/RevivalCloud.h"
assert header.exists(), header

DRIVER = r"""
#include "RevivalCloud.h"
#include <cstdio>
int main(int argc, char **argv) {
    if (argc != 3) return 2;
    revival_cloud::result r = revival_cloud::merge_save_directories(argv[1], argv[2]);
    std::printf("state=%d up=%u down=%u pending=%u detail=%s\n",
                static_cast<int>(r.state), r.uploaded, r.downloaded,
                static_cast<unsigned>(r.pending_downloads.size()),
                r.detail.c_str());
    for (const auto &p : r.pending_downloads) std::printf("pending_name=%s\n", p.c_str());
    return 0;
}
"""

# status: merged=0, pending_download=1, conflict=2, unsafe_entry=3,
#         scan_failed=4, copy_failed=5

def build_driver(work: Path) -> Path:
    src = work / "cloud_merge_driver.cc"
    src.write_text(DRIVER)
    exe = work / "cloud_merge_driver"
    subprocess.run(["clang++", "-std=c++17", "-I", str(header.parent),
                    str(src), "-o", str(exe)], check=True)
    return exe

def merge(exe: Path, local: Path, cloud: Path) -> dict:
    out = subprocess.run([str(exe), str(local), str(cloud)],
                         capture_output=True, text=True, check=True).stdout
    fields = {}
    for line in out.splitlines():
        if line.startswith("pending_name="):
            fields.setdefault("pending_names", []).append(line.split("=", 1)[1])
        else:
            for token in line.split(" ", 4):
                if "=" in token:
                    k, v = token.split("=", 1)
                    fields[k] = v
    return fields

def put(base: Path, name: str, data: bytes) -> None:
    (base / name).write_bytes(data)

def names(base: Path) -> list:
    return sorted(p.name for p in base.iterdir())

def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        exe = build_driver(work)

        def dirs(tag):
            local = work / (tag + "-local"); cloud = work / (tag + "-cloud")
            local.mkdir(); cloud.mkdir()
            return local, cloud

        # 1. Upload only.
        local, cloud = dirs("up")
        put(local, "Hero.cs", b"save-v1")
        r = merge(exe, local, cloud)
        assert r["state"] == "0" and r["up"] == "1" and r["down"] == "0", r
        assert (cloud / "Hero.cs").read_bytes() == b"save-v1"

        # 2. Download only.
        local, cloud = dirs("down")
        put(cloud, "Hero.cs", b"save-v2")
        r = merge(exe, local, cloud)
        assert r["state"] == "0" and r["up"] == "0" and r["down"] == "1", r
        assert (local / "Hero.cs").read_bytes() == b"save-v2"

        # 3. Identical bytes: no copies.
        local, cloud = dirs("same")
        put(local, "Hero.cs", b"same"); put(cloud, "Hero.cs", b"same")
        r = merge(exe, local, cloud)
        assert r["state"] == "0" and r["up"] == "0" and r["down"] == "0", r

        # 4. Divergent: conflict state, both versions preserved as
        #    conflict copies on the opposite side.
        local, cloud = dirs("div")
        put(local, "Hero.cs", b"local-bytes"); put(cloud, "Hero.cs", b"cloud-bytes")
        r = merge(exe, local, cloud)
        assert r["state"] == "2", r
        local_names = names(local); cloud_names = names(cloud)
        assert any("iCloud conflict" in n and n.endswith(".cs") for n in local_names), local_names
        assert any("iCloud conflict" in n and n.endswith(".cs") for n in cloud_names), cloud_names
        kept_local = [n for n in local_names if "iCloud conflict" in n][0]
        kept_cloud = [n for n in cloud_names if "iCloud conflict" in n][0]
        assert (local / kept_local).read_bytes() == b"cloud-bytes"
        assert (cloud / kept_cloud).read_bytes() == b"local-bytes"
        # Originals untouched.
        assert (local / "Hero.cs").read_bytes() == b"local-bytes"
        assert (cloud / "Hero.cs").read_bytes() == b"cloud-bytes"

        # 5. Placeholder in cloud defers the whole merge.
        local, cloud = dirs("ph")
        put(cloud, ".Hero.cs.icloud", b"placeholder")
        r = merge(exe, local, cloud)
        assert r["state"] == "1" and r.get("pending_names") == ["Hero.cs"], r
        assert names(local) == []

        # 6. Symlink in local is an unsafe entry.
        local, cloud = dirs("unsafe")
        put(local, "real.cs", b"x")
        os.symlink("real.cs", local / "link.cs")
        r = merge(exe, local, cloud)
        assert r["state"] == "3", r

        # 7. Dotfile in local is an unsafe entry.
        local, cloud = dirs("dot")
        put(local, ".hidden", b"x")
        r = merge(exe, local, cloud)
        assert r["state"] == "3", r

        # 8. DCSS cache subdirectories (des/, db/) are skipped, not
        #    synced and not fatal; top-level files still merge.
        local, cloud = dirs("dirs")
        (local / "des").mkdir(); put(local / "des", "cache.lk", b"cache")
        (local / "db").mkdir()
        put(local, "Hero.cs", b"save-v1")
        r = merge(exe, local, cloud)
        assert r["state"] == "0" and r["up"] == "1", r
        assert names(cloud) == ["Hero.cs"], names(cloud)

    print("cloud-merge: all scenarios passed")
    return 0

if __name__ == "__main__":
    sys.exit(main())
