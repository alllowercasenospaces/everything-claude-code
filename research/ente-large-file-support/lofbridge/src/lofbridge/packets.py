"""Packet fingerprints: (size, md5) of every packet per stream, from ffmpeg's framemd5 muxer.

Two files with equal fingerprints hold byte-identical packets in the same order. This reads the whole file.
"""
from __future__ import annotations

import json
import subprocess


def payload_packets(path, *, ffmpeg: str = "ffmpeg", ffprobe: str = "ffprobe") -> dict[int, list[tuple[int, str]]]:
    probe = subprocess.run([ffprobe, "-v", "error", "-show_entries", "packet=stream_index,dts_time,size", "-of", "json",
                            str(path)], capture_output=True, text=True, check=True).stdout
    order = [(int(p["stream_index"]), p.get("dts_time", "nan"), int(p["size"])) for p in json.loads(probe)["packets"]]
    md5 = subprocess.run([ffmpeg, "-v", "error", "-i", str(path), "-map", "0", "-c", "copy", "-f", "framemd5", "-"],
                         capture_output=True, text=True, check=True).stdout
    tb: dict[int, tuple[int, int]] = {}
    hashes: dict[tuple[int, int, int], list[str]] = {}
    for line in md5.splitlines():
        if line.startswith("#tb"):
            parts = line.split()
            n, d = parts[2].split("/")
            tb[int(parts[1].rstrip(":"))] = (int(n), int(d))
        elif line and not line.startswith("#"):
            f = [x.strip() for x in line.split(",")]
            hashes.setdefault((int(f[0]), int(f[1]), int(f[4])), []).append(f[5])
    out: dict[int, list[tuple[int, str]]] = {}
    for stream, dts, size in order:
        n, d = tb[stream]
        out.setdefault(stream, []).append((size, hashes[(stream, round(float(dts) * d / n), size)].pop(0)))
    return out


def payload_packets_timed(path, *, ffmpeg: str = "ffmpeg") -> dict[int, list[tuple[float, int, str]]]:
    """(presentation seconds, size, md5) of every packet per stream, in decode order.

    Open-GOP video (iPhone HEVC) carries leading pictures that follow their keyframe in decode order but precede it
    in presentation order, so a clip's own packets are the ones in a presentation-time range, not a prefix of the list.
    """
    md5 = subprocess.run([ffmpeg, "-v", "error", "-i", str(path), "-map", "0", "-c", "copy", "-f", "framemd5", "-"],
                         capture_output=True, text=True, check=True).stdout
    tb: dict[int, tuple[int, int]] = {}
    out: dict[int, list[tuple[float, int, str]]] = {}
    for line in md5.splitlines():
        if line.startswith("#tb"):
            parts = line.split()
            n, d = parts[2].split("/")
            tb[int(parts[1].rstrip(":"))] = (int(n), int(d))
        elif line and not line.startswith("#"):
            f = [x.strip() for x in line.split(",")]
            n, d = tb[int(f[0])]
            out.setdefault(int(f[0]), []).append((round(int(f[2]) * n / d, 6), int(f[4]), f[5]))
    return out
