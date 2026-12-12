"""The two seams of the pipeline: where originals come from (Source) and where clips go (Sink)."""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Protocol


PULL_NOTHING = 10  # exit code of a prepare command that had nothing to pull (WP-Q1); not an error


class AdapterError(RuntimeError):
    """An adapter could not do its job; the pipeline marks the asset FAILED and retries later."""


class IntegrityError(AdapterError):
    """The destination holds a file under this name whose hash or size differs. A human must look: never retried."""


@dataclass(frozen=True)
class AssetRef:
    asset_id: str  # stable across runs
    filename: str  # original file name including the extension
    size_bytes: int
    kind: str = "video"  # "video" or "photo"
    created_at: str | None = None  # ISO 8601, when the source knows it
    meta: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Fetched:
    path: str
    owned: bool  # True: a scratch copy that release() may delete. False: the user's own file, never deleted.


@dataclass(frozen=True)
class ClipMeta:
    asset_id: str
    original_filename: str
    filename: str
    index: int
    count: int
    bytes: int
    sha256: str
    creation_time: str | None = None  # capture time of this clip (UTC), when known
    source_creation_time: str | None = None
    blake2b: str = ""  # base64 BLAKE2b-512 of the clip, the hash Ente records

    @property
    def stored_size(self) -> int:
        """Bytes Ente stores for this file: the plaintext plus 17 bytes of authentication per 4 MiB chunk."""
        return self.bytes + 17 * -(-self.bytes // (4 * 1024 * 1024))


class Source(Protocol):
    uses_scratch: bool  # True when fetch() copies the original into the scratch directory

    def prepare(self) -> str:
        """Optional hook that pulls the next batch (for example an icloudpd run for one date window). Returns "pulled",
        "nothing to pull" (the command exited 10) or "" when the source has no puller; raises AdapterError on failure.
        The pipeline calls it only when nothing local waits and free space is above the reserve (SPEC section 7)."""

    def discover(self) -> Iterable[AssetRef]: ...

    def fetch(self, ref: AssetRef, scratch: Path) -> Fetched: ...

    def release(self, ref: AssetRef, fetched: Fetched) -> None:
        """Called once every clip is confirmed. Free local space; never delete anything in the user's library."""


class Sink(Protocol):
    can_confirm: bool  # False when this sink has no way to prove Ente holds a file

    def upload(self, path: Path, clip: ClipMeta) -> str:
        """Hand the clip over. Returns an opaque reference (may be empty)."""

    def confirm(self, ref: str, clip: ClipMeta) -> bool:
        """True only when Ente verifiably holds the clip. False means not yet."""

    def withdraw(self, ref: str, clip: ClipMeta, *, keep: tuple[str, ...] = ()) -> None:
        """Optional. Called once the clip is CONFIRMED, never before: remove what upload() left behind (the copy in a
        watched folder). Must never touch a path in `keep` (the original and lofbridge's own clip file)."""


def run_command(template: list[str], values: dict, *, timeout: float | None = None, env: dict | None = None,
                cwd: str | None = None) -> subprocess.CompletedProcess:
    """Run an argument list (never a shell) after substituting {name} in each argument. An argument of the template that
    is `~` or starts with `~/` starts in the home folder: no shell runs, so lofbridge expands it here, for every command
    adapter. Substituted values are never expanded."""
    if not template or not isinstance(template, list):
        raise AdapterError("a command must be a non-empty list of arguments")
    try:
        argv = [_home(a).format_map(_Strict(values)) for a in template]
    except KeyError as e:
        raise AdapterError(f"command uses an unknown placeholder {e}") from e
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=env, cwd=cwd)
    except FileNotFoundError as e:
        raise AdapterError(f"{argv[0]} is not installed or not on PATH") from e
    except subprocess.TimeoutExpired as e:
        raise AdapterError(f"{argv[0]} timed out after {timeout} s") from e


def _home(arg: str) -> str:
    if isinstance(arg, str) and (arg == "~" or arg.startswith("~/")):
        home = os.path.expanduser("~").replace("{", "{{").replace("}", "}}")
        return home + arg[1:]
    return arg


class _Strict(dict):
    def __missing__(self, key):
        raise KeyError(key)
