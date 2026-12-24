#!/usr/bin/env python3
"""Build vendored iOS-configured Lua and run the foreground save probe."""
from pathlib import Path
import os
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
game = root / "crawl-ref/source"
lua_src = game / "contrib/lua/src"
probe = Path(__file__).with_name("foreground-lua.cc")
tmpdir = Path(os.environ.get("TMPDIR", "")).resolve()
external = Path("/Volumes/Mac-Development").resolve()
if not tmpdir.is_dir() or not tmpdir.is_relative_to(external) or not os.access(tmpdir, os.W_OK):
    raise SystemExit(f"TMPDIR must be writable on the external development volume: {tmpdir}")

sources = sorted(p for p in lua_src.glob("*.c")
                 if p.stem not in {"lua", "luac", "print"})
if not sources:
    raise SystemExit(f"No vendored Lua sources found in {lua_src}")
if not probe.is_file():
    raise SystemExit(f"Required sibling host probe is missing: {probe}")

with tempfile.TemporaryDirectory(prefix="foreground-lua-", dir=tmpdir) as scratch:
    scratch = Path(scratch)
    objects = []
    for source in sources:
        obj = scratch / f"{source.stem}.o"
        subprocess.run(["clang", "-std=c11", "-DLUA_USE_IOS", "-I", str(lua_src),
                        "-c", str(source), "-o", str(obj)], check=True)
        objects.append(obj)
    exe = scratch / "foreground-lua"
    subprocess.run(["clang++", "-std=c++14", "-I", str(lua_src), str(probe),
                    *(str(obj) for obj in objects), "-lm", "-o", str(exe)], check=True)
    # Preserve the probe's stdout/stderr and exit status without fallback.
    subprocess.run([str(exe)], cwd=game, timeout=15, check=True)
