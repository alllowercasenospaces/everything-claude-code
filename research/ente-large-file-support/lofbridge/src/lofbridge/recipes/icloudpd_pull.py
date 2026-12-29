"""WP-Q1: pull the next date window of iCloud Photos with icloudpd. See docs/SPEC.md section 14 and its oracle
tests/test_icloudpd_pull.py.

    python3 -m lofbridge.recipes.icloudpd_pull --directory DIR --cookie-dir DIR --state-file FILE [--start YYYY-MM-DD]
        [--window-days 7] [--lag-days 2] [--max-seconds 18000] [--username NAME] [--icloudpd PROGRAM]
        [--today YYYY-MM-DD]

One run pulls the window [next_start, next_start + window_days), never closer to today than lag_days, then moves
next_start to the end of that window. The saved window moves only after icloudpd exits 0, so a failed pull is pulled
again. The recipe never passes a password or a delete option: icloudpd uses the session that a sign-in from Terminal
saved in the cookie folder. icloudpd runs without a terminal on its standard input, so an expired session ends the
pull with an error instead of a password prompt that nobody answers. A pull that runs longer than --max-seconds is
stopped here, by the process that started icloudpd: keep that limit below the source's prepare_timeout_s, because a
caller that times out first can only stop this recipe and would leave icloudpd running.

Built by hand and tested only against a stand-in icloudpd; it has not run against a real iCloud account. [U]

Exit codes: 0 window pulled and state advanced; 2 usage or bad state; 5 icloudpd failed (state unchanged);
10 nothing to pull yet.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

# The only icloudpd flags this recipe may pass. Anything with these substrings is refused, whatever its source.
ALLOWED_FLAGS = frozenset({"--directory", "--cookie-directory", "--username", "--skip-created-before",
                           "--skip-created-after", "--no-progress-bar"})
FORBIDDEN_SUBSTRINGS = ("delete", "password", "keep-icloud")

EXIT_OK, EXIT_USAGE, EXIT_PULL_FAILED, EXIT_NOTHING = 0, 2, 5, 10


def build_argv(icloudpd: str, directory: str, cookie_dir: str, username: str, start: str, end: str) -> list[str]:
    """The exact icloudpd argument list for one window [start, end], dates as YYYY-MM-DD."""
    argv = [icloudpd, "--directory", directory, "--cookie-directory", cookie_dir, "--username", username,
            "--skip-created-before", start, "--skip-created-after", end, "--no-progress-bar"]
    for f in argv[1::2]:
        if f not in ALLOWED_FLAGS or any(bad in f.lower() for bad in FORBIDDEN_SUBSTRINGS):
            raise ValueError(f"refused icloudpd flag {f!r}")
    for value in argv[2:-1:2]:  # a value that looks like an option could be read as one
        if not value or value.startswith("-"):
            raise ValueError(f"refused icloudpd value {value!r}")
    return argv


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="icloudpd_pull", description="Pull the next date window of iCloud Photos.")
    ap.add_argument("--directory", required=True, help="where icloudpd writes (the folder source's root)")
    ap.add_argument("--cookie-dir", required=True, help="icloudpd's session folder, from a sign-in in Terminal")
    ap.add_argument("--state-file", required=True, help="JSON file that remembers the next window")
    ap.add_argument("--icloudpd", default="icloudpd")
    ap.add_argument("--start", help="YYYY-MM-DD; only used while the state file does not exist")
    ap.add_argument("--window-days", type=int, default=7)
    ap.add_argument("--lag-days", type=int, default=2)
    ap.add_argument("--max-seconds", type=float, default=18000.0,
                    help="stop icloudpd after this long (default 5 hours; keep it below source.prepare_timeout_s)")
    ap.add_argument("--today", help="YYYY-MM-DD (default: today's local date)")
    ap.add_argument("--username", default=None, help="Apple ID (default: $ICLOUD_USERNAME)")
    return ap


def _usage(msg: str) -> int:
    print(f"icloudpd_pull: {msg}", file=sys.stderr)
    return EXIT_USAGE


def _home(path: str) -> Path:
    """`~` is expanded here too, for a caller that runs the recipe without a shell."""
    return Path(path).expanduser()


def main(argv=None) -> int:
    a = _parser().parse_args(argv)
    username = a.username or os.environ.get("ICLOUD_USERNAME", "")
    if not username:
        return _usage("no Apple ID: pass --username or set ICLOUD_USERNAME")
    if a.window_days < 1 or a.lag_days < 0:
        return _usage("--window-days must be at least 1 and --lag-days at least 0")
    if a.max_seconds <= 0:
        return _usage("--max-seconds must be above 0")
    state = _home(a.state_file)
    try:
        today = date.fromisoformat(a.today) if a.today else date.today()
        if state.exists():
            saved = json.loads(state.read_text())
            start = date.fromisoformat(saved["next_start"])
        elif a.start:
            start = date.fromisoformat(a.start)
        else:
            return _usage(f"{state} does not exist yet; pass --start YYYY-MM-DD for the first window")
    except (OSError, ValueError, KeyError, TypeError) as e:
        return _usage(f"bad state file or date: {e}")
    end = min(start + timedelta(days=a.window_days), today - timedelta(days=a.lag_days))
    if end <= start:
        print(f"icloudpd_pull: nothing to pull yet; the next window starts {start} and stays {a.lag_days} day(s) "
              "behind today")
        return EXIT_NOTHING
    directory, cookies = _home(a.directory), _home(a.cookie_dir)
    try:
        cmd = build_argv(a.icloudpd, str(directory), str(cookies), username, start.isoformat(), end.isoformat())
    except ValueError as e:
        return _usage(str(e))
    print(f"icloudpd_pull: pulling {start} to {end} into {directory}", flush=True)
    try:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, timeout=a.max_seconds)  # a timeout kills icloudpd itself
    except subprocess.TimeoutExpired:
        print(f"icloudpd_pull: icloudpd was stopped after {a.max_seconds:.0f} s; the window {start} to {end} is pulled "
              "again next time. Use a smaller --window-days if this repeats.", file=sys.stderr)
        return EXIT_PULL_FAILED
    except OSError as e:
        print(f"icloudpd_pull: cannot start {a.icloudpd}: {e}", file=sys.stderr)
        return EXIT_PULL_FAILED
    if p.returncode != 0:
        print(f"icloudpd_pull: icloudpd exited {p.returncode}; the window {start} to {end} is pulled again next time. "
              "If the session expired, sign in again from Terminal.", file=sys.stderr)
        return EXIT_PULL_FAILED
    state.parent.mkdir(parents=True, exist_ok=True)
    tmp = state.with_name(f".{state.name}.tmp")
    tmp.write_text(json.dumps({"next_start": end.isoformat(), "last_window": [start.isoformat(), end.isoformat()],
                               "pulled_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}))
    os.replace(tmp, state)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
