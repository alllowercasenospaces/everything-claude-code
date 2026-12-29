from __future__ import annotations

import shutil


class NoRoom(RuntimeError):
    pass


def scratch_need(source_bytes, max_clip_bytes, in_flight_clips=1, passthrough=False):
    return source_bytes if passthrough else source_bytes + max_clip_bytes * in_flight_clips


def free_bytes(path):
    return shutil.disk_usage(path).free


def free_near(path):
    """Free bytes on the volume that holds path, or its nearest folder that exists."""
    from pathlib import Path
    for p in (Path(path), *Path(path).parents):
        if p.exists():
            return free_bytes(p)
    return free_bytes(".")


def ensure_room(path, need_bytes, reserve_bytes):
    free = free_bytes(path)
    if free < need_bytes + reserve_bytes:
        raise NoRoom(f"free {free} bytes; need {need_bytes} bytes; reserve {reserve_bytes} bytes")
