"""Cut planning: which keyframes become seams, and how large each clip is.

Policy by source size (all sizes are bytes, GB = 10**9):
  size < passthrough_below_bytes          -> PASSTHROUGH  one clip, the source itself
  size <= halves_up_to_bytes              -> HALVES       two clips split near the byte midpoint
  size >  halves_up_to_bytes              -> CHUNKS       greedy clips of at most chunk_target_bytes
HALVES falls back to CHUNKS when no keyframe seam keeps both clips within clip_max_bytes.
Seams are always keyframes. Clip k stores [start_k, end_k) with end_k = min(D, start_k+1 + overlap);
its authoritative range [start_k, start_k+1) tiles the whole duration with no gap and no overlap.
"""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import replace

from .model import ClipSpec, MediaIndexLike, Plan, Policy
from .params import Params


class PlanError(RuntimeError):
    pass


def _validate(index):
    kfs = list(index.keyframes)
    if not kfs:
        raise ValueError("no keyframes")
    if index.duration <= 0:
        raise ValueError("duration must be > 0")
    if any(b <= a for a, b in zip(kfs, kfs[1:])):
        raise ValueError("keyframes must be strictly increasing")
    if kfs[0] > index.duration:
        raise ValueError("first keyframe after duration")
    return kfs


def _build(index, params, source_bytes, policy_used, policy_requested, starts):
    D = index.duration
    n = len(starts)
    clips = []
    for i, s in enumerate(starts):
        last = i == n - 1
        e = D if last else min(D, starts[i + 1] + params.overlap_seconds)
        auth_end = D if last else starts[i + 1]
        clips.append(ClipSpec(index=i + 1, count=n, start=s, end=e, auth_start=s, auth_end=auth_end,
                              est_bytes=index.cum_bytes(e) - index.cum_bytes(s),
                              overlap_with_next=0.0 if last else e - starts[i + 1]))
    return Plan(policy_used, policy_requested, source_bytes, D, tuple(clips))


def _chunks(index, kfs, params, source_bytes, requested, target):
    D = index.duration
    total = index.cum_bytes(D)
    starts = [kfs[0]]
    while True:
        s = starts[-1]
        if total - index.cum_bytes(s) <= target:
            break
        best = None
        for kf in kfs[bisect_right(kfs, s):]:
            if kf >= D:
                break
            e = min(D, kf + params.overlap_seconds)
            if index.cum_bytes(e) - index.cum_bytes(s) <= target:
                best = kf
            else:
                break
        if best is None:
            raise PlanError("one GOP plus the overlap exceeds the clip target")
        starts.append(best)
    return _build(index, params, source_bytes, Policy.CHUNKS, requested, starts)


def plan_cuts(index: MediaIndexLike, source_bytes: int, params: Params) -> Plan:
    kfs = _validate(index)
    D = index.duration
    if source_bytes < params.passthrough_below_bytes:
        requested = Policy.PASSTHROUGH
    elif source_bytes <= params.halves_up_to_bytes:
        requested = Policy.HALVES
    else:
        requested = Policy.CHUNKS
    if requested == Policy.PASSTHROUGH:
        return _build(index, params, source_bytes, Policy.PASSTHROUGH, requested, [kfs[0]])
    if requested == Policy.HALVES:
        total = index.cum_bytes(D)
        best = None
        for kf in kfs[1:]:
            if kf >= D:
                break
            e1 = min(D, kf + params.overlap_seconds)
            s1 = index.cum_bytes(e1) - index.cum_bytes(kfs[0])
            s2 = total - index.cum_bytes(kf)
            if s1 <= params.clip_max_bytes and s2 <= params.clip_max_bytes:
                d = abs(index.cum_bytes(kf) - total / 2)
                if best is None or d < best[0]:
                    best = (d, kf)
        if best is not None:
            return _build(index, params, source_bytes, Policy.HALVES, requested, [kfs[0], best[1]])
    return _chunks(index, kfs, params, source_bytes, requested, params.chunk_target_bytes)


def passthrough_plan(source_bytes: int, duration: float = 0.0) -> Plan:
    """The one-clip plan for a file that needs no cutting. Needs no probe: duration may be unknown (0.0)."""
    clip = ClipSpec(index=1, count=1, start=0.0, end=duration, auth_start=0.0, auth_end=duration,
                    est_bytes=source_bytes, overlap_with_next=0.0)
    return Plan(Policy.PASSTHROUGH, Policy.PASSTHROUGH, source_bytes, duration, (clip,))


def plan_from_dict(d: dict) -> Plan:
    """Inverse of Plan.to_dict(); the pipeline stores plans as JSON in the state database."""
    return Plan(policy=Policy(d["policy"]), policy_requested=Policy(d["policy_requested"]),
                source_bytes=d["source_bytes"], duration=d["duration"],
                clips=tuple(ClipSpec(**c) for c in d["clips"]))
