from __future__ import annotations

import re

SCHEMA = "lofbridge.clipset/1"
HEX = re.compile(r"[0-9a-f]{64}")


def build_manifest(source, plan, clips, tool, params, notes=()):
    out = {
        "schema": SCHEMA,
        "tool": {"name": tool.name, "version": tool.version, "ffmpeg": tool.ffmpeg},
        "source": {"filename": source.filename, "bytes": source.bytes, "sha256": source.sha256,
                   "duration_s": source.duration, "creation_time": source.creation_time,
                   "asset_id": source.asset_id, "video": dict(source.video)},
        "policy": plan.policy.value, "policy_requested": plan.policy_requested.value,
        "overlap_seconds": params.overlap_seconds,
        "limits": {"clip_max_bytes": params.clip_max_bytes, "ente_cap_bytes": params.ente_cap_bytes},
        "clips": [{"index": c.spec.index, "count": c.spec.count, "filename": c.filename, "bytes": c.bytes,
                   "sha256": c.sha256, "start_s": c.spec.start, "end_s": c.spec.end,
                   "auth_start_s": c.spec.auth_start, "auth_end_s": c.spec.auth_end,
                   "overlap_with_next_s": c.spec.overlap_with_next, "first_pts_s": c.first_pts,
                   "creation_time": c.creation_time} for c in clips],
    }
    if notes:
        out["notes"] = list(notes)  # what the cut did not carry over, in plain words
    return out


def validate_manifest(m):
    p = []
    if not isinstance(m, dict):
        return ["manifest is not an object"]
    if m.get("schema") != SCHEMA:
        p.append(f"schema must be {SCHEMA}")
    src = m.get("source")
    clips = m.get("clips")
    if not isinstance(src, dict):
        p.append("source is missing")
        src = {}
    if not isinstance(clips, list) or not clips:
        p.append("clips is missing or empty")
        return p
    for k in ("filename", "bytes", "sha256", "duration_s"):
        if k not in src:
            p.append(f"source.{k} is missing")
    if "sha256" in src and not (isinstance(src["sha256"], str) and HEX.fullmatch(src["sha256"])):
        p.append("source sha256 is not 64 lowercase hex characters")
    overlap = m.get("overlap_seconds")
    limit = (m.get("limits") or {}).get("clip_max_bytes")
    n = len(clips)
    names = set()
    prev = None
    req = ("index", "count", "filename", "bytes", "sha256", "start_s", "end_s", "auth_start_s", "auth_end_s",
           "overlap_with_next_s")
    for pos, c in enumerate(clips, 1):
        if not isinstance(c, dict):
            p.append(f"clip {pos} is not an object")
            continue
        miss = [k for k in req if k not in c]
        for k in miss:
            p.append(f"clip {pos}: {k} is missing" + (" (sha256)" if k == "sha256" else ""))
        if miss:
            continue
        if c["index"] != pos:
            p.append(f"clip {pos}: index is {c['index']}")
        if c["count"] != n:
            p.append(f"clip {pos}: count is {c['count']} but there are {n} clips")
        if not (isinstance(c["sha256"], str) and HEX.fullmatch(c["sha256"])):
            p.append(f"clip {pos}: sha256 is not 64 lowercase hex characters")
        fn = c["filename"]
        if not fn or "/" in fn or "\\" in fn or fn in names:
            p.append(f"clip {pos}: filename is empty, has a path separator, or repeats")
        names.add(fn)
        if not (isinstance(c["bytes"], int) and c["bytes"] > 0):
            p.append(f"clip {pos}: bytes must be positive")
        elif limit is not None and c["bytes"] > limit:
            p.append(f"clip {pos}: bytes {c['bytes']} exceed the clip limit {limit}")
        if abs(c["start_s"] - c["auth_start_s"]) > 1e-6:
            p.append(f"clip {pos}: start_s must equal auth_start_s")
        if prev is not None:
            if abs(c["auth_start_s"] - prev["auth_end_s"]) > 1e-6:
                p.append(f"clip {pos}: authoritative ranges do not tile (gap or overlap with clip {pos - 1})")
            want = prev["end_s"] - c["start_s"]
            if abs(prev["overlap_with_next_s"] - want) > 1e-6:
                p.append(f"clip {pos - 1}: overlap_with_next_s is {prev['overlap_with_next_s']}, expected {want}")
            dur = src.get("duration_s")
            if isinstance(overlap, (int, float)) and isinstance(dur, (int, float)):
                need = min(overlap, dur - c["start_s"])
                if want < need - 1e-6:
                    p.append(f"clip {pos - 1}: overlap {want} is below the requested {need}")
        prev = c
    last = clips[-1] if isinstance(clips[-1], dict) else {}
    dur = src.get("duration_s")
    if isinstance(dur, (int, float)) and "auth_end_s" in last and abs(last["auth_end_s"] - dur) > 0.01:
        p.append(f"coverage: last auth_end_s {last['auth_end_s']} differs from source duration {dur}")
    if m.get("policy") == "passthrough":
        c0 = clips[0] if isinstance(clips[0], dict) else {}
        if n != 1 or c0.get("sha256") != src.get("sha256") or c0.get("filename") != src.get("filename"):
            p.append("passthrough must be one clip identical to the source (same name and sha256)")
    return p
