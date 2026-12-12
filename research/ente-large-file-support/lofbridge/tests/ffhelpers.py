"""Real-ffmpeg helpers for the integration tests: a synthetic 10-bit HLG HEVC video and a payload-level packet dump."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def have_ffmpeg() -> bool:
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return False
    out = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    return "libx265" in out and " aac " in out


def make_video(path: Path, seconds: int = 36, gop_s: int = 2, fps: int = 24, open_gop: bool = False) -> Path:
    """10-bit HLG HEVC with B-frames, 2 s GOPs, AAC audio, Apple-style metadata keys.

    open_gop=True makes every keyframe a CRA with leading pictures that precede it in display order, which is how
    iPhone HEVC is structured (a clip that starts at such a keyframe carries leading pictures it cannot decode).
    """
    subprocess.run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", f"testsrc2=size=320x180:rate={fps}:duration={seconds}",
        "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={seconds}",
        "-c:v", "libx265", "-pix_fmt", "yuv420p10le", "-preset", "ultrafast",
        "-x265-params", f"keyint={gop_s * fps}:min-keyint={gop_s * fps}:no-scenecut=1:open-gop={int(open_gop)}:bframes=4:"
                        "colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc:log-level=error",
        "-tag:v", "hvc1", "-c:a", "aac", "-b:a", "64k",
        "-metadata", "com.apple.quicktime.creationdate=2026-12-01T10:00:00+0100",
        "-metadata", "com.apple.quicktime.location.ISO6709=+52.3702+004.8952+002.000/",
        "-metadata", "creation_time=2026-12-01T09:00:00Z",
        "-movflags", "+use_metadata_tags", "-f", "mov", str(path)], check=True)
    return path

