"""Oracle for WP-Q03: the state store."""
import pytest

from lofbridge.state import AssetState as A
from lofbridge.state import ClipState as C
from lofbridge.state import IllegalTransition, StateStore

PLAN = {"policy": "chunks", "clips": [1, 2]}


@pytest.fixture
def store():
    s = StateStore(":memory:")
    yield s
    s.close()


def planned(store, aid="a1"):
    """DISCOVERED -> FETCHED -> PLANNED, the order the pipeline uses: a plan needs the local file."""
    store.upsert_asset(aid, "IMG_1.MOV", 12_000_000_000, "video", "2026-12-01T10:00:00Z", {"k": "v"})
    store.set_asset_state(aid, A.FETCHED)
    store.set_plan(aid, PLAN, ["IMG_1.part1of2.MOV", "IMG_1.part2of2.MOV"])
    return aid


def test_upsert_is_idempotent_and_keeps_state(store):
    a = store.upsert_asset("a1", "IMG_1.MOV", 5, "video")
    assert a.state == A.DISCOVERED
    store.set_asset_state("a1", A.FETCHED)
    again = store.upsert_asset("a1", "IMG_1.MOV", 5, "video")
    assert again.state == A.FETCHED
    assert store.summary() == {"FETCHED": 1}


def test_set_plan_creates_pending_clip_rows_and_plans_the_asset(store):
    aid = planned(store)
    assert store.get_asset(aid).state == A.PLANNED
    assert store.get_asset(aid).plan == PLAN
    rows = store.clips(aid)
    assert [(c.index, c.count, c.filename, c.state) for c in rows] == [
        (1, 2, "IMG_1.part1of2.MOV", C.PENDING), (2, 2, "IMG_1.part2of2.MOV", C.PENDING)]


@pytest.mark.parametrize("path", [
    [A.PLANNED],  # cannot skip FETCHED
    [A.FETCHED, A.PROCESSING],  # cannot skip PLANNED
    [A.FETCHED, A.RELEASED],
    [A.PROCESSING],
])
def test_illegal_asset_jumps_are_refused(store, path):
    store.upsert_asset("a1", "x.MOV", 1, "video")
    with pytest.raises(IllegalTransition):
        for st in path:
            store.set_asset_state("a1", st)


def test_happy_path_requires_all_clips_confirmed_then_purged(store):
    aid = planned(store)
    store.set_asset_state(aid, A.PROCESSING)
    with pytest.raises(IllegalTransition):  # clips not confirmed yet
        store.set_asset_state(aid, A.CONFIRMED)
    for i in (1, 2):
        store.set_clip_state(aid, i, C.CUT, bytes=10, sha256="a" * 64, path=f"/s/{i}")
        store.set_clip_state(aid, i, C.UPLOADED, upload_ref=f"u{i}")
        store.set_clip_state(aid, i, C.CONFIRMED)
    store.set_asset_state(aid, A.CONFIRMED)
    with pytest.raises(IllegalTransition):  # clip files still on disk
        store.set_asset_state(aid, A.RELEASED)
    for i in (1, 2):
        store.set_clip_state(aid, i, C.PURGED)
    assert store.set_asset_state(aid, A.RELEASED).state == A.RELEASED


def test_a_clip_can_never_be_purged_before_it_is_confirmed(store):
    aid = planned(store)
    for st in (C.PURGED,):
        with pytest.raises(IllegalTransition):
            store.set_clip_state(aid, 1, st)
    store.set_clip_state(aid, 1, C.CUT, bytes=1, sha256="b" * 64, path="/s/1")
    store.set_clip_state(aid, 1, C.UPLOADED, upload_ref="u")
    with pytest.raises(IllegalTransition):
        store.set_clip_state(aid, 1, C.PURGED)


def test_a_failed_confirmation_can_send_a_clip_back_for_re_upload(store):
    aid = planned(store)
    store.set_clip_state(aid, 1, C.CUT, bytes=1, sha256="b" * 64, path="/s/1")
    store.set_clip_state(aid, 1, C.UPLOADED, upload_ref="u")
    assert store.set_clip_state(aid, 1, C.CUT).state == C.CUT


def test_failure_counts_and_retry_returns_to_planned(store):
    aid = planned(store)
    store.set_asset_state(aid, A.PROCESSING)
    row = store.set_asset_state(aid, A.FAILED, error="network down")
    assert (row.state, row.failures, row.last_error) == (A.FAILED, 1, "network down")
    assert store.retry(aid).state == A.PLANNED
    store.set_asset_state(aid, A.PROCESSING)
    assert store.set_asset_state(aid, A.FAILED, error="again").failures == 2


def test_a_plan_can_only_be_set_between_fetch_and_processing(store):
    store.upsert_asset("a1", "x.MOV", 1, "video")
    with pytest.raises(IllegalTransition):  # nothing local to plan from
        store.set_plan("a1", PLAN, ["x.MOV"])
    aid = planned(store, "a2")
    store.set_plan(aid, PLAN, ["IMG_1.part1of3.MOV", "IMG_1.part2of3.MOV", "IMG_1.part3of3.MOV"])  # re-plan is fine
    assert [c.filename for c in store.clips(aid)][-1] == "IMG_1.part3of3.MOV"
    store.set_asset_state(aid, A.PROCESSING)
    with pytest.raises(IllegalTransition):
        store.set_plan(aid, PLAN, ["IMG_1.MOV"])


