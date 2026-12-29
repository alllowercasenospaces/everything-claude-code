"""Lossless cutting: ffmpeg stream copy at keyframes, atomic output, SHA-256 of what was written."""
from __future__ import annotations

import hashlib
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .model import ClipResult, ClipSpec

CONTAINERS = {".mov": "mov", ".mp4": "mp4", ".m4v": "mp4", ".mkv": "matroska", ".webm": "webm", ".ts": "mpegts",
              ".mts": "mpegts", ".m2ts": "mpegts", ".avi": "avi", ".3gp": "3gp"}


class SplitError(RuntimeError):
    """ffmpeg could not produce the clip, or the output is not what the plan asked for."""


@dataclass(frozen=True)
class SplitSettings:
    ffmpeg: str = "ffmpeg"
    ffprobe: str = "ffprobe"
    packet_overhead_bytes: int = 24  # container index cost per packet, so planned sizes track real file sizes
    # Without use_metadata_tags ffmpeg drops com.apple.quicktime.* keys (location, creation date) on a stream-copy cut.
    movflags: str = "+use_metadata_tags"
    data_tracks: bool = False  # copy timed-metadata tracks too; ffmpeg writes Apple's `mebx` tracks without their key table
    copy_unknown: bool = True  # with data_tracks: also copy tracks whose type ffmpeg does not know
    set_clip_creation_time: bool = True  # clip time = source time + clip start, so a timeline sorts correctly
    set_file_mtime: bool = True  # also stamp the clip file's modification time with its capture time
    extra_input_args: tuple[str, ...] = ()
    extra_output_args: tuple[str, ...] = ()
    retry_without_data_streams: bool = True  # drop data tracks ffmpeg cannot mux, never the video or audio
    sha_chunk_bytes: int = 8 * 1024 * 1024
    extra: dict = field(default_factory=dict)


def container_for(name: str) -> str:
    ext = os.path.splitext(name)[1].lower()
    try:
        return CONTAINERS[ext]
    except KeyError:
        raise SplitError(f"unsupported container {ext or '(none)'}; supported: {', '.join(sorted(CONTAINERS))}") from None


def fmt_seconds(t: float) -> str:
    return f"{t:.6f}"


def sha256_file(path, chunk: int = 8 * 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def hash_file(path, chunk: int = 8 * 1024 * 1024) -> tuple[str, str]:
    """(SHA-256 hex, BLAKE2b-512 base64) in one read. The second is the hash Ente keeps in a file's metadata."""
    import base64
    h1, h2 = hashlib.sha256(), hashlib.blake2b(digest_size=64)
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h1.update(block)
            h2.update(block)
    return h1.hexdigest(), base64.b64encode(h2.digest()).decode()


def build_cut_command(src, out, spec: ClipSpec, settings: SplitSettings, *, container: str,
                      metadata: dict | None = None, data_streams: bool = True) -> list[str]:
    """The exact ffmpeg argument list for one clip. Pure: no I/O, so tests can pin it."""
    cmd = [settings.ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y"]
    cmd += list(settings.extra_input_args)
    if spec.start > 0:
        cmd += ["-ss", fmt_seconds(spec.start)]
    cmd += ["-i", str(src)]
    if spec.end > spec.start:
        cmd += ["-t", fmt_seconds(spec.end - spec.start)]
    if data_streams:
        cmd += ["-map", "0"]
        if settings.copy_unknown:
            cmd += ["-copy_unknown"]
    else:
        cmd += ["-map", "0:v?", "-map", "0:a?", "-map", "0:s?"]
    cmd += ["-c", "copy"]
    if settings.movflags:
        cmd += ["-movflags", settings.movflags]
    for key, value in sorted((metadata or {}).items()):
        cmd += ["-metadata", f"{key}={value}"]
    cmd += list(settings.extra_output_args)
    cmd += ["-f", container, str(out)]
    return cmd


def cut_clip(src, spec: ClipSpec, out_dir, filename: str, settings: SplitSettings, *,
             metadata: dict | None = None, creation_time: str | None = None, run=subprocess.run) -> ClipResult:
    """Write one clip next to its final name, then rename it into place. Returns what was written."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    final = out_dir / filename
    if final.resolve() == Path(src).resolve():  # one clip keeps the source's name: never replace the original
        raise SplitError(f"refusing to write the clip over its own source {final}; choose another output folder")
    tmp = out_dir / (filename + ".partial")
    container = container_for(filename)
    err = ""
    attempts = (False,) if not settings.data_tracks else ((True, False) if settings.retry_without_data_streams else (True,))
    for data_streams in attempts:
        tmp.unlink(missing_ok=True)
        cmd = build_cut_command(src, tmp, spec, settings, container=container, metadata=metadata,
                                data_streams=data_streams)
        try:
            p = run(cmd, capture_output=True, text=True)
        except FileNotFoundError as e:
            raise SplitError(f"{settings.ffmpeg} is not installed or not on PATH") from e
        if p.returncode == 0 and tmp.exists() and tmp.stat().st_size > 0:
            break
        err = (p.stderr or "").strip()[-400:]
    else:
        tmp.unlink(missing_ok=True)
        raise SplitError(f"ffmpeg failed for {filename}: {err}")
    size = tmp.stat().st_size
    digest, b2 = hash_file(tmp, settings.sha_chunk_bytes)
    os.replace(tmp, final)
    if creation_time and settings.set_file_mtime:
        try:
            from datetime import datetime
            t = datetime.fromisoformat(creation_time.replace("Z", "+00:00")).timestamp()
            os.utime(final, (t, t))
        except ValueError:
            pass
    return ClipResult(spec=spec, filename=filename, bytes=size, sha256=digest, creation_time=creation_time, blake2b=b2)
