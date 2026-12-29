import re
from collections import namedtuple

import pytest

from lofbridge import disk

Usage = namedtuple("Usage", "total used free")


def test_scratch_need_counts_source_plus_clips_in_flight():
    assert disk.scratch_need(50, 9, in_flight_clips=1) == 59
    assert disk.scratch_need(50, 9, in_flight_clips=2) == 68
    assert disk.scratch_need(5, 9, passthrough=True) == 5


def test_free_bytes_reads_disk_usage(monkeypatch, tmp_path):
    monkeypatch.setattr(disk.shutil, "disk_usage", lambda p: Usage(100, 30, 70), raising=False)
    assert disk.free_bytes(tmp_path) == 70


def test_ensure_room_passes_and_fails_with_numbers(monkeypatch, tmp_path):
    monkeypatch.setattr(disk.shutil, "disk_usage", lambda p: Usage(1000, 0, 500), raising=False)
    disk.ensure_room(tmp_path, need_bytes=300, reserve_bytes=200)  # exactly enough
    with pytest.raises(disk.NoRoom) as e:
        disk.ensure_room(tmp_path, need_bytes=301, reserve_bytes=200)
    nums = set(re.findall(r"\d+", str(e.value)))
    assert {"500", "301", "200"} <= nums