def test_quarantine_is_left_only_by_retry(store):
    store.upsert_asset("q", "x.MOV", 1, "video")
    store.set_asset_state("q", A.QUARANTINED, error="gop too large")
    with pytest.raises(IllegalTransition):
        store.set_asset_state("q", A.FETCHED)
    assert store.retry("q").state == A.DISCOVERED  # no plan yet, so it starts over


def test_assets_in_state_orders_by_first_seen_and_limits(store):
    for aid in ("c", "a", "b"):
        store.upsert_asset(aid, f"{aid}.MOV", 1, "video")
    assert [r.asset_id for r in store.assets_in_state(A.DISCOVERED)] == ["c", "a", "b"]
    assert [r.asset_id for r in store.assets_in_state(A.DISCOVERED, limit=2)] == ["c", "a"]
    assert store.assets_in_state(A.PLANNED) == []


def test_state_survives_reopening_the_file(tmp_path):
    path = tmp_path / "state.db"
    s1 = StateStore(path)
    aid = planned(s1)
    s1.set_asset_state(aid, A.PROCESSING)
    s1.set_clip_state(aid, 1, C.CUT, bytes=7, sha256="c" * 64, path="/s/1")
    s1.close()
    s2 = StateStore(path)
    assert s2.get_asset(aid).state == A.PROCESSING
    row = s2.clips(aid)[0]
    assert (row.state, row.bytes, row.sha256, row.path) == (C.CUT, 7, "c" * 64, "/s/1")
    s2.close()


def test_every_transition_is_logged(store):
    aid = planned(store)
    store.set_asset_state(aid, A.PROCESSING)
    store.set_clip_state(aid, 1, C.CUT, bytes=1, sha256="d" * 64, path="/s/1")
    store.log(aid, "note", "hello")
    ev = store.events(aid)
    kinds = [e.kind for e in ev]
    assert "asset_state" in kinds and "clip_state" in kinds and kinds[-1] == "note"
    assert any("PLANNED" in e.detail and "PROCESSING" in e.detail for e in ev if e.kind == "asset_state")
    assert ev == sorted(ev, key=lambda e: e.ts)


def test_unknown_asset_raises_key_error(store):
    with pytest.raises(KeyError):
        store.set_asset_state("nope", A.FETCHED)
    assert store.get_asset("nope") is None


def test_update_meta_merges_keys_and_persists(store):
    store.upsert_asset("a1", "x.MOV", 1, "video", meta={"a": 1})
    assert store.update_meta("a1", b=2, a=3) == {"a": 3, "b": 2}
    assert store.get_asset("a1").meta == {"a": 3, "b": 2}
    with pytest.raises(KeyError):
        store.update_meta("nope", x=1)


def test_rediscovery_does_not_touch_the_updated_stamp(store):
    ticks = iter(range(1, 100))
    from lofbridge.state import StateStore as SS
    s2 = SS(":memory:", clock=lambda: float(next(ticks)))
    a = s2.upsert_asset("a1", "x.MOV", 1, "video")
    again = s2.upsert_asset("a1", "x.MOV", 1, "video")
    assert again.updated == a.updated  # backoff timers depend on this
    assert s2.upsert_asset("a1", "x.MOV", 2, "video").updated > a.updated  # a changed size is a real update


def test_a_clip_cannot_be_confirmed_before_it_was_uploaded(store):
    aid = planned(store)
    store.set_clip_state(aid, 1, C.CUT, bytes=1, sha256="b" * 64, path="/s/1")
    with pytest.raises(IllegalTransition):
        store.set_clip_state(aid, 1, C.CONFIRMED)


def test_the_transition_tables_are_exactly_the_ones_in_the_specification():
    """docs/SPEC.md section 8. Adding an edge must be a deliberate, reviewed change."""
    from lofbridge.state import ASSET_T, CLIP_T
    assert {k: set(v) for k, v in ASSET_T.items()} == {
        A.DISCOVERED: {A.FETCHED, A.FAILED, A.QUARANTINED},
        A.FETCHED: {A.PLANNED, A.FAILED, A.QUARANTINED},
        A.PLANNED: {A.PROCESSING, A.FAILED, A.QUARANTINED},
        A.PROCESSING: {A.CONFIRMED, A.FAILED, A.QUARANTINED},
        A.CONFIRMED: {A.RELEASED, A.FAILED},
        A.RELEASED: set(), A.FAILED: set(), A.QUARANTINED: set()}
    assert {k: set(v) for k, v in CLIP_T.items()} == {
        C.PENDING: {C.CUT},
        C.CUT: {C.CUT, C.UPLOADED, C.PENDING},
        C.UPLOADED: {C.CUT, C.CONFIRMED, C.PENDING},
        C.CONFIRMED: {C.PURGED},
        C.PURGED: set()}


@pytest.mark.xfail(strict=True, reason="OT-4: an asset with no clip rows passes the 'every clip confirmed' check")
def test_an_asset_without_clips_can_never_be_confirmed_or_released(store):
    store.upsert_asset("empty", "A.MOV", 1, "video")
    store.set_asset_state("empty", A.FETCHED)
    store.set_plan("empty", {"policy": "chunks", "clips": []}, [])
    store.set_asset_state("empty", A.PROCESSING)
    with pytest.raises(IllegalTransition):
        store.set_asset_state("empty", A.CONFIRMED)  # nothing was uploaded, so nothing may be released
