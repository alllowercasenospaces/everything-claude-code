from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta, timezone


_TS = re.compile(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(\.\d+)?(Z|[+-]\d\d:?\d\d)")


def clip_filename(source_name: str, index: int, count: int, tag: str = "") -> str:
    """`IMG_0042.part03of07.MOV`, or the source name for one clip. A tag (see asset_tag) goes after the stem:
    `IMG_0042-1a2b3c4d.part03of07.MOV`, so the clips of one source still sort in playback order."""
    if not source_name or "/" in source_name or "\0" in source_name:
        raise ValueError("bad source name")
    if not (1 <= index <= count):
        raise ValueError("bad index")
    if tag and not re.fullmatch(r"[0-9a-f]+", tag):
        raise ValueError("bad tag")
    dot = source_name.rfind(".")
    stem, ext = (source_name, "") if dot <= 0 else (source_name[:dot], source_name[dot:])
    if tag:
        stem = f"{stem}-{tag}"
    if count == 1:
        return stem + ext
    w = max(2, len(str(count)))
    return f"{stem}.part{index:0{w}d}of{count:0{w}d}{ext}"


def asset_tag(asset_id: str) -> str:
    """Eight hex digits derived from the asset id: the same asset always gets the same tag."""
    return hashlib.sha256(asset_id.encode()).hexdigest()[:8]


def _parse(ts: str) -> datetime:
    m = _TS.fullmatch(ts.strip())
    if not m:
        raise ValueError("not ISO 8601")
    base, frac, off = m.groups()
    if off != "Z" and ":" not in off:  # QuickTime writes +0100; normalise to +01:00
        off = off[:3] + ":" + off[3:]
    return datetime.fromisoformat(base + (frac or "") + ("+00:00" if off == "Z" else off)).astimezone(timezone.utc)


def clip_creation_time(source_creation_time, start_seconds, index):
    if source_creation_time is None:
        return None
    dt = _parse(source_creation_time)
    if index > 1:
        dt = dt + timedelta(seconds=start_seconds)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


APPLE_CREATION_KEY = "com.apple.quicktime.creationdate"


def shift_timestamp(ts: str, seconds: float) -> str:
    """Add seconds to an ISO 8601 or QuickTime timestamp; keep its offset style (Z, +0100 or +01:00)."""
    m = _TS.fullmatch(ts.strip())
    if not m:
        raise ValueError(f"not a timestamp: {ts!r}")
    base, frac, off = m.groups()
    sign = 1 if off[0] != "-" else -1
    digits = off[1:].replace(":", "") if off != "Z" else "0000"
    tz = timezone(sign * timedelta(hours=int(digits[:2]), minutes=int(digits[2:])))
    dt = datetime.strptime(base, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=tz)
    if frac:
        dt += timedelta(microseconds=int(round(float("0" + frac) * 1_000_000)))
    dt += timedelta(seconds=seconds)
    text = dt.strftime("%Y-%m-%dT%H:%M:%S") + (f".{dt.microsecond // 1000:03d}" if (frac or dt.microsecond) else "")
    if off == "Z":
        return text + "Z"
    return text + (dt.strftime("%z") if ":" not in off else dt.strftime("%z")[:3] + ":" + dt.strftime("%z")[3:])


def clip_metadata(source_tags: dict, start_seconds: float, index: int) -> dict:
    """Metadata keys to set on a clip so its capture time is source time + clip start.

    ffmpeg strips the container creation_time on a stream-copy cut, so it is always set explicitly.
    The first clip keeps the source's own time (and the Apple key is simply copied); later clips get both
    keys shifted by their start offset, keeping the original UTC-offset style.
    """
    tags = {k.lower(): v for k, v in (source_tags or {}).items()}
    shift = 0.0 if index <= 1 or start_seconds <= 0 else start_seconds
    keys = ("creation_time",) if shift == 0 else ("creation_time", APPLE_CREATION_KEY)
    out = {}
    for key in keys:
        if tags.get(key):
            try:
                out[key] = shift_timestamp(tags[key], shift) if shift else tags[key]
            except ValueError:
                pass
    return out
