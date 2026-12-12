"""Real-ffmpeg helpers for the integration tests: a synthetic 10-bit HLG HEVC video and a payload-level packet dump."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path


def have_ffmpeg() -> bool:
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return False
    out = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    return "libx265" in out and " aac " in out


def make_video(path: Path, seconds: int = 36, gop_s: int = 2, fps: int = 24) -> Path:
    """10-bit HLG HEVC with B-frames, closed 2 s GOPs, AAC audio, Apple-style metadata keys."""
    subprocess.run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", f"testsrc2=size=320x180:rate={fps}:duration={seconds}",
        "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={seconds}",
        "-c:v", "libx265", "-pix_fmt", "yuv420p10le", "-preset", "ultrafast",
        "-x265-params", f"keyint={gop_s * fps}:min-keyint={gop_s * fps}:no-scenecut=1:open-gop=0:bframes=4:"
                        "colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc:log-level=error",
        "-tag:v", "hvc1", "-c:a", "aac", "-b:a", "64k",
        "-metadata", "com.apple.quicktime.creationdate=2026-12-01T10:00:00+0100",
        "-metadata", "com.apple.quicktime.location.ISO6709=+52.3702+004.8952+002.000/",
        "-metadata", "creation_time=2026-12-01T09:00:00Z",
        "-movflags", "+use_metadata_tags", "-f", "mov", str(path)], check=True)
    return path


def payload_packets(path) -> dict[int, list[tuple[int, str]]]:
    """Per stream, the (size, md5) of every packet in file order. Equal lists mean bit-identical packets."""
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "packet=stream_index,dts_time,size",
                            "-of", "json", str(path)], capture_output=True, text=True, check=True).stdout
    order = [(int(p["stream_index"]), p["dts_time"], int(p["size"])) for p in json.loads(probe)["packets"]]
    md5 = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0", "-c", "copy", "-f", "framemd5", "-"],
                         capture_output=True, text=True, check=True).stdout
    tb, hashes = {}, {}
    for line in md5.splitlines():
        if line.startswith("#tb"):
            parts = line.split()
            n, d = parts[2].split("/")
            tb[int(parts[1].rstrip(":"))] = (int(n), int(d))
        elif line and not line.startswith("#"):
            f = [x.strip() for x in line.split(",")]
            hashes.setdefault((int(f[0]), int(f[1]), int(f[4])), []).append(f[5])
    out: dict[int, list] = {}
    for st, dts, size in order:
        n, d = tb[st]
        out.setdefault(st, []).append((size, hashes[(st, round(float(dts) * d / n), size)].pop(0)))
    return out
