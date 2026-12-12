"""Export one original from the Photos library to a file, for the command source's fetch step.

Runs `osxphotos export` for a single UUID with PhotoKit and no download time limit, then moves the one exported media
file to DEST/FILENAME. It builds its argument list from a fixed allow-list, so no option that writes to the library
(add to album, delete, cleanup, post-commands) can reach osxphotos.

Exit codes: 0 done; 2 usage; 3 osxphotos missing or no file exported; 4 wrong size; 5 osxphotos failed.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

# Confirm each flag against `osxphotos export --help` on your Mac; `lofbridge doctor` checks them when it can.
ALLOWED_FLAGS = frozenset({"--uuid", "--use-photokit", "--download-missing", "--tmpdir"})


def build_export_argv(osxphotos: str, stage: Path, uuid: str, tmpdir: Path) -> list[str]:
    argv = [osxphotos, "export", str(stage), "--uuid", uuid, "--use-photokit", "--download-missing", "--tmpdir", str(tmpdir)]
    flags = {a for a in argv[3:] if a.startswith("--")}
    assert flags <= ALLOWED_FLAGS, f"refusing flags outside the allow-list: {sorted(flags - ALLOWED_FLAGS)}"
    return argv


def _media_files(stage: Path) -> list[Path]:
    return [p for p in stage.rglob("*") if p.is_file() and not p.name.startswith(".")]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="osxphotos_fetch", description=__doc__.split("\n")[0])
    ap.add_argument("--uuid", required=True)
    ap.add_argument("--filename", required=True, help="the name to give the file inside --dest")
    ap.add_argument("--dest", required=True)
    ap.add_argument("--size", type=int, help="expected size in bytes; a different size is an error")
    ap.add_argument("--osxphotos", default="osxphotos")
    ap.add_argument("--timeout", type=float, default=0, help="seconds; 0 means no limit (a 40 GB original takes about an hour)")
    a = ap.parse_args(argv)
    # Both values become path parts below, and the stage folders are removed with rmtree: accept plain names only.
    if not re.fullmatch(r"[A-Za-z0-9_-]+", a.uuid) or a.filename in (".", "..") or not a.filename \
            or "/" in a.filename or "\\" in a.filename:
        print("--uuid must be a plain identifier and --filename a bare file name", file=sys.stderr)
        return 2
    dest = Path(a.dest)
    dest.mkdir(parents=True, exist_ok=True)
    stage = dest / f".lofbridge-stage-{a.uuid}"
    tmpdir = dest / f".lofbridge-tmp-{a.uuid}"
    for d in (stage, tmpdir):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
    env = {**os.environ, "OSXPHOTOS_PHOTOKIT_TIMEOUT": "0"}  # the default 300 s is too short for a large original
    try:
        try:
            p = subprocess.run(build_export_argv(a.osxphotos, stage, a.uuid, tmpdir), capture_output=True, text=True, env=env,
                               timeout=a.timeout or None)
        except FileNotFoundError:
            print(f"{a.osxphotos} is not installed or not on PATH", file=sys.stderr)
            return 3
        except subprocess.TimeoutExpired:
            print(f"osxphotos did not finish within {a.timeout:.0f} s", file=sys.stderr)
            return 5
        if p.returncode != 0:
            print(f"osxphotos export failed ({p.returncode}): {(p.stderr or p.stdout).strip()[-300:]}", file=sys.stderr)
            return 5
        files = _media_files(stage)
        pick = next((f for f in files if f.name == a.filename), files[0] if len(files) == 1 else None)
        if pick is None:
            print(f"expected one exported file, found {len(files)}", file=sys.stderr)
            return 3
        if a.size is not None and pick.stat().st_size != a.size:
            print(f"exported {pick.stat().st_size} bytes, expected {a.size}", file=sys.stderr)
            return 4
        os.replace(pick, dest / a.filename)
        return 0
    finally:
        shutil.rmtree(stage, ignore_errors=True)
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
