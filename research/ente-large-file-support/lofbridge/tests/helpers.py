"""Test helpers: a synthetic index that satisfies model.MediaIndexLike."""
from __future__ import annotations

from bisect import bisect_left

from lofbridge.params import Params

# 1 "GB" of the owner's rules becomes 10_000 bytes here, so tests run in microseconds.
SCALED = Params(
    passthrough_below_bytes=99_000,
    halves_up_to_bytes=198_000,
    chunk_target_bytes=98_000,
    clip_max_bytes=100_000,
    overlap_seconds=2.0,
    ente_cap_bytes=107_374,
)


class FakeIndex:
    """packets: iterable of (pts_seconds, size_bytes, is_key). Sorted by pts on construction."""

    def __init__(self, packets, duration: float):
        pk = sorted(packets)
        self.duration = float(duration)
        self.keyframes = [p[0] for p in pk if p[2]]
        self._pts = [p[0] for p in pk]
        self._cum = [0]
        for p in pk:
            self._cum.append(self._cum[-1] + p[1])
        self.total_bytes = self._cum[-1]

    def cum_bytes(self, t: float) -> int:
        return self._cum[bisect_left(self._pts, t)]


def make_index(total_bytes: int, duration: float, gop_s: float = 1.0, fps: int = 10,
               key_weight: float = 1.0, all_intra: bool = False) -> FakeIndex:
    """Constant-rate stream whose packet sizes sum exactly to total_bytes."""
    n = int(round(duration * fps))
    gop_frames = max(1, int(round(gop_s * fps)))
    is_key = [True if all_intra else (i % gop_frames == 0) for i in range(n)]
    weights = [key_weight if k else 1.0 for k in is_key]
    wsum = sum(weights)
    sizes = [int(total_bytes * w / wsum) for w in weights]
    sizes[0] += total_bytes - sum(sizes)  # exact total
    return FakeIndex([(i / fps, sizes[i], is_key[i]) for i in range(n)], n / fps)
