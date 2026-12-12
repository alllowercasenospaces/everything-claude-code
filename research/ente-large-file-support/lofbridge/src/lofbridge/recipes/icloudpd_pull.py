"""WP-Q1: pull the next date window of iCloud Photos with icloudpd. See docs/SPEC.md section 14 and tests/wp/test_icloudpd_pull.py."""
from __future__ import annotations

# The only icloudpd flags this recipe may pass. Anything with these substrings is refused, whatever its source.
ALLOWED_FLAGS = frozenset({"--directory", "--cookie-directory", "--username", "--skip-created-before",
                           "--skip-created-after", "--no-progress-bar"})
FORBIDDEN_SUBSTRINGS = ("delete", "password", "keep-icloud")


def build_argv(icloudpd: str, directory: str, cookie_dir: str, username: str, start: str, end: str) -> list[str]:
    """The exact icloudpd argument list for one window [start, end], dates as YYYY-MM-DD."""
    raise NotImplementedError("WP-Q1")


def main(argv=None) -> int:
    """Exit codes: 0 window pulled and state advanced; 2 usage or bad state; 5 icloudpd failed (state unchanged);
    10 nothing to pull yet."""
    raise NotImplementedError("WP-Q1")
