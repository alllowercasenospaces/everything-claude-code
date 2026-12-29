"""Confirm that Ente holds a clip: compare its name, hash and stored size with the album listing.

Exit codes (the contract of a confirm command): 0 confirmed; 1 not there yet; 2 a file with that name exists but
its hash or size differs (a human must look); anything else is an error. The listing comes from the Ente CLI
(`ente photos file list --album NAME --json`); how it authenticates is the CLI's business (see its automation docs).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import subprocess
import sys

DEFAULT_CMD = ["ente", "photos", "file", "list", "--album", "{album}", "--json"]


def stored_size(n: int) -> int:
    return n + 17 * -(-n // (4 * 1024 * 1024))


def blake2b_b64(path, chunk: int = 8 * 1024 * 1024) -> str:
    h = hashlib.blake2b(digest_size=64)
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return base64.b64encode(h.digest()).decode()


def listing_items(payload) -> list[dict]:
    """The CLI's JSON may be a bare list or an object wrapping one; accept both."""
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if isinstance(payload, dict):
        for v in payload.values():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return v
    return []


def judge(items: list[dict], *, name: str, hash_b64: str, size: int, name_field: str = "name",
          hash_field: str = "hash", size_field: str = "sizeBytes") -> tuple[int, str]:
    """(exit code, message). A matching name is confirmed only when hash and size also match."""
    named = [i for i in items if i.get(name_field) == name]
    if not named:
        return 1, f"{name} is not in the listing yet"
    for i in named:
        if i.get(hash_field) == hash_b64 and int(i.get(size_field) or -1) == size:
            return 0, f"{name} confirmed (id {i.get('id')})"
    got = named[0]
    return 2, (f"{name} is in Ente but differs: hash {got.get(hash_field)!r} vs expected {hash_b64!r}, "
               f"size {got.get(size_field)!r} vs expected {size}")


def fetch_listing(cmd: list[str], album: str, timeout: float = 300) -> list[dict]:
    argv = [a.replace("{album}", album) for a in cmd]
    p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(f"{argv[0]} exited {p.returncode}: {(p.stderr or '').strip()[-300:]}")
    return listing_items(json.loads(p.stdout))


class _Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse would exit 2, which the contract reserves for a mismatch
        self.print_usage(sys.stderr)
        self.exit(3, f"{self.prog}: error: {message}\n")


def main(argv=None) -> int:
    """Never answers 0, 1 or 2 by accident: anything that is not a judgement on the listing is exit 3."""
    try:
        return _main(argv)
    except Exception as e:  # for example a listing whose size field is not a number
        print(f"could not judge the listing: {type(e).__name__}: {e}", file=sys.stderr)
        return 3


def _main(argv=None) -> int:
    ap = _Parser(prog="lofbridge-confirm-ente", description=__doc__.split("\n")[0])
    ap.add_argument("--name", help="the clip's file name as Ente shows it (not needed with --print)")
    ap.add_argument("--hash", dest="hash_b64", help="expected base64 BLAKE2b-512 (or use --file)")
    ap.add_argument("--size", type=int, help="expected stored size in bytes (or use --file)")
    ap.add_argument("--file", help="a local file to take the hash and size from (slow for big files)")
    ap.add_argument("--album", help="the Ente album that holds the clip (not needed with --print)")
    ap.add_argument("--ente-cmd", nargs="+", default=DEFAULT_CMD, help="listing command; {album} is substituted")
    ap.add_argument("--print", action="store_true", help="print the expected hash and size for --file and exit")
    ap.add_argument("--listing-json", help="read the listing from this file instead of running the CLI (for tests)")
    a = ap.parse_args(argv)
    hash_b64, size = a.hash_b64, a.size
    if a.file:
        import os
        hash_b64, size = blake2b_b64(a.file), stored_size(os.path.getsize(a.file))
    if a.print:
        print(json.dumps({"hash": hash_b64, "stored_size": size}))
        return 0
    if not a.name or not a.album:
        print("need --name and --album (only --print works without them)", file=sys.stderr)
        return 3
    if not hash_b64 or size is None:
        print("need --hash and --size, or --file", file=sys.stderr)
        return 3
    try:
        items = listing_items(json.load(open(a.listing_json))) if a.listing_json else fetch_listing(a.ente_cmd, a.album)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as e:
        print(f"could not read the album listing: {e}", file=sys.stderr)
        return 3
    code, msg = judge(items, name=a.name, hash_b64=hash_b64, size=size)
    print(msg, file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    sys.exit(main())
