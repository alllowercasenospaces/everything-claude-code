"""Data containers and the duck-typed index interface. This module is complete; do not change it."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Protocol, Sequence


class Policy(str, Enum):
    PASSTHROUGH = "passthrough"  # upload the source whole
    HALVES = "halves"  # two clips
    CHUNKS = "chunks"  # greedy clips of at most chunk_target_bytes


class MediaIndexLike(Protocol):
    """What the planner needs to know about a video. probe.MediaIndex implements it."""

    duration: float  # seconds; end of the last frame; > 0
    keyframes: Sequence[float]  # sorted presentation times of video random-access points
    total_bytes: int  # bytes of all selected streams' packets

    def cum_bytes(self, t: float) -> int:
        """Bytes of all selected streams' packets whose presentation time is < t. Monotonic."""
        ...


@dataclass(frozen=True)
class ClipSpec:
    index: int  # 1-based position in the set
    count: int  # number of clips in the set
    start: float  # stored start; always a keyframe time
    end: float  # stored end, exclusive; <= duration
    auth_start: float  # first second this clip is authoritative for (== start)
    auth_end: float  # end of its authoritative range (== next clip's start, or duration)
    est_bytes: int  # sum of packet bytes in [start, end)
    overlap_with_next: float  # end - next.start in seconds; 0.0 for the last clip


@dataclass(frozen=True)
class Plan:
    policy: Policy  # policy actually used
    policy_requested: Policy  # policy the source size called for
    source_bytes: int
    duration: float
    clips: tuple[ClipSpec, ...]

    def to_dict(self) -> dict:
        d = asdict(self)
        d["policy"] = self.policy.value
        d["policy_requested"] = self.policy_requested.value
        d["clips"] = [asdict(c) for c in self.clips]
        return d


# --- records used by the manifest, split and pipeline modules -------------------------------------
from dataclasses import field  # noqa: E402


@dataclass(frozen=True)
class SourceInfo:
    filename: str  # original file name, for example IMG_1234.MOV
    bytes: int
    sha256: str  # lowercase hex of the whole source file
    duration: float  # seconds
    creation_time: str | None  # ISO 8601 with Z or an offset, or None when unknown
    asset_id: str | None = None  # the source system's identifier (a Photos local identifier, for example)
    video: dict = field(default_factory=dict)  # codec facts recorded verbatim (codec, transfer, dolby_vision, ...)


@dataclass(frozen=True)
class ClipResult:
    spec: ClipSpec
    filename: str  # the clip's file name, from naming.clip_filename
    bytes: int  # actual size on disk
    sha256: str  # lowercase hex of the clip file
    first_pts: float | None = None  # presentation time of the first packet actually written
    creation_time: str | None = None  # from naming.clip_creation_time
    blake2b: str = ""  # base64 BLAKE2b-512 of the file: the hash Ente stores, used to confirm an upload


@dataclass(frozen=True)
class ToolInfo:
    name: str = "lofbridge"
    version: str = "0.1.0"
    ffmpeg: str | None = None  # the ffmpeg version string used
