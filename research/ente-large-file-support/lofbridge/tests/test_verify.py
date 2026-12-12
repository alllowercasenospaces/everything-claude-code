"""The clip verifier on synthetic packet lists: each check must catch its own fault, and only its own."""
import pytest

from lofbridge import verify
from lofbridge.model import ClipSpec
from lofbridge.probe import MediaIndex
from lofbridge.verify import check_clip, check_tiling

FPS, GOP = 10, 2.0
SPEC = ClipSpec(2, 3, 20.0, 42.0, 20.0, 40.0, 1, 2.0)  # clip 2 of 3: stores 20 s to 42 s, owns 20 s to 40 s


def video_size(i: int) -> int:
    return 1000 + (i * 37) % 91 + (4000 if i % int(GOP * FPS) == 0 else 0)  # no two groups of pictures look alike


def source_rows(seconds=60.0):
    rows = [(0, "video", i / FPS, video_size(i), i % int(GOP * FPS) == 0) for i in range(int(seconds * FPS))]
    rows += [(1, "audio", j * 0.25, 100, True) for j in range(int(seconds * 4))]
    return rows


SOURCE = MediaIndex(source_rows(), 60.0)


def clip_index(start=20.0, end=42.0, drop=(), resize=None):
    """The clip a correct cut would give: source packets in [start, end), moved to start at zero."""
    resize = resize or {}
    rows = []
    for stream, kind, t, size, key in source_rows():
        if start <= t < end and (stream, round(t, 3)) not in drop:
            rows.append((stream, kind, t - start, resize.get((stream, round(t, 3)), size), key))
    return MediaIndex(rows, end - start)


DOVI = {"dv_profile": 8, "dv_level": 9, "rpu_present_flag": 1, "bl_present_flag": 1, "dv_bl_signal_compatibility_id": 4}


def vfacts(transfer="arib-std-b67", side=(), dovi=None, rotation=None):
    """ffprobe facts of a one-video-stream file, as lofbridge.probe builds them."""
    stream = {"index": 0, "codec_type": "video", "codec_name": "hevc", "attached_pic": False,
              "color_transfer": transfer, "side_data": sorted(side), "rotation": rotation}
    if dovi:
        stream["dovi"] = dovi
    return {"streams": [stream]}


@pytest.fixture
def check(tmp_path, monkeypatch):
    clip = tmp_path / "clip.mov"
    clip.write_bytes(b"x" * 1000)

    def run(idx, *, src=None, clip_facts=None, **kw):
        found = {**(clip_facts or vfacts()), "duration": idx.duration}
        monkeypatch.setattr(verify, "probe_index", lambda path, **k: (idx, found))
        args = {"clip_max_bytes": 10_000, "ente_cap_bytes": 20_000}
        args.update(kw)
        return check_clip(SOURCE, src or vfacts(), clip, SPEC, **args)
    return run


def test_a_correct_clip_has_no_problems(check):
    assert check(clip_index()) == []


def test_a_clip_cut_one_group_of_pictures_late_is_caught_by_the_start_anchor(check):
    problems = check(clip_index(start=22.0, end=44.0))
    assert any("first video packets" in p for p in problems)
    assert not any("video packets in the authoritative range" in p for p in problems), "the counts are equal; only sizes tell"


def test_one_wrong_packet_at_the_start_is_caught_by_the_start_anchor_alone(check):
    problems = check(clip_index(resize={(0, 0.0 + 20.0): 1}))
    assert [p for p in problems if "first video packets" in p] and not [p for p in problems if "last authoritative" in p]


def test_one_wrong_packet_at_the_seam_is_caught_by_the_end_anchor_alone(check):
    problems = check(clip_index(resize={(0, 39.9): 1}))
    assert [p for p in problems if "last authoritative" in p] and not [p for p in problems if "first video packets" in p]


def test_a_missing_video_packet_in_the_middle_is_caught_by_the_count(check):
    problems = check(clip_index(drop={(0, 30.0)}))
    assert any("clip has 199, source has 200" in p for p in problems)
    assert not any("first video packets" in p or "last authoritative" in p for p in problems)


def test_a_missing_audio_stream_is_caught(check):
    rows = [r for r in source_rows() if r[0] == 0 and 20.0 <= r[2] < 42.0]
    idx = MediaIndex([(s, k, t - 20.0, z, key) for s, k, t, z, key in rows], 22.0)
    assert any("audio streams" in p for p in check(idx))


