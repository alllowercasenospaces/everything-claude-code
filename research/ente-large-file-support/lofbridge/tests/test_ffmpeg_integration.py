"""Integration oracle against real ffmpeg: probe, cut, verify. Skipped when ffmpeg with libx265 is missing."""
import dataclasses
import subprocess

import pytest
from ffhelpers import have_ffmpeg, make_video

from lofbridge.model import ClipSpec
from lofbridge.packets import payload_packets_timed
from lofbridge.params import Params
from lofbridge.plan import plan_cuts
from lofbridge.probe import ProbeError, hdr_signature, probe_facts, probe_index
from lofbridge.naming import clip_creation_time, clip_filename, clip_metadata
from lofbridge.split import SplitError, SplitSettings, build_cut_command, cut_clip
from lofbridge.verify import check_clip, check_tiling

pytestmark = [pytest.mark.ffmpeg, pytest.mark.skipif(not have_ffmpeg(), reason="needs ffmpeg with libx265 and aac")]


@pytest.fixture(scope="module", params=[False, True], ids=["closed-gop", "open-gop"])
def src(tmp_path_factory, request):
    """Both GOP structures: iPhone HEVC is open-GOP (CRA keyframes with leading pictures), x265's tests are closed."""
    return make_video(tmp_path_factory.mktemp("media") / "SRC.MOV", open_gop=request.param)


@pytest.fixture(scope="module")
def probed(src):
    return probe_index(src)


def params_for(idx, size, parts=3):
    """Scaled-down policy: the file counts as 'huge' and is cut into about `parts` clips."""
    target = int(idx.total_bytes / (parts - 0.3))
    return Params(passthrough_below_bytes=int(size * 0.2), halves_up_to_bytes=int(size * 0.3),
                  chunk_target_bytes=target, clip_max_bytes=int(target * 1.1), overlap_seconds=2.0,
                  ente_cap_bytes=int(target * 1.5))


def cut_all(src, idx, facts, tmp_path, parts=3):
    size = src.stat().st_size
    P = params_for(idx, size, parts)
    plan = plan_cuts(idx, size, P)
    tags = facts["tags"]
    out = []
    for c in plan.clips:
        name = clip_filename("SRC.MOV", c.index, c.count)
        ct = clip_creation_time(facts["creation_time"], c.start, c.index)
        r = cut_clip(src, c, tmp_path, name, SplitSettings(), metadata=clip_metadata(tags, c.start, c.index), creation_time=ct)
        out.append((c, r))
    return P, plan, out


def test_probe_reads_keyframes_duration_and_hdr_signalling(probed):
    idx, facts = probed
    assert idx.keyframes[:3] == [0.0, 2.0, 4.0] and len(idx.keyframes) == 18
    assert abs(idx.duration - 36.0) < 0.1
    assert idx.stream_kinds == {0: "video", 1: "audio"}
    sig = hdr_signature(facts)[0]
    assert (sig["codec_name"], sig["codec_tag_string"], sig["pix_fmt"], sig["color_transfer"]) == (
        "hevc", "hvc1", "yuv420p10le", "arib-std-b67")
    assert facts["creation_time"] == "2026-12-01T10:00:00+0100"  # the Apple key wins over creation_time


def test_probe_rejects_a_file_that_is_not_media(tmp_path):
    bad = tmp_path / "x.MOV"
    bad.write_bytes(b"not a movie")
    with pytest.raises(ProbeError):
        probe_index(bad)


def test_every_clip_verifies_and_the_plan_tiles(src, probed, tmp_path):
    idx, facts = probed
    P, plan, out = cut_all(src, idx, facts, tmp_path)
    assert len(out) >= 3
    assert check_tiling(list(plan.clips), idx.duration, P.overlap_seconds) == []
    for spec, res in out:
        problems = check_clip(idx, facts, tmp_path / res.filename, spec, clip_max_bytes=P.clip_max_bytes,
                              ente_cap_bytes=P.ente_cap_bytes)
        assert problems == [], (res.filename, problems)
        assert res.bytes <= P.clip_max_bytes


def test_video_packets_tile_bit_exactly_across_the_overlaps(src, probed, tmp_path):
    """The proof behind 'lossless': the authoritative video packets of all clips, in presentation order, are the
    original's packets. Audio is proved by the join tests."""
    idx, facts = probed
    _P, plan, out = cut_all(src, idx, facts, tmp_path)
    original = [(size, md5) for _t, size, md5 in sorted(payload_packets_timed(src)[0])]
    video = []
    for spec, res in out:
        clip_idx, _ = probe_index(tmp_path / res.filename)
        shift = spec.start - clip_idx.keyframes[0]
        lo = spec.auth_start - shift
        hi = float("inf") if spec is plan.clips[-1] else spec.auth_end - shift
        rows = sorted(p for p in payload_packets_timed(tmp_path / res.filename)[0] if lo - 1e-6 <= p[0] < hi - 1e-6)
        video += [(size, md5) for _t, size, md5 in rows]
    assert video == original  # every video packet, in order, byte for byte


