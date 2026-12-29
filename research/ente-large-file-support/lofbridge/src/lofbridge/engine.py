"""The ffmpeg-backed engine: probe, cut and check. The pipeline talks to this seam so tests can fake it."""
from __future__ import annotations

import subprocess

from . import __version__
from .config import Config
from .model import ClipResult, ClipSpec
from .probe import MediaIndex, probe_index
from .split import cut_clip
from .verify import check_clip


class FfmpegEngine:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.last_warnings: list[str] = []  # what the latest check() found that did not block the clip

    def probe(self, path) -> tuple[MediaIndex, dict]:
        s = self.cfg.split
        return probe_index(path, ffprobe=s.ffprobe, packet_overhead=s.packet_overhead_bytes)

    def cut(self, src, spec: ClipSpec, out_dir, filename: str, *, metadata: dict, creation_time: str | None) -> ClipResult:
        return cut_clip(src, spec, out_dir, filename, self.cfg.split, metadata=metadata, creation_time=creation_time)

    def check(self, index: MediaIndex, facts: dict, clip_path, spec: ClipSpec) -> list[str]:
        v, p = self.cfg.verify, self.cfg.policy
        self.last_warnings = []
        if not v.enabled:
            return []
        return check_clip(index, facts, clip_path, spec, clip_max_bytes=p.clip_max_bytes, ente_cap_bytes=p.ente_cap_bytes,
                          duration_tolerance_s=v.duration_tolerance_s,
                          audio_seam_tolerance_packets=v.audio_seam_tolerance_packets,
                          require_hdr_signature=v.require_hdr_signature, ffprobe=self.cfg.split.ffprobe,
                          on_signalling_loss=v.on_signalling_loss, warnings=self.last_warnings)

    def version(self) -> str:
        try:
            out = subprocess.run([self.cfg.split.ffmpeg, "-version"], capture_output=True, text=True).stdout
            return out.splitlines()[0] if out else "unknown"
        except OSError:
            return "unavailable"

    tool_version = __version__