def test_size_limits_are_checked_at_both_ends(check):
    assert any("over the clip limit" in p for p in check(clip_index(), clip_max_bytes=999, ente_cap_bytes=50_000))
    assert any("at or over the Ente cap" in p for p in check(clip_index(), clip_max_bytes=5_000, ente_cap_bytes=1000))
    assert not any("Ente cap" in p for p in check(clip_index(), clip_max_bytes=5_000, ente_cap_bytes=1001))
    assert not any("clip limit" in p for p in check(clip_index(), clip_max_bytes=1000, ente_cap_bytes=50_000))


def test_changed_hdr_signalling_is_caught_unless_the_owner_switches_the_check_off(check):
    changed = vfacts(transfer="smpte2084")
    assert any("HDR or codec signalling differs" in p for p in check(clip_index(), clip_facts=changed))
    assert check(clip_index(), clip_facts=changed, require_hdr_signature=False) == []


def test_a_lost_dolby_vision_box_is_a_warning_by_default_and_a_problem_when_strict(check):
    src = vfacts(side=["DOVI configuration record", "Display Matrix"], dovi=DOVI, rotation=-90)
    clip = vfacts(side=["Display Matrix"], rotation=-90)
    warns = []
    assert check(clip_index(), src=src, clip_facts=clip, warnings=warns) == []
    assert len(warns) == 1 and "profile 8" in warns[0] and "plain HDR" in warns[0]
    strict = check(clip_index(), src=src, clip_facts=clip, on_signalling_loss="quarantine", warnings=[])
    assert any("DOVI configuration record" in p for p in strict)
    assert any("DOVI" in p for p in check(clip_index(), src=src, clip_facts=clip)), "no place for warnings: strict"


def test_a_lost_ambient_viewing_box_is_reported_with_its_consequence(check):
    src = vfacts(side=["Ambient viewing environment"])
    warns = []
    assert check(clip_index(), src=src, clip_facts=vfacts(), warnings=warns) == []
    assert len(warns) == 1 and "too bright" in warns[0]


def test_a_lost_or_changed_rotation_blocks_the_clip(check):
    src = vfacts(side=["Display Matrix"], rotation=-90)
    assert any("signalling differs" in p for p in check(clip_index(), src=src, clip_facts=vfacts()))
    assert any("signalling differs" in p for p in
               check(clip_index(), src=src, clip_facts=vfacts(side=["Display Matrix"], rotation=90)))
    assert check(clip_index(), src=src, clip_facts=vfacts(side=["Display Matrix"], rotation=-90)) == []


def test_lost_hdr10_static_metadata_blocks_the_clip(check):
    src = vfacts(side=["Content light level metadata", "Mastering display metadata"])
    assert any("signalling differs" in p for p in check(clip_index(), src=src, clip_facts=vfacts()))


def test_a_changed_dolby_vision_record_and_a_missing_video_stream_are_reported(check):
    other = {**DOVI, "dv_profile": 5}
    src = vfacts(side=["DOVI configuration record"], dovi=DOVI)
    warns = []
    check(clip_index(), src=src, clip_facts=vfacts(side=["DOVI configuration record"], dovi=other), warnings=warns)
    assert any("changed from profile 8" in w for w in warns)
    two = {"streams": src["streams"] + [dict(src["streams"][0], index=2)]}
    warns = []
    check(clip_index(), src=two, clip_facts=vfacts(), warnings=warns)
    assert any("different number of video streams" in w for w in warns)


def test_the_tiling_check_reports_gaps_short_overlaps_and_a_short_end():
    ok = [ClipSpec(1, 2, 0.0, 22.0, 0.0, 20.0, 1, 2.0), ClipSpec(2, 2, 20.0, 40.0, 20.0, 40.0, 1, 0.0)]
    assert check_tiling(ok, 40.0, 2.0) == []
    gap = [ok[0], ClipSpec(2, 2, 21.0, 40.0, 21.0, 40.0, 1, 0.0)]
    assert any("gap" in p for p in check_tiling(gap, 40.0, 2.0))
    short = [ClipSpec(1, 2, 0.0, 21.0, 0.0, 20.0, 1, 1.0), ok[1]]
    assert any("below" in p for p in check_tiling(short, 40.0, 2.0))
    assert any("end of the video" in p for p in check_tiling(ok, 41.0, 2.0))
