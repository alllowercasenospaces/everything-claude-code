"""Oracle for WP-Q02, part 1: names and capture times."""
import pytest

from lofbridge.naming import clip_creation_time, clip_filename


def test_single_clip_keeps_the_original_name():
    assert clip_filename("IMG_1234.MOV", 1, 1) == "IMG_1234.MOV"


@pytest.mark.parametrize("name,i,n,want", [
    ("IMG_1234.MOV", 2, 6, "IMG_1234.part02of06.MOV"),
    ("IMG_1234.mov", 1, 2, "IMG_1234.part01of02.mov"),
    ("a.b.c.mp4", 3, 3, "a.b.c.part03of03.mp4"),
    ("noext", 2, 4, "noext.part02of04"),
    ("clip.MOV", 7, 120, "clip.part007of120.MOV"),
])
def test_part_names(name, i, n, want):
    assert clip_filename(name, i, n) == want


def test_part_names_sort_in_playback_order():
    names = [clip_filename("V.MOV", i, 12) for i in range(1, 13)]
    assert names == sorted(names)
    assert len(set(names)) == 12


@pytest.mark.parametrize("bad", [("", 1, 2), ("a/b.MOV", 1, 2), ("a\0b.MOV", 1, 2), ("a.MOV", 0, 2), ("a.MOV", 3, 2)])
def test_bad_names_and_indexes_raise(bad):
    with pytest.raises(ValueError):
        clip_filename(*bad)


def test_creation_time_none_stays_none():
    assert clip_creation_time(None, 100.0, 3) is None


def test_creation_time_first_clip_is_normalised_but_not_shifted():
    assert clip_creation_time("2026-12-01T10:11:12Z", 0.0, 1) == "2026-12-01T10:11:12.000Z"
    assert clip_creation_time("2026-12-01T12:11:12+02:00", 0.0, 1) == "2026-12-01T10:11:12.000Z"


def test_creation_time_later_clips_add_their_start_offset():
    assert clip_creation_time("2026-12-01T10:11:12Z", 96.0, 2) == "2026-12-01T10:12:48.000Z"
    assert clip_creation_time("2026-12-01T10:11:12.250Z", 0.5, 2) == "2026-12-01T10:11:12.750Z"
    assert clip_creation_time("2026-12-31T23:59:30-05:00", 45.0, 2) == "2027-01-01T05:00:15.000Z"


def test_creation_time_rejects_garbage():
    with pytest.raises(ValueError):
        clip_creation_time("last tuesday", 1.0, 2)


@pytest.mark.parametrize("ts,sec,want", [
    ("2026-12-01T10:00:00+0100", 95.25, "2026-12-01T10:01:35.250+0100"),
    ("2026-12-01T09:00:00.000000Z", 3600, "2026-12-01T10:00:00.000Z"),
    ("2026-12-01T23:59:30+01:00", 60, "2026-12-02T00:00:30+01:00"),
    ("2026-12-01T10:00:00-0800", 0.5, "2026-12-01T10:00:00.500-0800"),
])
def test_shift_timestamp_keeps_the_offset_style(ts, sec, want):
    from lofbridge.naming import shift_timestamp
    assert shift_timestamp(ts, sec) == want


def test_shift_timestamp_rejects_junk():
    from lofbridge.naming import shift_timestamp
    with pytest.raises(ValueError):
        shift_timestamp("yesterday", 1)


def test_clip_metadata_carries_the_container_time_and_shifts_later_clips():
    from lofbridge.naming import clip_metadata
    tags = {"creation_time": "2026-12-01T09:00:00Z", "com.apple.quicktime.creationdate": "2026-12-01T10:00:00+0100"}
    assert clip_metadata(tags, 0.0, 1) == {"creation_time": "2026-12-01T09:00:00Z"}  # ffmpeg drops it unless set
    assert clip_metadata(tags, 9.8, 2) == {"creation_time": "2026-12-01T09:00:09.800Z",
                                           "com.apple.quicktime.creationdate": "2026-12-01T10:00:09.800+0100"}
    assert clip_metadata({}, 9.8, 2) == {}
    assert clip_metadata({"creation_time": "garbage"}, 9.8, 2) == {}


def test_a_tag_goes_after_the_stem_and_keeps_playback_order():
    from lofbridge.naming import asset_tag
    tag = asset_tag("2021/IMG_0001.MOV#250000")
    assert tag == asset_tag("2021/IMG_0001.MOV#250000") != asset_tag("2022/IMG_0001.MOV#260000") and len(tag) == 8
    names = [clip_filename("IMG_0001.MOV", i, 12, tag=tag) for i in range(1, 13)]
    assert names[0] == f"IMG_0001-{tag}.part01of12.MOV" and names == sorted(names)
    assert clip_filename("IMG_0001.HEIC", 1, 1, tag=tag) == f"IMG_0001-{tag}.HEIC"
    with pytest.raises(ValueError):
        clip_filename("IMG_0001.MOV", 1, 2, tag="../x")