def test_apple_metadata_and_capture_times_follow_the_clips(src, probed, tmp_path):
    idx, facts = probed
    _P, plan, out = cut_all(src, idx, facts, tmp_path)
    first = probe_facts(tmp_path / out[0][1].filename)["tags"]
    second = probe_facts(tmp_path / out[1][1].filename)["tags"]
    assert first["com.apple.quicktime.location.iso6709"].startswith("+52.3702")  # location survives (use_metadata_tags)
    assert first["com.apple.quicktime.creationdate"] == "2026-12-01T10:00:00+0100"  # first clip: untouched
    assert second["com.apple.quicktime.creationdate"].endswith("+0100")  # offset style preserved
    assert second["com.apple.quicktime.creationdate"] > first["com.apple.quicktime.creationdate"]
    from lofbridge.naming import _parse
    assert first["creation_time"].startswith("2026-12-01T09:00:00")  # carried over: ffmpeg would have dropped it
    assert _parse(second["creation_time"]) > _parse(first["creation_time"])
    assert (tmp_path / out[1][1].filename).stat().st_mtime > (tmp_path / out[0][1].filename).stat().st_mtime


def test_a_clip_cut_at_the_wrong_place_is_caught(src, probed, tmp_path):
    idx, facts = probed
    P, plan, out = cut_all(src, idx, facts, tmp_path)
    spec = out[1][0]
    wrong = dataclasses.replace(spec, start=spec.start + 2.0, end=spec.end + 2.0, auth_start=spec.auth_start + 2.0)
    bad = cut_clip(src, wrong, tmp_path, "wrong.mov", SplitSettings())
    problems = check_clip(idx, facts, tmp_path / bad.filename, spec, clip_max_bytes=P.clip_max_bytes * 3, ente_cap_bytes=P.ente_cap_bytes * 3)
    assert problems, "a clip that starts one GOP late must not verify"


def test_hdr_loss_is_detected(src, probed, tmp_path):
    idx, facts = probed
    P, plan, out = cut_all(src, idx, facts, tmp_path)
    spec, res = out[0]
    stripped = tmp_path / "sdr.mov"  # re-tag as SDR: what a lossy remux would do
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp_path / res.filename), "-map", "0", "-c", "copy",
                    "-bsf:v", "hevc_metadata=transfer_characteristics=1", "-f", "mov", str(stripped)], check=True)
    problems = check_clip(idx, facts, stripped, spec, clip_max_bytes=P.clip_max_bytes * 3, ente_cap_bytes=P.ente_cap_bytes * 3)
    assert any("HDR" in p for p in problems)


def test_cut_command_is_pinned(tmp_path):
    spec = ClipSpec(2, 3, 20.0, 42.0, 20.0, 40.0, 1, 2.0)
    cmd = build_cut_command("in.MOV", "out.partial", spec, SplitSettings(), container="mov",
                            metadata={"creation_time": "2026-12-01T09:00:20.000Z"})
    assert cmd == ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-ss", "20.000000", "-i", "in.MOV",
                   "-t", "22.000000", "-map", "0", "-copy_unknown", "-c", "copy", "-movflags", "+use_metadata_tags",
                   "-metadata", "creation_time=2026-12-01T09:00:20.000Z", "-f", "mov", "out.partial"]
    first = build_cut_command("in.MOV", "o", dataclasses.replace(spec, start=0.0), SplitSettings(), container="mov")
    assert "-ss" not in first  # no seek for a clip that starts at 0


def test_a_failed_cut_raises_and_leaves_no_partial_file(tmp_path):
    spec = ClipSpec(1, 1, 0.0, 5.0, 0.0, 5.0, 1, 0.0)
    with pytest.raises(SplitError):
        cut_clip(tmp_path / "missing.MOV", spec, tmp_path / "out", "x.MOV", SplitSettings())
    assert not list((tmp_path / "out").glob("*"))


def test_an_unknown_container_is_refused(tmp_path):
    spec = ClipSpec(1, 1, 0.0, 5.0, 0.0, 5.0, 1, 0.0)
    with pytest.raises(SplitError):
        cut_clip("in.xyz", spec, tmp_path, "clip.xyz", SplitSettings())
