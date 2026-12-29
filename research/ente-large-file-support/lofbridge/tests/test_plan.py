"""Oracle for WP-Q01 (plan_cuts). Scaled sizes: 1 "GB" of the owner's rules is 10_000 bytes here."""
import dataclasses
import json
import random

import pytest
from helpers import SCALED as P
from helpers import FakeIndex, make_index

from lofbridge.model import Policy
from lofbridge.params import Params
from lofbridge.plan import PlanError, plan_cuts


def check_invariants(plan, index, params):
    clips = plan.clips
    n = len(clips)
    assert n >= 1
    assert [c.index for c in clips] == list(range(1, n + 1))
    assert all(c.count == n for c in clips)
    keyframes = set(index.keyframes)
    assert clips[0].start == index.keyframes[0]
    for c in clips:
        assert c.start in keyframes, "every clip must start on a keyframe"
        assert c.auth_start == c.start
        assert c.start < c.end <= index.duration + 1e-9
        assert c.est_bytes == index.cum_bytes(c.end) - index.cum_bytes(c.start)
        assert c.est_bytes <= params.clip_max_bytes
        assert c.est_bytes < params.ente_cap_bytes
    for a, b in zip(clips, clips[1:]):
        assert a.start < b.start
        assert a.auth_end == b.start == b.auth_start, "authoritative ranges must tile the video"
        want = min(params.overlap_seconds, index.duration - b.start)
        assert a.end == pytest.approx(b.start + want)
        assert a.overlap_with_next == pytest.approx(want)
    assert clips[-1].end == pytest.approx(index.duration)
    assert clips[-1].auth_end == pytest.approx(index.duration)
    assert clips[-1].overlap_with_next == 0.0
    if plan.policy == Policy.CHUNKS:
        assert all(c.est_bytes <= params.chunk_target_bytes for c in clips)


@pytest.mark.parametrize("size,expected", [
    (98_999, Policy.PASSTHROUGH),
    (99_000, Policy.HALVES),
    (198_000, Policy.HALVES),
    (198_001, Policy.CHUNKS),
])
def test_policy_boundaries_follow_the_owners_rules(size, expected):
    idx = make_index(size, duration=max(20.0, size / 1000), gop_s=1.0)
    plan = plan_cuts(idx, size, P)
    assert plan.policy_requested == expected
    check_invariants(plan, idx, P)


def test_passthrough_is_one_untouched_clip():
    idx = make_index(60_000, duration=60, gop_s=2.0)
    plan = plan_cuts(idx, 60_000, P)
    assert plan.policy == Policy.PASSTHROUGH
    assert len(plan.clips) == 1
    c = plan.clips[0]
    assert (c.start, c.end, c.overlap_with_next) == (0.0, idx.duration, 0.0)
    assert c.est_bytes == idx.total_bytes


def test_halves_cut_at_the_keyframe_nearest_the_byte_midpoint():
    idx = make_index(150_000, duration=150, gop_s=1.0)
    plan = plan_cuts(idx, 150_000, P)
    assert plan.policy == Policy.HALVES and len(plan.clips) == 2
    assert plan.clips[1].start == 75.0
    check_invariants(plan, idx, P)


def test_halves_midpoint_is_chosen_by_bytes_not_time():
    # The first half of the timeline is much cheaper than the second.
    cheap = [(i / 10, 50, i % 10 == 0) for i in range(600)]
    dear = [(60 + i / 10, 150, i % 10 == 0) for i in range(600)]
    idx = FakeIndex(cheap + dear, duration=120.0)
    total = idx.total_bytes  # 30_000 + 90_000 = 120_000
    plan = plan_cuts(idx, total, P)
    assert plan.policy == Policy.HALVES
    seam = plan.clips[1].start
    best = min(idx.keyframes[1:], key=lambda k: abs(idx.cum_bytes(k) - total / 2))
    assert abs(idx.cum_bytes(seam) - total / 2) == abs(idx.cum_bytes(best) - total / 2)
    check_invariants(plan, idx, P)


def test_chunks_fill_greedily_and_count_exactly_for_constant_rate():
    idx = make_index(500_000, duration=500, gop_s=1.0)
    plan = plan_cuts(idx, 500_000, P)
    assert plan.policy == Policy.CHUNKS
    assert [c.start for c in plan.clips] == [0.0, 96.0, 192.0, 288.0, 384.0, 480.0]
    check_invariants(plan, idx, P)


def test_chunks_are_maximal_each_clip_could_not_take_one_more_gop():
    idx = make_index(777_777, duration=700, gop_s=1.5, key_weight=6.0)
    plan = plan_cuts(idx, 777_777, P)
    assert plan.policy == Policy.CHUNKS
    for a, b in zip(plan.clips, plan.clips[1:]):
        nxt = next((k for k in idx.keyframes if k > b.start), None)
        if nxt is not None:
            e = min(idx.duration, nxt + P.overlap_seconds)
            assert idx.cum_bytes(e) - idx.cum_bytes(a.start) > P.chunk_target_bytes
    check_invariants(plan, idx, P)


