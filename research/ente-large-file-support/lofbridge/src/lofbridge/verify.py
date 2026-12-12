"""Proof that a clip is what the plan promised. Every check returns a list of plain-language problems."""
from __future__ import annotations

from pathlib import Path

from .model import ClipSpec
from .probe import MediaIndex, hdr_signature, probe_index, signalling_losses


ANCHOR_PACKETS = 64  # how many packets at each end of the authoritative range must match the source exactly


def check_clip(src_index: MediaIndex, src_facts: dict, clip_path, spec: ClipSpec, *, clip_max_bytes: int,
               ente_cap_bytes: int, duration_tolerance_s: float = 0.5, audio_seam_tolerance_packets: int = 1,
               require_hdr_signature: bool = True, ffprobe: str = "ffprobe", run=None,
               on_signalling_loss: str = "warn", warnings: list[str] | None = None) -> list[str]:
    """Probe the clip and compare it with the source index. Empty list means the clip is good.

    Extra signalling that stream copy is known to drop (the Dolby Vision box, the ambient viewing box) goes to
    `warnings` when the caller supplies a list and on_signalling_loss is "warn"; otherwise it is a problem."""
    kw = {"ffprobe": ffprobe}
    if run is not None:
        kw["run"] = run
    problems: list[str] = []
    size = Path(clip_path).stat().st_size
    if size > clip_max_bytes:
        problems.append(f"clip is {size} bytes, over the clip limit {clip_max_bytes}")
    if size >= ente_cap_bytes:
        problems.append(f"clip is {size} bytes, at or over the Ente cap {ente_cap_bytes}")
    idx, facts = probe_index(clip_path, **kw)
    want = spec.end - spec.start
    if abs(facts["duration"] - want) > duration_tolerance_s:
        problems.append(f"clip lasts {facts['duration']:.3f} s, the plan asked for {want:.3f} s")
    first_key = idx.keyframes[0]
    # Clip time 0 must be the planned keyframe: the first video packet is the keyframe packet.
    if first_key > 0.25:
        problems.append(f"the clip does not start on its keyframe (first keyframe at {first_key:.3f} s)")
    shift = spec.start - first_key  # original time = clip time + shift
    lo, hi = spec.auth_start - shift, spec.auth_end - shift
    last = spec.auth_end >= src_index.duration - 1e-6
    hi_src = float("inf") if last else spec.auth_end
    v_src = src_index.count(src_index.video_stream, spec.auth_start, hi_src)
    v_clip = idx.count(idx.video_stream, lo, float("inf") if last else hi)
    if v_clip != v_src:
        problems.append(f"video packets in the authoritative range: clip has {v_clip}, source has {v_src}")
    # Counts cannot tell a window cut one GOP late from the right one; the packet sizes at both ends can.
    hi_clip = float("inf") if last else hi
    s_sizes = src_index.sizes(src_index.video_stream, spec.auth_start, hi_src)
    c_sizes = idx.sizes(idx.video_stream, lo, hi_clip)
    if s_sizes[:ANCHOR_PACKETS] != c_sizes[:ANCHOR_PACKETS]:
        problems.append("the first video packets of the clip are not the source's packets at the planned start")
    if s_sizes[-ANCHOR_PACKETS:] != c_sizes[-ANCHOR_PACKETS:]:
        problems.append("the last authoritative video packets of the clip are not the source's packets at the planned seam")
    for kind in ("audio", "subtitle"):
        s_counts = src_index.count_kind(kind, spec.auth_start, hi_src)
        c_counts = idx.count_kind(kind, lo, float("inf") if last else hi)
        if len(s_counts) != len(c_counts):
            problems.append(f"{kind} streams: clip has {len(c_counts)}, source has {len(s_counts)}")
            continue
        for (si, sn), (ci, cn) in zip(sorted(s_counts.items()), sorted(c_counts.items())):
            if abs(sn - cn) > audio_seam_tolerance_packets:
                problems.append(f"{kind} stream {si}: clip has {cn} packets in range, source has {sn}")
    if require_hdr_signature:
        if hdr_signature(facts) != hdr_signature(src_facts):
            problems.append("HDR or codec signalling differs from the source: "
                            f"{hdr_signature(src_facts)} -> {hdr_signature(facts)}")
        losses = signalling_losses(src_facts, facts)
        (warnings if warnings is not None and on_signalling_loss == "warn" else problems).extend(losses)
    return problems


def check_tiling(specs: list[ClipSpec], duration: float, overlap_seconds: float) -> list[str]:
    """The plan itself: authoritative ranges tile [first start, duration] and neighbours overlap enough."""
    problems = []
    for a, b in zip(specs, specs[1:]):
        if abs(a.auth_end - b.auth_start) > 1e-6:
            problems.append(f"clip {a.index} and {b.index} leave a gap or overlap in authoritative ranges")
        need = min(overlap_seconds, duration - b.start)
        if a.end - b.start < need - 1e-6:
            problems.append(f"clip {a.index} overlaps clip {b.index} by {a.end - b.start:.3f} s, below {need:.3f} s")
    if specs and abs(specs[-1].auth_end - duration) > 1e-6:
        problems.append("the last clip does not reach the end of the video")
    return problems
