"""Test doubles: a fake ffmpeg engine, a recording sink, a controllable clock."""
from __future__ import annotations

import hashlib
from pathlib import Path

from helpers import SCALED, make_index

from lofbridge.config import Config, ConfirmConfig, DiskConfig, PathsConfig, PipelineConfig
from lofbridge.model import ClipResult


class Clock:
    def __init__(self, t: float = 1_000_000.0):
        self.t = t

    def now(self) -> float:
        return self.t

    def sleep(self, s: float) -> None:
        self.t += max(s, 0.001)


class FakeEngine:
    """Probes by file size and 'cuts' by writing est_bytes of deterministic data."""

    def __init__(self):
        self.cuts, self.problems, self.probes = [], [], 0
        self.warnings, self.last_warnings = [], []
        self.video_extra, self.extra_streams = {}, []  # extra facts for the video stream, and further streams

    def probe(self, path):
        self.probes += 1
        size = Path(path).stat().st_size
        idx = make_index(size, duration=size / 1000, gop_s=1.0, fps=10)
        facts = {"tags": {"creation_time": "2026-12-01T09:00:00Z",
                          "com.apple.quicktime.creationdate": "2026-12-01T10:00:00+0100"},
                 "creation_time": "2026-12-01T10:00:00+0100", "duration": idx.duration, "format_name": "mov",
                 "streams": [dict({"index": 0, "codec_type": "video", "codec_name": "hevc", "attached_pic": False,
                                   "color_transfer": "arib-std-b67", "side_data": []}, **self.video_extra),
                             *self.extra_streams]}
        return idx, facts

    def cut(self, src, spec, out_dir, filename, *, metadata, creation_time):
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        data = (hashlib.sha256(filename.encode()).digest() * (spec.est_bytes // 32 + 1))[: spec.est_bytes]
        (out_dir / filename).write_bytes(data)
        self.cuts.append((filename, spec, dict(metadata), creation_time))
        return ClipResult(spec=spec, filename=filename, bytes=len(data), sha256=hashlib.sha256(data).hexdigest(),
                          first_pts=0.0, creation_time=creation_time,
                          blake2b=hashlib.blake2b(data, digest_size=64).hexdigest()[:12])

    def check(self, index, facts, clip_path, spec):
        self.last_warnings = list(self.warnings)
        return list(self.problems)

    def version(self):
        return "fake-ffmpeg 0"


class RecordingSink:
    """Remembers uploads. confirm answers from `confirms` (a list consumed left to right; the last repeats)."""

    can_confirm = True

    def __init__(self, confirms=(True,), watch_dir: Path | None = None):
        self.uploads, self.confirm_calls, self.confirms, self.watch_dir = [], 0, list(confirms), watch_dir
        self.max_clip_files_seen = 0
        self.fail_confirm_with = None
        self.withdrawn = []  # clip names, in the order the pipeline asked the sink to remove them

    def upload(self, path, clip):
        if self.watch_dir is not None:  # how many clip files exist while an upload happens?
            self.max_clip_files_seen = max(self.max_clip_files_seen, len(list(self.watch_dir.rglob("*.part*"))))
        self.uploads.append((clip.filename, Path(path).stat().st_size, clip.sha256, clip.creation_time))
        return f"ref-{len(self.uploads)}"

    def confirm(self, ref, clip):
        self.confirm_calls += 1
        if self.fail_confirm_with:
            raise self.fail_confirm_with
        i = min(self.confirm_calls - 1, len(self.confirms) - 1)
        return self.confirms[i]

    def withdraw(self, ref, clip, *, keep=()):
        self.withdrawn.append(clip.filename)


def make_cfg(tmp_path: Path, **over) -> Config:
    pipeline = over.pop("pipeline", PipelineConfig(batch_size=0))
    confirm = over.pop("confirm", ConfirmConfig(required=True, timeout_s=50.0, poll_s=10.0))
    disk = over.pop("disk", DiskConfig(reserve_bytes=0))
    return Config(policy=SCALED, paths=PathsConfig(state_dir=str(tmp_path / "state")), disk=disk, pipeline=pipeline,
                  confirm=confirm, **over)


def write_file(path: Path, size: int, age_s: float = 10_000) -> Path:
    import os
    import time
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(i % 251 for i in range(min(size, 4096))) * (size // 4096 + 1))
    path.write_bytes(path.read_bytes()[:size])
    t = time.time() - age_s
    os.utime(path, (t, t))
    return path
