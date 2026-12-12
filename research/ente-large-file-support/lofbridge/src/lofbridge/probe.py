"""Packet-level media index and codec facts, read with ffprobe.

`probe_index` lists every packet of every stream once (this reads the whole file, so budget a few
minutes for a 50 GB source). `probe_facts` reads only the header and is fast.
"""
from __future__ import annotations

import json
import subprocess
from array import array
from bisect import bisect_left
from typing import Callable, Iterable

Runner = Callable[..., "subprocess.CompletedProcess[str]"]


class ProbeError(RuntimeError):
    """ffprobe failed, or the file has nothing the planner can cut."""


class MediaIndex:
    """Implements model.MediaIndexLike over a packet list.

    packets: iterable of (stream_index, codec_type, time_seconds, size_bytes, is_key).
    The first video stream that is not cover art supplies the keyframes. packet_overhead adds a fixed
    number of bytes per packet so that estimates track the size of the muxed file (a MOV index costs
    about 18 bytes per packet).
    """

    def __init__(self, packets: Iterable[tuple[int, str, float, int, bool]], duration: float,
                 video_stream: int | None = None, packet_overhead: int = 0) -> None:
        rows = sorted(packets, key=lambda p: (p[2], p[0]))
        kinds = {p[0]: p[1] for p in rows}
        if video_stream is None:
            video_stream = next((i for i, k in sorted(kinds.items()) if k == "video"), None)
        if video_stream is None:
            raise ProbeError("the file has no video stream")
        self.video_stream = video_stream
        self.stream_kinds = dict(sorted(kinds.items()))
        self._times = array("d")
        self._cum = array("q", [0])
        self._by_stream: dict[int, array] = {i: array("d") for i in kinds}
        self._sizes: dict[int, array] = {i: array("q") for i in kinds}
        keys: list[float] = []
        for stream, _kind, t, size, key in rows:
            self._times.append(t)
            self._cum.append(self._cum[-1] + size + packet_overhead)
            self._by_stream[stream].append(t)
            self._sizes[stream].append(size)
            if key and stream == video_stream and (not keys or t > keys[-1]):
                keys.append(t)
        if not keys:
            raise ProbeError("the video stream has no keyframes")
        self.keyframes = keys
        self.total_bytes = self._cum[-1]
        self.packet_count = len(rows)
        last = rows[-1][2] if rows else 0.0
        self.duration = max(float(duration), keys[-1] + 1e-6, 0.0 if not rows else last + 1e-6)

    def cum_bytes(self, t: float) -> int:
        """Bytes of all packets with presentation time < t. Packets before the first keyframe belong to clip 1."""
        if t <= self.keyframes[0]:
            return 0
        return self._cum[bisect_left(self._times, t)]

    def count(self, stream: int, lo: float, hi: float) -> int:
        """Packets of one stream with lo <= time < hi."""
        a = self._by_stream.get(stream)
        return 0 if a is None else bisect_left(a, hi) - bisect_left(a, lo)

    def sizes(self, stream: int, lo: float, hi: float) -> list[int]:
        """Packet sizes of one stream with lo <= time < hi, in presentation order."""
        a = self._by_stream.get(stream)
        if a is None:
            return []
        return list(self._sizes[stream][bisect_left(a, lo):bisect_left(a, hi)])

    def count_kind(self, kind: str, lo: float, hi: float) -> dict[int, int]:
        return {i: self.count(i, lo, hi) for i, k in self.stream_kinds.items() if k == kind}


def _run(cmd: list[str], run: Runner) -> str:
    try:
        p = run(cmd, capture_output=True, text=True)
    except FileNotFoundError as e:
        raise ProbeError(f"{cmd[0]} is not installed or not on PATH") from e
    if p.returncode != 0:
        raise ProbeError(f"{cmd[0]} failed: {(p.stderr or '').strip()[:400]}")
    return p.stdout


