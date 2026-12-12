"""Tunable parameters with validation. This module is complete; do not change its public fields.

Units: "GB" in the owner's rules means 10**9 bytes. Ente's cap is 10 GiB = 10_737_418_240 bytes.
"""
from __future__ import annotations

from dataclasses import dataclass

ENTE_CAP_BYTES = 10 * 1024**3  # 10 GiB, Ente's per-file limit (informational and hard ceiling)


class ParamError(ValueError):
    """Raised when a parameter set is inconsistent."""


@dataclass(frozen=True)
class Params:
    # Cut policy (owner's rules). A source smaller than passthrough_below_bytes is uploaded whole.
    passthrough_below_bytes: int = 9_900_000_000  # 9.9 GB
    # From passthrough_below_bytes up to and including this size: two clips ("cut in half").
    halves_up_to_bytes: int = 19_800_000_000  # 19.8 GB
    # Above halves_up_to_bytes: greedy clips whose stored size is at most this target.
    chunk_target_bytes: int = 9_800_000_000  # 9.8 GB
    # Hard ceiling for any single clip's stored size, including its overlap tail.
    clip_max_bytes: int = 10_000_000_000  # 10.0 GB, 737 MB below Ente's cap
    # Seconds of content that consecutive clips share.
    overlap_seconds: float = 2.0
    # Ente's own cap, used only for the hard assertion in validate().
    ente_cap_bytes: int = ENTE_CAP_BYTES

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        if self.overlap_seconds < 0:
            raise ParamError("overlap_seconds must be >= 0")
        if not (0 < self.passthrough_below_bytes <= self.halves_up_to_bytes):
            raise ParamError("need 0 < passthrough_below_bytes <= halves_up_to_bytes")
        if not (0 < self.chunk_target_bytes <= self.clip_max_bytes):
            raise ParamError("need 0 < chunk_target_bytes <= clip_max_bytes")
        if self.clip_max_bytes >= self.ente_cap_bytes:
            raise ParamError("clip_max_bytes must stay below ente_cap_bytes")
        if self.passthrough_below_bytes > self.clip_max_bytes:
            raise ParamError("passthrough_below_bytes must not exceed clip_max_bytes")