def test_halves_seam_moves_off_the_midpoint_when_the_limit_binds():
    # Midpoint 99 s would make clip 1 = 101_000 bytes with its 2 s tail; only the seam at 98 s fits both clips.
    idx = make_index(198_000, duration=198, gop_s=1.0)
    plan = plan_cuts(idx, 198_000, P)
    assert plan.policy == Policy.HALVES
    assert plan.clips[1].start == 98.0
    check_invariants(plan, idx, P)


def test_halves_that_cannot_fit_fall_back_to_chunks():
    p = dataclasses.replace(P, overlap_seconds=10.0)  # the tail now costs 10_000 bytes, so no seam fits
    idx = make_index(198_000, duration=198, gop_s=1.0)
    plan = plan_cuts(idx, 198_000, p)
    assert plan.policy_requested == Policy.HALVES
    assert plan.policy == Policy.CHUNKS
    assert [c.start for c in plan.clips] == [0.0, 88.0, 176.0]
    check_invariants(plan, idx, p)


def test_sparse_keyframes_still_overlap_by_the_requested_time():
    idx = make_index(300_000, duration=300, gop_s=10.0)
    plan = plan_cuts(idx, 300_000, P)
    assert [c.start for c in plan.clips] == [0.0, 90.0, 180.0, 270.0]
    assert all(c.overlap_with_next == pytest.approx(2.0) for c in plan.clips[:-1])
    check_invariants(plan, idx, P)


def test_all_intra_video_cuts_at_frame_granularity():
    idx = make_index(400_000, duration=400, all_intra=True)
    plan = plan_cuts(idx, 400_000, P)
    assert [c.start for c in plan.clips] == [0.0, 96.0, 192.0, 288.0, 384.0]
    check_invariants(plan, idx, P)


def test_a_gop_larger_than_the_target_is_an_error_not_a_bad_plan():
    idx = make_index(300_000, duration=300, gop_s=150.0)
    with pytest.raises(PlanError):
        plan_cuts(idx, 300_000, P)


def test_plan_is_deterministic_and_json_serialisable():
    idx = make_index(433_333, duration=411, gop_s=2.0, key_weight=4.0)
    a = json.dumps(plan_cuts(idx, 433_333, P).to_dict(), sort_keys=True)
    b = json.dumps(plan_cuts(idx, 433_333, P).to_dict(), sort_keys=True)
    assert a == b
    assert json.loads(a)["policy"] in {"passthrough", "halves", "chunks"}


@pytest.mark.parametrize("bad", ["no_keyframes", "zero_duration", "unsorted", "late_first_keyframe"])
def test_invalid_indexes_raise_value_error(bad):
    good = make_index(50_000, duration=50)
    if bad == "no_keyframes":
        idx = FakeIndex([(i / 10, 100, False) for i in range(500)], 50.0)
    elif bad == "zero_duration":
        idx = FakeIndex([(0.0, 100, True)], 0.0)
    elif bad == "unsorted":
        idx = good
        idx.keyframes = list(reversed(good.keyframes))
    else:
        idx = FakeIndex([(60.0, 100, True)], 50.0)
    with pytest.raises(ValueError):
        plan_cuts(idx, 50_000, P)


def test_fuzz_invariants_hold_for_random_videos():
    rng = random.Random(20261211)
    for _ in range(300):
        total = rng.randint(1_000, 700_000)
        rate = rng.choice([200, 500, 1000, 3000])
        duration = max(5.0, total / rate)
        gop_s = rng.choice([0.5, 1.0, 2.0, 4.0])
        fps = rng.choice([10, 20])
        kw = rng.choice([1.0, 3.0, 8.0])
        idx = make_index(total, duration=duration, gop_s=gop_s, fps=fps, key_weight=kw,
                         all_intra=rng.random() < 0.1)
        plan = plan_cuts(idx, idx.total_bytes, P)
        check_invariants(plan, idx, P)


def test_custom_params_change_the_cuts():
    p = Params(passthrough_below_bytes=40_000, halves_up_to_bytes=80_000, chunk_target_bytes=40_000,
               clip_max_bytes=45_000, overlap_seconds=1.0, ente_cap_bytes=60_000)
    idx = make_index(130_000, duration=130, gop_s=1.0)
    plan = plan_cuts(idx, 130_000, p)
    assert plan.policy == Policy.CHUNKS
    assert [c.start for c in plan.clips] == [0.0, 39.0, 78.0, 117.0]
    check_invariants(plan, idx, p)


def test_passthrough_plan_needs_no_probe():
    from lofbridge.plan import passthrough_plan
    plan = passthrough_plan(5_000, 12.5)
    assert plan.policy == Policy.PASSTHROUGH and len(plan.clips) == 1
    c = plan.clips[0]
    assert (c.index, c.count, c.start, c.end, c.auth_end, c.est_bytes) == (1, 1, 0.0, 12.5, 12.5, 5_000)
