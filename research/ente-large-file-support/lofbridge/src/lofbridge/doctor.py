"""WP-Q2: check the machine before a run. See docs/SPEC.md section 14 and tests/wp/test_doctor.py."""
from __future__ import annotations

import shutil
import subprocess
import sys
from dataclasses import dataclass

from .config import Config
from .disk import free_bytes

CHECK_NAMES = ("python", "ffmpeg", "ffprobe", "ffmpeg_selftest", "state_dir", "scratch_space", "source", "sink",
               "confirm_command", "macos_power")


@dataclass(frozen=True)
class Check:
    name: str
    status: str  # "pass", "warn" or "fail"
    detail: str


def run_checks(cfg: Config, *, run=subprocess.run, which=shutil.which, platform: str = sys.platform,
               free=free_bytes, python_version=tuple(sys.version_info[:3])) -> list[Check]:
    """One Check per name in CHECK_NAMES, in that order. Never raises; a check that cannot run reports `fail`."""
    raise NotImplementedError("WP-Q2")


def main(argv=None) -> int:
    """Print `PASS|WARN|FAIL name: detail` per check; exit 0 when nothing failed, else 1."""
    raise NotImplementedError("WP-Q2")