def probe_facts(path, *, ffprobe: str = "ffprobe", run: Runner = subprocess.run) -> dict:
    """Header-only facts: container, duration, per-stream codec and HDR signalling."""
    out = _run([ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)], run)
    try:
        j = json.loads(out)
    except json.JSONDecodeError as e:
        raise ProbeError("ffprobe returned invalid JSON") from e
    fmt = j.get("format", {})
    streams = []
    for s in j.get("streams", []):
        item = {k: s.get(k) for k in (
            "index", "codec_type", "codec_name", "codec_tag_string", "profile", "pix_fmt", "width", "height",
            "color_range", "color_space", "color_transfer", "color_primaries", "avg_frame_rate", "time_base",
            "sample_rate", "channels")}
        item["attached_pic"] = bool((s.get("disposition") or {}).get("attached_pic"))
        item["side_data"] = sorted(sd.get("side_data_type", "?") for sd in s.get("side_data_list", []) or [])
        matrix = next((sd for sd in s.get("side_data_list", []) or [] if sd.get("side_data_type") == "Display Matrix"), None)
        if matrix and matrix.get("rotation") is not None:
            item["rotation"] = matrix["rotation"]  # a lost or changed rotation turns a portrait video sideways
        dovi = next((sd for sd in s.get("side_data_list", []) or [] if "DOVI" in sd.get("side_data_type", "")), None)
        if dovi:
            item["dovi"] = {k: dovi.get(k) for k in ("dv_profile", "dv_level", "rpu_present_flag",
                                                      "bl_present_flag", "dv_bl_signal_compatibility_id")}
        streams.append(item)
    tags = {k.lower(): v for k, v in (fmt.get("tags") or {}).items()}
    return {
        "format_name": fmt.get("format_name"),
        "duration": float(fmt["duration"]) if fmt.get("duration") not in (None, "N/A") else None,
        "size": int(fmt["size"]) if fmt.get("size") else None,
        "creation_time": tags.get("com.apple.quicktime.creationdate") or tags.get("creation_time"),
        "tags": tags,
        "streams": streams,
    }


# Side data that must come through a cut unchanged. Anything else that goes missing is reported, not blocked, because
# ffmpeg's stream copy is known to drop some of it (the Dolby Vision box; the ambient viewing box before ffmpeg 7).
CORE_SIDE_DATA = frozenset({"Display Matrix", "Mastering display metadata", "Content light level metadata"})
_DOVI = "DOVI configuration record"
_HINTS = {
    _DOVI: "ffmpeg's stream copy never writes the Dolby Vision box into a MOV file, so the clip plays as plain HDR",
    "Ambient viewing environment": "ffmpeg older than 7.0 drops this box, and Apple devices may then show the video too bright",
}


def _video_streams(facts: dict) -> list[dict]:
    return [s for s in facts["streams"] if s["codec_type"] == "video" and not s["attached_pic"]]


def hdr_signature(facts: dict) -> list[dict]:
    """What must survive a cut unchanged for the picture to stay HDR and upright: one dict per video stream."""
    keys = ("codec_name", "codec_tag_string", "profile", "pix_fmt", "color_range", "color_space",
            "color_transfer", "color_primaries", "rotation")
    out = []
    for s in _video_streams(facts):
        item = {k: s.get(k) for k in keys}
        item["side_data"] = sorted(t for t in s.get("side_data") or [] if t in CORE_SIDE_DATA)
        out.append(item)
    return out


def signalling_extras(facts: dict) -> list[dict]:
    """The side data a stream copy may drop, per video stream: other side-data types and the Dolby Vision record."""
    return [{"side_data": sorted(t for t in s.get("side_data") or [] if t not in CORE_SIDE_DATA), "dovi": s.get("dovi")}
            for s in _video_streams(facts)]


def _dovi_text(d: dict | None) -> str:
    d = d or {}
    return (f"profile {d.get('dv_profile')}, level {d.get('dv_level')}, "
            f"compatibility id {d.get('dv_bl_signal_compatibility_id')}")


def signalling_losses(src_facts: dict, clip_facts: dict) -> list[str]:
    """Plain-language list of extra signalling that the source had and the clip lacks."""
    losses = []
    for n, (s, c) in enumerate(zip(signalling_extras(src_facts), signalling_extras(clip_facts))):
        label = f"video stream {n}: " if n else ""
        for t in sorted(set(s["side_data"]) - set(c["side_data"])):
            extra = f" ({_dovi_text(s['dovi'])})" if t == _DOVI else ""
            losses.append(f"{label}the clip lost '{t}'{extra}; {_HINTS.get(t, 'the cut did not carry it over')}")
        if s["dovi"] and c["dovi"] and s["dovi"] != c["dovi"]:
            losses.append(f"{label}the Dolby Vision record changed from {_dovi_text(s['dovi'])} to {_dovi_text(c['dovi'])}")
    if len(_video_streams(src_facts)) != len(_video_streams(clip_facts)):
        losses.append("the clip has a different number of video streams than the source")
    return losses


