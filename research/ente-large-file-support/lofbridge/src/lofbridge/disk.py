from __future__ import annotations

import shutil
from pathlib import Path


class NoRoom(RuntimeError):
    pass


def scratch_need(source_bytes, max_clip_bytes, in_flight_clips=1, passthrough=False):
    return source_bytes if passthrough else source_bytes + max_clip_bytes * in_flight_clips


def free_bytes(path):
    return shutil.disk_usage(path).free


def ensure_room(path, need_bytes, reserve_bytes):
    free = free_bytes(path)
    if free < need_bytes + reserve_bytes:
        raise NoRoom(f"free {free} bytes; need {need_bytes} bytes; reserve {reserve_bytes} bytes")
