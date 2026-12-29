"""Rebuild one file from its clips: every video and audio packet of the source comes back, byte for byte.

The video of each clip is cut by decode time just before the next clip's keyframe packet; the other streams are cut
at the authoritative length and drop packets that precede the seam. Parts are joined per stream and muxed together.
The method is reproduced in tests/test_join.py against a synthetic 10-bit HLG video.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .manifest import validate_manifest
from .probe import probe_facts
from .split import CONTAINERS, hash_file


class JoinError(RuntimeError):
    """The clips cannot be joined: a file is missing or altered, or the manifest does not describe them."""


@dataclass(frozen=True)
class JoinReport:
    out: str
    clips: int
    duration: float  # seconds, from the joined file
    source_duration: float  # seconds, from the manifest


def _run(cmd: list[str]) -> str:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True)
    except FileNotFoundError as e:
        raise JoinError(f"{cmd[0]} is not installed or not on PATH") from e
    if p.returncode != 0:
        raise JoinError(f"{cmd[0]} failed: {(p.stderr or '').strip()[-300:]}")
    return p.stdout


def _video_packets(ffprobe: str, clip: Path) -> list[tuple[float, float, bool]]:
    out = _run([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,dts_time,flags",
                "-of", "json", str(clip)])
    return [(float(p["pts_time"]), float(p["dts_time"]), "K" in p["flags"]) for p in json.loads(out)["packets"]
            if p.get("pts_time") not in (None, "N/A") and p.get("dts_time") not in (None, "N/A")]


def _video_cut_time(packets, length: float) -> float:
    """A clip-relative decode time that keeps every packet before the next clip's keyframe and drops that keyframe.

    Decode times of neighbouring packets differ by at least one frame, so the midpoint is safe from rounding.
    """
    near = [i for i, (pts, _dts, key) in enumerate(packets) if key and abs(pts - length) < 0.01]
    if not near or near[0] == 0:
        raise JoinError(f"no keyframe at {length:.3f} s in the clip's overlap tail; was it cut by lofbridge?")
    i = near[0]
    return (packets[i - 1][1] + packets[i][1]) / 2


def join_clips(manifest: dict, clips_dir, out_path, *, ffmpeg: str = "ffmpeg", ffprobe: str = "ffprobe",
               verify_hashes: bool = True) -> JoinReport:
    if Path(out_path).exists():  # the output may be the original that --compare names: never replace a file
        raise JoinError(f"{out_path} already exists; join never overwrites a file, choose another --out")
    problems = validate_manifest(manifest)
    if problems:
        raise JoinError("the manifest is not valid: " + "; ".join(problems[:3]))
    clips_dir, out_path = Path(clips_dir), Path(out_path)
    entries = manifest["clips"]
    for c in entries:
        f = clips_dir / c["filename"]
        if not f.is_file() or f.stat().st_size != c["bytes"]:
            raise JoinError(f"clip {c['filename']} is missing or has the wrong size")
        if verify_hashes and hash_file(f)[0] != c["sha256"]:
            raise JoinError(f"clip {c['filename']} does not match its recorded SHA-256")
    ext = out_path.suffix.lower()
    if ext not in CONTAINERS:
        raise JoinError(f"unsupported output container {ext or '(none)'}")
    fmt = CONTAINERS[ext]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = out_path.with_name(out_path.name + ".partial")
    if len(entries) == 1:
        shutil.copyfile(clips_dir / entries[0]["filename"], tmp_out)
    else:
        with tempfile.TemporaryDirectory(dir=out_path.parent, prefix=".join-") as work_s:
            work = Path(work_s)
            vparts, aparts = [], []
            for k, c in enumerate(entries):
                clip, last = clips_dir / c["filename"], k == len(entries) - 1
                length = c["auth_end_s"] - c["auth_start_s"]
                v = work / f"v{k}.{fmt}"
                cmd = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(clip), "-map", "0:v",
                       "-c", "copy"]
                if not last:
                    cmd += ["-t", f"{_video_cut_time(_video_packets(ffprobe, clip), length):.6f}"]
                _run(cmd + ["-f", fmt, str(v)])
                vparts.append(v)
                streams = probe_facts(clip, ffprobe=ffprobe)["streams"]
                if any(s["codec_type"] in ("audio", "subtitle") for s in streams):
                    a = work / f"a{k}.{fmt}"
                    cmd = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y"]
                    cmd += ["-ss", "0"] if k else []
                    cmd += ["-i", str(clip), "-map", "0:a?", "-map", "0:s?", "-c", "copy"]
                    cmd += ["-copypriorss", "0"] if k else []  # drop packets that precede the seam: the last clip kept them
                    cmd += [] if last else ["-t", f"{length:.6f}"]
                    _run(cmd + ["-f", fmt, str(a)])
                    aparts.append(a)
            merged = {}
            for name, parts in (("v", vparts), ("a", aparts)):
                if not parts:
                    continue
                listing = work / f"{name}.txt"
                listing.write_text("".join("file '" + str(p).replace("'", "'\\''") + "'\n" for p in parts))
                merged[name] = work / f"{name}.{fmt}"
                _run([ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                      "-i", str(listing), "-c", "copy", "-f", fmt, str(merged[name])])
            first = clips_dir / entries[0]["filename"]
            tags = probe_facts(first, ffprobe=ffprobe)["tags"]
            cmd = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(merged["v"])]
            if "a" in merged:
                cmd += ["-i", str(merged["a"])]
            cmd += ["-i", str(first), "-map", "0:v"]
            if "a" in merged:
                cmd += ["-map", "1"]
            cmd += ["-map_metadata", "2" if "a" in merged else "1", "-c", "copy", "-movflags", "+use_metadata_tags"]
            if tags.get("creation_time"):
                cmd += ["-metadata", f"creation_time={tags['creation_time']}"]
            _run(cmd + ["-f", fmt, str(tmp_out)])
    os.replace(tmp_out, out_path)
    dur = probe_facts(out_path, ffprobe=ffprobe)["duration"] or 0.0
    return JoinReport(out=str(out_path), clips=len(entries), duration=dur, source_duration=manifest["source"]["duration_s"])
