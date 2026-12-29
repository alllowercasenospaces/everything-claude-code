"""List the videos in a Photos library that need lofbridge, as discover lines for the command source.

Reads `osxphotos query --json` output (from a file, stdin, or by running osxphotos) and prints one JSON object per
line: {"id", "filename", "size", "kind", "created_at", "meta"}. The query runs on the library database, so iCloud-only
originals are listed with their size before anything is downloaded.

This recipe only ever runs `osxphotos query`, which reads. It never runs export, add-to-album or delete options.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from ..config import parse_size

QUERY_FLAGS = ("--only-movies", "--min-size", "--json", "--library")  # the whole vocabulary this recipe may use


def build_query_argv(osxphotos: str, min_size: int, only_movies: bool, library: str | None) -> list[str]:
    argv = [osxphotos, "query"]
    if only_movies:
        argv.append("--only-movies")
    if min_size > 0:
        argv += ["--min-size", str(min_size)]
    argv.append("--json")
    if library:
        argv += ["--library", library]
    return argv


def _iso(value) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def map_items(items, *, min_size: int = 0, only_movies: bool = True, exclude: frozenset[str] = frozenset()):
    """Returns (lines, skipped): discover dicts oldest first, and how many entries were unusable."""
    out, skipped = [], 0
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict):
            skipped += 1
            continue
        uuid = it.get("uuid")
        name = it.get("original_filename") or it.get("filename")
        size = it.get("original_filesize")
        if not (isinstance(uuid, str) and uuid and isinstance(name, str) and name and isinstance(size, int) and size > 0):
            skipped += 1
            continue
        is_movie = bool(it.get("ismovie"))
        if (only_movies and not is_movie) or size < min_size or uuid in exclude:
            continue
        out.append({"id": uuid, "filename": name, "size": size, "kind": "video" if is_movie else "photo",
                    "created_at": _iso(it.get("date")),
                    "meta": {"uuid": uuid, "incloud": it.get("incloud"), "ismissing": it.get("ismissing")}})
    out.sort(key=lambda d: (d["created_at"] is None, d["created_at"] or "", d["id"]))  # unknown dates last
    return out, skipped


def read_exclude(path: str | None) -> frozenset[str]:
    if not path:
        return frozenset()
    lines = (ln.split("#", 1)[0].strip() for ln in Path(path).read_text().splitlines())
    return frozenset(ln for ln in lines if ln)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="osxphotos_discover", description=__doc__.split("\n")[0])
    ap.add_argument("--min-size", default="9.9GB", help="smallest original to list (default 9.9GB, the cut threshold)")
    ap.add_argument("--all-kinds", action="store_true", help="list photos too (default: movies only)")
    ap.add_argument("--exclude-file", help="UUIDs to skip, one per line; # starts a comment")
    ap.add_argument("--input", help="read this osxphotos JSON file ('-' for stdin) instead of running osxphotos")
    ap.add_argument("--osxphotos", default="osxphotos", help="the osxphotos executable")
    ap.add_argument("--library", help="Photos library path, passed to osxphotos query")
    a = ap.parse_args(argv)
    min_size, only_movies = parse_size(a.min_size), not a.all_kinds
    try:
        if a.input:
            text = sys.stdin.read() if a.input == "-" else Path(a.input).read_text()
        else:
            p = subprocess.run(build_query_argv(a.osxphotos, min_size, only_movies, a.library), capture_output=True, text=True)
            if p.returncode != 0:
                print(f"osxphotos query failed ({p.returncode}): {p.stderr.strip()[-300:]}", file=sys.stderr)
                return 5
            text = p.stdout
        items = json.loads(text)
    except FileNotFoundError:
        print(f"{a.osxphotos} is not installed or not on PATH", file=sys.stderr)
        return 3
    except (OSError, ValueError) as e:
        print(f"bad input: {e}", file=sys.stderr)
        return 2
    lines, skipped = map_items(items, min_size=min_size, only_movies=only_movies, exclude=read_exclude(a.exclude_file))
    for d in lines:
        print(json.dumps(d, sort_keys=True))
    if skipped:
        print(f"skipped {skipped} unusable entr{'y' if skipped == 1 else 'ies'}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