def stream_notes(facts: dict, *, copies_data_tracks: bool = False) -> list[str]:
    """What a stream copy will not carry, or may not carry, for this file. Notes inform; they never block."""
    notes = []
    video = _video_streams(facts)
    if len(video) > 1:
        notes.append(f"{len(video)} video streams: all are copied and only the first is compared in detail")
    dovi = next((s["dovi"] for s in video if s.get("dovi")), None)
    if dovi:
        notes.append(f"Dolby Vision ({_dovi_text(dovi)}): the picture data and its per-frame metadata stay in the "
                     f"clips, but {_HINTS[_DOVI]}")
    if any("3D" in t or "Stereo" in t for s in video for t in s.get("side_data") or []):
        notes.append("stereoscopic or spatial video: check one clip to be sure that both views survive the cut")
    data = [s for s in facts["streams"] if s["codec_type"] not in ("video", "audio", "subtitle")]
    if data:
        names = ", ".join(sorted({str(s.get("codec_tag_string") or s.get("codec_name")) for s in data}))
        notes.append(f"{len(data)} data track(s) ({names}) " + (
            "are copied when ffmpeg can write them" if copies_data_tracks else
            "are not copied (ffmpeg cannot write Apple's timed-metadata tracks correctly)"))
    for s in facts["streams"]:
        if s["codec_type"] == "audio" and (s.get("codec_name") in (None, "none", "unknown")):
            notes.append(f"audio stream {s['index']} uses a codec that ffmpeg does not know; the cut may fail")
    return notes


def facts_summary(facts: dict) -> dict:
    """The codec facts the manifest records verbatim."""
    sig = hdr_signature(facts)
    extras = signalling_extras(facts)
    return {"container": facts.get("format_name"), "video": sig[0] if sig else None,
            "dolby_vision": extras[0]["dovi"] if extras else None,
            "other_side_data": extras[0]["side_data"] if extras else [],
            "audio": [s["codec_name"] for s in facts["streams"] if s["codec_type"] == "audio"]}


def parse_packet_lines(text: str, kinds: dict[int, str]) -> list[tuple[int, str, float, int, bool]]:
    """Parse `ffprobe -of compact -show_entries packet=stream_index,pts_time,dts_time,size,flags` output."""
    rows = []
    for line in text.splitlines():
        if not line.startswith("packet|"):
            continue
        f = dict(item.split("=", 1) for item in line.split("|")[1:] if "=" in item)
        try:
            stream = int(f["stream_index"])
            t = float(f["pts_time"]) if f.get("pts_time", "N/A") != "N/A" else float(f["dts_time"])
            rows.append((stream, kinds.get(stream, "data"), t, int(f["size"]), "K" in f.get("flags", "")))
        except (KeyError, ValueError):
            continue  # a packet with no usable time or size cannot be placed; the counts below stay honest
    return rows


def probe_index(path, *, facts: dict | None = None, ffprobe: str = "ffprobe", run: Runner = subprocess.run,
                packet_overhead: int = 0) -> tuple[MediaIndex, dict]:
    """Probe a file once for facts and once for packets. Returns (index, facts)."""
    facts = facts or probe_facts(path, ffprobe=ffprobe, run=run)
    kinds = {s["index"]: s["codec_type"] for s in facts["streams"]}
    cover = {s["index"] for s in facts["streams"] if s["attached_pic"]}
    text = _run([ffprobe, "-v", "error", "-show_entries", "packet=stream_index,pts_time,dts_time,size,flags",
                 "-of", "compact", str(path)], run)
    rows = [r for r in parse_packet_lines(text, kinds) if r[0] not in cover]
    if not rows:
        raise ProbeError("ffprobe listed no packets")
    video = next((s["index"] for s in facts["streams"] if s["codec_type"] == "video" and not s["attached_pic"]), None)
    return MediaIndex(rows, facts.get("duration") or 0.0, video, packet_overhead), facts
