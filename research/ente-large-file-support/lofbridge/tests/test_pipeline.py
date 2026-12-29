"""Oracle for the pipeline: ordering, safety invariants, resume, disk guard, dry run."""
import json

import pytest
from fakes import Clock, FakeEngine, RecordingSink, make_cfg, write_file

from lofbridge.adapters.base import IntegrityError
from lofbridge.adapters.folder import FolderSource
from lofbridge.config import ConfigError, ConfirmConfig, DiskConfig, PipelineConfig
from lofbridge.manifest import validate_manifest
from lofbridge.pipeline import Locked, Pipeline, run_lock
from lofbridge.state import AssetState as A
from lofbridge.state import ClipState as C
from lofbridge.state import StateStore


def build(tmp_path, sizes, *, sink=None, cfg=None, engine=None, clock=None, **srcopts):
    root = tmp_path / "originals"
    for name, size in sizes.items():
        write_file(root / name, size)
    cfg = cfg or make_cfg(tmp_path)
    clock = clock or Clock()
    store = StateStore(":memory:", clock=clock.now)
    source = FolderSource(str(root), settle_seconds=0, **srcopts)
    sink = sink or RecordingSink(watch_dir=cfg.paths.resolve()["scratch"])
    engine = engine or FakeEngine()
    p = Pipeline(cfg, store, source, sink, engine, sleep=clock.sleep, now=clock.now)
    return p, store, source, sink, engine, root, clock


def scratch_files(p):
    s = p.paths["scratch"]
    return sorted(x.name for x in s.rglob("*") if x.is_file()) if s.exists() else []


def test_small_files_pass_through_untouched_and_are_released(tmp_path):
    p, store, _src, sink, engine, root, _ = build(tmp_path, {"IMG_1.MOV": 50_000, "IMG_2.HEIC": 20_000})
    rep = p.run_once()
    assert (rep.processed, rep.released, rep.failed) == (2, 2, 0)
    assert sorted(u[0] for u in sink.uploads) == ["IMG_1.MOV", "IMG_2.HEIC"]
    assert engine.cuts == [] and engine.probes == 0  # no ffmpeg work for files under the threshold
    assert (root / "IMG_1.MOV").exists() and (root / "IMG_2.HEIC").exists()  # originals are never deleted
    assert store.summary() == {"RELEASED": 2}
    assert len(list(p.paths["manifests"].glob("*.clipset.json"))) == 2


def test_big_video_is_cut_in_order_with_one_clip_on_disk_at_a_time(tmp_path):
    p, store, _src, sink, engine, root, _ = build(tmp_path, {"BIG.MOV": 250_000})
    rep = p.run_once()
    assert rep.released == 1
    names = [u[0] for u in sink.uploads]
    assert names == [f"BIG.part0{i}of03.MOV".replace("of03", f"of0{len(names)}") for i in range(1, len(names) + 1)]
    assert len(names) >= 3
    assert sink.max_clip_files_seen == 1  # streaming: the previous clip is purged before the next is cut
    assert scratch_files(p) == []  # no clip, no scratch copy left behind
    assert (root / "BIG.MOV").stat().st_size == 250_000
    manifest = json.loads(next(p.paths["manifests"].glob("*.clipset.json")).read_text())
    assert validate_manifest(manifest) == [] and "warnings" not in manifest
    assert [c["filename"] for c in manifest["clips"]] == names
    assert all(u[1] <= 100_000 for u in sink.uploads)  # every clip is within clip_max


def test_a_video_just_over_the_threshold_is_cut_in_half(tmp_path):
    p, _store, _src, sink, _engine, _root, _clock = build(tmp_path, {"HALF.MOV": 150_000})
    p.run_once()
    assert [u[0] for u in sink.uploads] == ["HALF.part01of02.MOV", "HALF.part02of02.MOV"]


def test_clip_capture_times_follow_the_timeline(tmp_path):
    p, store, _src, sink, engine, *_ = build(tmp_path, {"BIG.MOV": 250_000})
    p.run_once()
    first, second = engine.cuts[0], engine.cuts[1]
    assert first[2] == {"creation_time": "2026-12-01T09:00:00Z"}  # the first clip keeps the source's own time
    assert "com.apple.quicktime.creationdate" in second[2] and second[2]["creation_time"] > "2026-12-01T09:00:00Z"
    assert first[3] < second[3]  # increasing capture times, so Ente sorts the clips in order


def test_nothing_is_purged_or_released_until_ente_confirms(tmp_path):
    clock = Clock()
    sink = RecordingSink(confirms=(False,))
    p, store, _src, _s, engine, root, _ = build(tmp_path, {"BIG.MOV": 250_000}, sink=sink, clock=clock)
    rep = p.run_once()
    row = store.get_asset(store.assets_in_state(A.FAILED)[0].asset_id)
    assert (rep.failed, row.state) == (1, A.FAILED) and "not confirmed" in row.last_error
    clips = store.clips(row.asset_id)
    assert clips[0].state == C.CUT  # sent back for re-upload, never PURGED
    assert (p.paths["scratch"] / "clips").exists() and scratch_files(p)  # the clip file is still there
    assert clock.t >= 1_000_050  # it polled until the timeout


def test_failed_asset_retries_after_backoff_and_does_not_upload_a_confirmed_clip_twice(tmp_path):
    clock = Clock()
    sink = RecordingSink(confirms=(False, False, False, False, False, False, True))
    p, store, *_ = build(tmp_path, {"BIG.MOV": 250_000}, sink=sink, clock=clock)
    p.run_once()  # confirm times out for clip 1
    assert store.summary() == {"FAILED": 1}
    assert p.run_once().processed == 0  # backoff not elapsed yet
    clock.t += 301
    rep = p.run_once()
    assert rep.released == 1
    assert [u[0] for u in sink.uploads].count("BIG.part01of03.MOV") + [u[0] for u in sink.uploads].count("BIG.part01of02.MOV") == 2


def test_resume_after_a_crash_between_upload_and_confirm_confirms_without_uploading_again(tmp_path):
    sink = RecordingSink()
    sink.fail_confirm_with = RuntimeError("power cut")
    p, store, source, _s, engine, root, clock = build(tmp_path, {"A.MOV": 50_000}, sink=sink)
    p.run_once()
    row = store.assets_in_state(A.FAILED)[0]
    assert store.clips(row.asset_id)[0].state == C.UPLOADED  # upload happened; confirmation did not
    uploads_before = len(sink.uploads)
    sink.fail_confirm_with = None
    clock.t += 400
    p2 = Pipeline(p.cfg, store, source, sink, engine, sleep=clock.sleep, now=clock.now)
    assert p2.run_once().released == 1
    assert len(sink.uploads) == uploads_before  # no duplicate upload


def test_a_clip_that_fails_verification_quarantines_the_asset_and_is_not_uploaded(tmp_path):
    engine = FakeEngine()
    engine.problems = ["HDR or codec signalling differs from the source"]
    p, store, _src, sink, *_ = build(tmp_path, {"BIG.MOV": 250_000}, engine=engine)
    rep = p.run_once()
    assert (rep.quarantined, sink.uploads) == (1, [])
    row = store.assets_in_state(A.QUARANTINED)[0]
    assert "HDR" in row.last_error
    assert scratch_files(p) == []  # the bad clip was deleted


def test_dry_run_reports_policy_and_changes_nothing(tmp_path):
    p, store, _src, sink, engine, root, _ = build(tmp_path, {"IMG.MOV": 50_000, "HALF.MOV": 150_000, "BIG.MOV": 250_000})
    rep = p.run_once(dry_run=True)
    assert len(rep.notes) == 3 and any("cut in half" in n for n in rep.notes) and any("clips" in n for n in rep.notes)
    assert store.summary() == {} and sink.uploads == [] and not p.paths["scratch"].exists()


def test_the_disk_guard_stops_the_run_before_anything_changes(tmp_path):
    cfg = make_cfg(tmp_path, disk=DiskConfig(reserve_bytes=10**18))
    p, store, _src, sink, *_ = build(tmp_path, {"BIG.MOV": 250_000}, cfg=cfg)
    rep = p.run_once()
    assert rep.stopped == "no room" and sink.uploads == []
    assert store.summary() == {"DISCOVERED": 1}


def test_a_stop_file_pauses_the_run_between_assets(tmp_path):
    p, _store, *_rest = build(tmp_path, {"A.MOV": 10_000, "B.MOV": 10_000})
    stop = p.paths["stop"]
    stop.parent.mkdir(parents=True, exist_ok=True)
    stop.write_text("")
    rep = p.run_once()
    assert rep.stopped == "stop file" and rep.processed == 0


def test_batch_size_limits_assets_per_run(tmp_path):
    cfg = make_cfg(tmp_path, pipeline=PipelineConfig(batch_size=1))
    p, store, *_ = build(tmp_path, {"A.MOV": 10_000, "B.MOV": 10_000}, cfg=cfg)
    rep = p.run_once()
    assert (rep.processed, rep.stopped) == (1, "limit")
    assert store.summary() == {"RELEASED": 1, "DISCOVERED": 1}


def test_a_sink_that_cannot_confirm_is_refused_unless_the_risk_is_accepted(tmp_path):
    cfg = make_cfg(tmp_path)
    sink = RecordingSink()
    sink.can_confirm = False
    with pytest.raises(ConfigError):
        build(tmp_path, {"A.MOV": 1_000}, sink=sink, cfg=cfg)
    risky = make_cfg(tmp_path, confirm=ConfirmConfig(required=False))
    p, store, *_ = build(tmp_path / "z", {"A.MOV": 1_000}, sink=sink, cfg=risky)
    assert p.run_once().released == 1
    assert any("trusting the upload" in e.detail for e in store.events(store.assets_in_state(A.RELEASED)[0].asset_id))


def test_size_mismatch_after_fetch_fails_the_asset(tmp_path):
    p, store, source, *_ = build(tmp_path, {"A.MOV": 10_000})
    ref = next(iter(source.discover()))
    store.upsert_asset(ref.asset_id, ref.filename, ref.size_bytes + 5, ref.kind, None, dict(ref.meta))
    p.process_asset(ref.asset_id)
    assert store.get_asset(ref.asset_id).state == A.FAILED


def test_release_move_keeps_the_original_in_done_dir(tmp_path):
    done = tmp_path / "done"
    p, store, _src, sink, _e, root, _ = build(tmp_path, {"A.MOV": 10_000}, release="move", done_dir=str(done))
    p.run_once()
    assert not (root / "A.MOV").exists() and (done / "A.MOV").stat().st_size == 10_000


def test_the_run_lock_is_exclusive(tmp_path):
    lock = tmp_path / "run.lock"
    with run_lock(lock):
        with pytest.raises(Locked):
            with run_lock(lock):
                pass
    with run_lock(lock):  # released after the first block
        pass


def test_an_integrity_mismatch_quarantines_the_asset_and_keeps_every_file(tmp_path):
    sink = RecordingSink()
    sink.fail_confirm_with = IntegrityError("Ente holds a different file under this name")
    p, store, _src, _s, _e, root, _ = build(tmp_path, {"BIG.MOV": 250_000}, sink=sink)
    rep = p.run_once()
    assert (rep.quarantined, rep.failed, rep.released) == (1, 0, 0)
    row = store.assets_in_state(A.QUARANTINED)[0]
    assert "different file" in row.last_error
    assert (root / "BIG.MOV").exists()  # the original is untouched
    assert store.clips(row.asset_id)[0].state == C.UPLOADED  # never purged
    assert scratch_files(p)  # the clip stays on disk for a human to inspect
    assert p.run_once().processed == 0  # a quarantined asset is not retried by itself


def test_an_asset_that_keeps_failing_waits_for_a_manual_retry(tmp_path):
    clock = Clock()
    # Confirmation timeouts have a budget of their own (OT-2); here both budgets are 2.
    cfg = make_cfg(tmp_path, pipeline=PipelineConfig(batch_size=0, max_failures=2, retry_backoff_s=(1,)),
                   confirm=ConfirmConfig(required=True, timeout_s=50.0, poll_s=10.0, max_timeouts=2))
    p, store, *_ = build(tmp_path, {"BIG.MOV": 250_000}, sink=RecordingSink(confirms=(False,)), cfg=cfg, clock=clock)
    p.run_once()  # failure 1
    clock.t += 5
    assert p.run_once().processed == 1  # retried once the backoff has passed: failure 2
    clock.t += 100_000
    assert p.run_once().processed == 0  # two failures is the limit
    row = store.assets_in_state(A.FAILED)[0]
    assert row.failures == 2
    store.retry(row.asset_id)  # the owner says try again
    assert store.get_asset(row.asset_id).state != A.FAILED


def test_notes_about_what_the_cut_drops_are_kept_once_and_reach_the_manifest(tmp_path):
    engine = FakeEngine()
    engine.video_extra = {"side_data": ["DOVI configuration record"],
                          "dovi": {"dv_profile": 8, "dv_level": 9, "dv_bl_signal_compatibility_id": 4}}
    engine.extra_streams = [{"index": 2, "codec_type": "data", "codec_name": "none", "codec_tag_string": "mebx"}]
    engine.warnings = ["the clip lost 'Ambient viewing environment'; ffmpeg older than 7.0 drops this box"]
    p, store, *_ = build(tmp_path, {"BIG.MOV": 250_000}, engine=engine)
    assert p.run_once().released == 1
    row = store.assets_in_state(A.RELEASED)[0]
    notes = row.meta["notes"]
    assert len(notes) == 3 and len(set(notes)) == 3  # three clips each warned; each note is kept once
    assert any("Dolby Vision (profile 8, level 9, compatibility id 4)" in n for n in notes)
    assert any("1 data track(s) (mebx) are not copied" in n for n in notes)
    assert any("Ambient viewing environment" in n for n in notes)
    assert [e.detail for e in store.events(row.asset_id) if e.kind == "note"] == notes
    manifest = json.loads(next(p.paths["manifests"].glob("*.clipset.json")).read_text())
    assert manifest["notes"] == notes
    assert manifest["source"]["video"]["dolby_vision"]["dv_profile"] == 8  # the record a later tool could re-inject


def test_an_asset_without_anything_to_report_has_no_notes(tmp_path):
    p, store, *_ = build(tmp_path, {"BIG.MOV": 250_000})
    p.run_once()
    row = store.assets_in_state(A.RELEASED)[0]
    assert "notes" not in row.meta
    assert "notes" not in json.loads(next(p.paths["manifests"].glob("*.clipset.json")).read_text())


def test_purge_never_deletes_a_file_outside_the_clip_folder_even_when_the_records_disagree(tmp_path):
    """The original of a pass-through asset is its own clip. If the recorded paths ever differ in spelling (a symlink,
    a trailing slash, an edited database), purge must still leave the original alone."""
    from lofbridge.plan import passthrough_plan
    p, store, _src, _sink, _e, root, _ = build(tmp_path, {"small.MOV": 500})
    original = root / "small.MOV"
    store.upsert_asset("x", "small.MOV", 500, "video")
    store.update_meta("x", local_path=str(original.parent) + "/./small.MOV")  # same file, another spelling
    store.set_asset_state("x", A.FETCHED)
    store.set_plan("x", passthrough_plan(500).to_dict(), ["small.MOV"])
    store.set_asset_state("x", A.PROCESSING)
    store.set_clip_state("x", 1, C.CUT, bytes=500, sha256="s", path=str(original))
    store.set_clip_state("x", 1, C.UPLOADED)
    store.set_clip_state("x", 1, C.CONFIRMED)
    assert store.get_asset("x").meta["local_path"] != store.clips("x")[0].path
    p._purge(store.get_asset("x"), store.clips("x")[0])
    assert original.exists() and store.clips("x")[0].state == C.PURGED


def test_a_cut_clip_that_changed_on_disk_is_cut_again_not_uploaded(tmp_path):
    """Resume rule: a clip in CUT whose file is missing or changed is cut again (a power cut can leave a short file)."""
    from pathlib import Path
    sink = RecordingSink(confirms=(False,))  # the first run is never confirmed: the clip returns to CUT
    p, store, _src, _s, engine, _root, clock = build(tmp_path, {"A.MOV": 150_000}, sink=sink)
    p.run_once()
    row = store.assets_in_state(A.FAILED)[0]
    clip = store.clips(row.asset_id)[0]
    assert clip.state == C.CUT
    Path(clip.path).write_bytes(b"torn")
    sink.confirms, sink.confirm_calls = [True], 0
    clock.t += 400
    cuts_before = len(engine.cuts)
    assert p.run_once().released == 1
    assert len(engine.cuts) == cuts_before + 2  # clip 1 again, then clip 2
    assert all(size != len(b"torn") for _name, size, *_ in sink.uploads)


# ---- OT-1: the drop folder is cleared after confirmation, never before

def test_the_drop_folder_is_empty_again_after_release(tmp_path):
    from lofbridge.adapters.folder import FolderSink
    watch = tmp_path / "watch"
    p, _store, *_ = build(tmp_path, {"BIG.MOV": 250_000}, sink=FolderSink(str(watch), confirm_cmd=["true"]))
    assert p.run_once().released == 1
    assert [x.name for x in watch.iterdir()] == []  # RUNBOOK step 6; otherwise the Mac keeps a copy of every clip


@pytest.mark.parametrize("unproven", ["trust_handover", "confirm.required false"])
def test_an_unproven_confirmation_never_clears_the_drop_folder(tmp_path, unproven):
    """Without proof that Ente holds a clip, the watched copy is all the desktop app has to upload from."""
    from lofbridge.adapters.folder import FolderSink
    watch = tmp_path / "watch"
    if unproven == "trust_handover":
        sink, cfg = FolderSink(str(watch), trust_handover=True), make_cfg(tmp_path)
    else:
        sink, cfg = FolderSink(str(watch)), make_cfg(tmp_path, confirm=ConfirmConfig(required=False))
    p, store, *_ = build(tmp_path, {"BIG.MOV": 250_000, "SMALL.MOV": 20_000}, sink=sink, cfg=cfg)
    assert p.run_once().released == 2
    clips = [c for a in store.assets_in_state(A.RELEASED) for c in store.clips(a.asset_id)]
    assert len(clips) >= 4 and sorted(x.name for x in watch.iterdir()) == sorted(c.filename for c in clips)
    assert all((watch / c.filename).stat().st_size == c.bytes for c in clips)
    assert scratch_files(p) == []


def test_a_confirm_command_wins_over_trust_handover_so_the_proof_counts(tmp_path):
    from lofbridge.adapters.folder import FolderSink
    watch = tmp_path / "watch"
    p, _store, *_ = build(tmp_path, {"BIG.MOV": 250_000},
                          sink=FolderSink(str(watch), confirm_cmd=["true"], trust_handover=True))
    assert p.run_once().released == 1 and list(watch.iterdir()) == []


def test_withdraw_false_keeps_every_confirmed_clip_in_the_drop_folder(tmp_path):
    """The owner's choice (sink.withdraw: false): the copies stay, so Ente keeps them in their album."""
    from lofbridge.adapters import build_sink
    from lofbridge.adapters.base import AdapterError
    watch = tmp_path / "watch"
    sink = build_sink({"type": "folder", "dest": str(watch), "confirm_cmd": ["true"], "withdraw": False})
    p, store, *_ = build(tmp_path, {"BIG.MOV": 250_000, "SMALL.MOV": 20_000}, sink=sink)
    assert p.run_once().released == 2
    clips = [c for a in store.assets_in_state(A.RELEASED) for c in store.clips(a.asset_id)]
    assert sorted(x.name for x in watch.iterdir()) == sorted(c.filename for c in clips)
    assert all((watch / c.filename).stat().st_size == c.bytes for c in clips)
    assert scratch_files(p) == []  # lofbridge's own copies still go
    with pytest.raises(AdapterError, match="true or false"):  # a quoted "false" would read as true
        build_sink({"type": "folder", "dest": str(watch), "withdraw": "false"})


class _WatchSink:
    """A folder sink whose confirmation answers from a list, like RecordingSink."""

    @staticmethod
    def make(watch, confirms=(True,), **kw):
        from lofbridge.adapters.folder import FolderSink

        class S(FolderSink):
            def confirm(self, ref, clip):
                self.calls = getattr(self, "calls", 0) + 1
                return confirms[min(self.calls - 1, len(confirms) - 1)]
        return S(str(watch), confirm_cmd=["true"], **kw)


def test_a_drop_file_stays_while_its_clip_is_not_confirmed(tmp_path):
    watch = tmp_path / "watch"
    p, store, *_ = build(tmp_path, {"BIG.MOV": 250_000}, sink=_WatchSink.make(watch, confirms=(False,)))
    p.run_once()
    row = store.assets_in_state(A.FAILED)[0]
    first = store.clips(row.asset_id)[0]
    assert first.state != C.CONFIRMED and (watch / first.filename).stat().st_size == first.bytes
    with pytest.raises(Exception, match="not CONFIRMED"):
        p._purge(row, store.clips(row.asset_id)[0])  # purge refuses a clip that Ente has not confirmed
    assert (watch / first.filename).exists()


def test_withdraw_comes_before_the_scratch_delete_and_a_crash_between_them_resumes(tmp_path):
    from lofbridge.adapters.folder import FolderSink
    watch = tmp_path / "watch"

    class CrashingSink(FolderSink):
        crashes = 1

        def withdraw(self, ref, clip, *, keep=()):
            super().withdraw(ref, clip, keep=keep)
            if self.crashes:
                self.crashes -= 1
                raise RuntimeError("power cut after the drop file was removed")
    p, store, _src, _s, _e, _root, clock = build(tmp_path, {"BIG.MOV": 250_000},
                                                 sink=CrashingSink(str(watch), confirm_cmd=["true"]))
    p.run_once()
    row = store.assets_in_state(A.FAILED)[0]
    first = store.clips(row.asset_id)[0]
    assert first.state == C.CONFIRMED and not (watch / first.filename).exists()
    assert scratch_files(p)  # the scratch clip waits for the purge to finish
    clock.t += 400
    assert p.run_once().released == 1
    assert list(watch.iterdir()) == [] and scratch_files(p) == []


def test_the_disk_guard_counts_the_drop_copy_on_the_scratch_volume(tmp_path, monkeypatch):
    from lofbridge import disk
    monkeypatch.setattr(disk, "free_bytes", lambda path: 150_000)  # room for one clip of 100_000, not for two
    p, store, *_ = build(tmp_path / "copy", {"BIG.MOV": 250_000}, sink=_WatchSink.make(tmp_path / "copy" / "watch"))
    rep = p.run_once()
    assert rep.stopped == "no room" and store.summary() == {"DISCOVERED": 1}
    linked = _WatchSink.make(tmp_path / "link" / "watch", mode="hardlink")  # a hard link costs no second copy
    p, store, *_ = build(tmp_path / "link", {"BIG.MOV": 250_000}, sink=linked)
    assert p.run_once().released == 1


# ---- OT-2: a stop, a slow upload line and a broken confirm command

def test_a_stop_request_during_confirmation_is_not_a_failure_and_keeps_the_clip_uploaded(tmp_path):
    class StoppingSink(RecordingSink):
        def confirm(self, ref, clip):
            self.pipeline.request_stop()  # SIGTERM arrives while Ente is still taking the clip in
            return False
    sink = StoppingSink()
    p, store, *_ = build(tmp_path, {"A.MOV": 50_000}, sink=sink)
    sink.pipeline = p
    p.run_once()
    row = store.assets_in_state(A.PROCESSING, A.FAILED)[0]
    assert (row.state, row.failures) == (A.PROCESSING, 0)
    assert store.clips(row.asset_id)[0].state == C.UPLOADED  # SPEC 8: confirmed again, not uploaded again


def test_a_slow_upload_with_more_timeouts_than_max_failures_is_released_without_a_manual_retry(tmp_path):
    clock = Clock()
    polls = 6  # timeout_s 50 with poll_s 10: six answers per wait
    sink = RecordingSink(confirms=(False,) * (5 * polls) + (True,))  # five whole waits time out, then Ente has it
    p, store, *_ = build(tmp_path, {"A.MOV": 50_000}, sink=sink, clock=clock)
    for _ in range(10):
        p.run_once()
        clock.t += 10_000
    row = store.assets_in_state(A.RELEASED)[0]
    assert row.meta["confirm_timeouts"] == 5 and row.failures == 5 > p.cfg.pipeline.max_failures


def test_other_failures_still_use_the_failure_budget(tmp_path):
    from lofbridge.adapters.base import AdapterError
    clock = Clock()
    sink = RecordingSink()
    sink.fail_confirm_with = AdapterError("confirm command failed (3): cannot read the listing")
    p, store, *_ = build(tmp_path, {"A.MOV": 50_000}, sink=sink, clock=clock)
    for _ in range(5):
        p.run_once()
        clock.t += 10_000
    row = store.assets_in_state(A.FAILED)[0]
    assert row.failures == p.cfg.pipeline.max_failures and "confirm_timeouts" not in row.meta


def test_the_confirm_commands_last_answer_reaches_the_event_log_after_a_timeout(tmp_path):
    import sys
    from lofbridge.adapters.folder import FolderSink
    script = tmp_path / "confirm.py"
    script.write_text("import sys; print('No module named lofbridge', file=sys.stderr); sys.exit(1)")
    sink = FolderSink(str(tmp_path / "watch"), confirm_cmd=[sys.executable, str(script)])
    p, store, *_ = build(tmp_path, {"A.MOV": 5_000}, sink=sink)
    p.run_once()
    row = store.assets_in_state(A.FAILED)[0]
    assert any("No module named lofbridge" in e.detail for e in store.events(row.asset_id) if e.kind == "note")
    assert "No module named lofbridge" in row.last_error  # `lofbridge status` shows it too


# ---- OT-3: clips of same-named sources get distinct names

def test_two_sources_with_the_same_file_name_both_reach_ente(tmp_path):
    from lofbridge.adapters.folder import FolderSink
    sink = FolderSink(str(tmp_path / "watch"), trust_handover=True)
    p, _store, *_ = build(tmp_path, {"2021/IMG_0001.MOV": 250_000, "2022/IMG_0001.MOV": 260_000}, sink=sink)
    rep = p.run_once()
    assert (rep.released, rep.quarantined) == (2, 0)
    names = [c.filename for a in _store.assets_in_state(A.RELEASED) for c in _store.clips(a.asset_id)]
    assert len(names) == len(set(names))  # distinct in the album too, not only one after the other in the drop folder
    tagged = [n for n in names if "-" in n.split(".")[0]]
    assert tagged and all(n.startswith("IMG_0001-") for n in tagged) and len(tagged) < len(names)


def test_clip_names_are_stored_once_and_a_tagged_asset_keeps_its_names_on_resume(tmp_path):
    sink = RecordingSink(confirms=(False,))
    p, store, _src, _s, _e, _root, clock = build(tmp_path, {"2021/IMG_0001.MOV": 50_000, "2022/img_0001.mov": 60_000},
                                                 sink=sink)
    p.run_once()  # neither is confirmed: both FAILED with their clip rows in place
    first = {a.asset_id: [c.filename for c in store.clips(a.asset_id)] for a in store.assets_in_state(A.FAILED)}
    assert len(first) == 2 and len({n[0].lower() for n in first.values()}) == 2  # case is ignored, as on a Mac
    sink.confirms, sink.confirm_calls = [True], 0
    clock.t += 400
    assert p.run_once().released == 2
    assert {a.asset_id: [c.filename for c in store.clips(a.asset_id)] for a in store.assets_in_state(A.RELEASED)} == first
    assert sorted(u[0] for u in sink.uploads) == sorted(n for names in first.values() for n in names for _ in (1, 2))



# ---- OT-5: the puller never blocks local work, never piles up files, and never fails unnoticed

def _puller(tmp_path, code=0):
    """A prepare command whose exit code is read from a file, and that leaves a mark each time it runs."""
    import sys
    (tmp_path / "code").write_text(str(code))
    script = tmp_path / "pull.py"
    script.write_text("import pathlib, sys\n"
                      f"d = pathlib.Path({str(tmp_path)!r})\n"
                      "(d / 'runs').open('a').write('x')\n"
                      "sys.exit(int((d / 'code').read_text()))\n")
    return [sys.executable, str(script)]


def _pulls(tmp_path):
    return len((tmp_path / "runs").read_text()) if (tmp_path / "runs").exists() else 0


def test_a_waiting_asset_is_processed_although_the_puller_has_nothing_to_pull(tmp_path):
    sink = RecordingSink(confirms=(False,))
    p, store, _src, _s, _e, _root, clock = build(tmp_path, {"A.MOV": 50_000}, sink=sink,
                                                 prepare_cmd=_puller(tmp_path, 10))
    p.run_once()
    assert store.summary() == {"FAILED": 1} and _pulls(tmp_path) == 0  # A was new: the puller waited
    sink.confirms, sink.confirm_calls = [True], 0
    clock.t += 400
    rep = p.run_once()
    assert (rep.pull, rep.released) == ("nothing to pull", 1) and _pulls(tmp_path) == 1


def test_a_failing_puller_does_not_stop_the_pass_and_is_reported_until_it_works(tmp_path):
    sink = RecordingSink(confirms=(False,))
    p, store, _src, _s, _e, _root, clock = build(tmp_path, {"A.MOV": 50_000}, sink=sink,
                                                 prepare_cmd=_puller(tmp_path, 5))
    p.run_once()  # A is new, so the puller waits; A fails its confirmation
    sink.confirms, sink.confirm_calls = [False, False, False, False, False, False, True], 0
    notes = []
    for _ in range(3):
        clock.t += 10_000
        rep = p.run_once()
        notes += rep.notes
        assert rep.pull == "failed"
    assert store.summary() == {"RELEASED": 1}  # local work went on while the puller failed
    assert "3 in a row" in notes[-1] and store.get_value("puller")["failures"] == 3
    (tmp_path / "code").write_text("0")
    assert p.run_once().pull == "pulled" and store.get_value("puller")["failures"] == 0


def test_the_puller_does_not_start_while_files_wait_even_unsettled_ones(tmp_path):
    p, store, src, *_ = build(tmp_path, {"A.MOV": 10_000, "B.MOV": 10_000}, prepare_cmd=_puller(tmp_path),
                              cfg=make_cfg(tmp_path, pipeline=PipelineConfig(batch_size=1)))
    rep = p.run_once()
    assert rep.pull.startswith("held back: 2 file(s)") and _pulls(tmp_path) == 0 and rep.released == 1
    write_file(src.root / "C.MOV", 10_000, age_s=0)  # still being written: not discovered, but it waits all the same
    src.settle = 3600
    assert p.run_once().pull.startswith("held back: 2 file(s)")  # B (now processed) and C
    assert p.run_once().pull.startswith("held back: 1 file(s)") and _pulls(tmp_path) == 0
    src.settle = 0
    p.run_once()  # C is processed now
    assert p.run_once().pull == "pulled" and _pulls(tmp_path) == 1


def test_the_puller_does_not_start_below_the_disk_reserve(tmp_path, monkeypatch):
    from lofbridge import disk
    monkeypatch.setattr(disk, "free_bytes", lambda path: 10**9)
    cfg = make_cfg(tmp_path, disk=DiskConfig(reserve_bytes=2 * 10**9))
    p, store, *_ = build(tmp_path, {}, cfg=cfg, prepare_cmd=_puller(tmp_path))
    rep = p.run_once()
    assert rep.pull.startswith("held back: 1000000000 bytes free") and _pulls(tmp_path) == 0
    assert any("not started" in n for n in rep.notes)
    monkeypatch.setattr(disk, "free_bytes", lambda path: 3 * 10**9)
    assert p.run_once().pull == "pulled" and _pulls(tmp_path) == 1


def test_a_stop_request_holds_the_puller_back(tmp_path):
    """After `lofbridge stop` a run must not start a pull that can take hours and brings files nobody processes."""
    p, _store, *_ = build(tmp_path, {}, prepare_cmd=_puller(tmp_path))
    p.paths["stop"].parent.mkdir(parents=True, exist_ok=True)
    p.paths["stop"].write_text("")
    rep = p.run_once()
    assert rep.pull == "held back: a stop was requested" and _pulls(tmp_path) == 0
    p.paths["stop"].unlink()
    assert p.run_once().pull == "pulled" and _pulls(tmp_path) == 1


def test_a_dry_run_never_starts_the_puller(tmp_path):
    p, *_ = build(tmp_path, {}, prepare_cmd=_puller(tmp_path))
    p.run_once(dry_run=True)
    assert _pulls(tmp_path) == 0


# ---- OT-4: a lost scratch original is fetched again; the three folders stay apart

class _ClearingSink(RecordingSink):
    """Confirms everything; after the first confirmation it clears the scratch original and asks the run to stop."""

    def confirm(self, ref, clip):
        ok = super().confirm(ref, clip)
        if self.confirm_calls == 1:
            for f in (self.pipeline.paths["scratch"] / "source").rglob("*"):
                if f.is_file():
                    f.unlink()
            self.pipeline.request_stop()
        return ok


def test_a_lost_scratch_original_is_fetched_again_and_confirmed_clips_are_not_uploaded_twice(tmp_path):
    sink = _ClearingSink()
    p, store, *_ = build(tmp_path, {"BIG.MOV": 250_000}, sink=sink, copy_to_scratch=True)
    sink.pipeline = p
    p.run_once()
    row = store.assets_in_state(A.PROCESSING)[0]
    assert not list((p.paths["scratch"] / "source").rglob("*.MOV"))  # the original is gone mid-asset
    p._stop = False
    assert p.run_once().released == 1
    names = [u[0] for u in sink.uploads]
    assert len(names) == len(set(names)) == len(store.clips(row.asset_id))  # each clip handed over once
    assert any("fetched it again" in e.detail for e in store.events(row.asset_id))


def test_an_original_that_differs_when_fetched_again_quarantines_the_asset(tmp_path):
    sink = _ClearingSink()
    p, store, _src, _s, _e, root, _ = build(tmp_path, {"BIG.MOV": 250_000}, sink=sink, copy_to_scratch=True)
    sink.pipeline = p
    p.run_once()
    data = bytearray((root / "BIG.MOV").read_bytes())
    data[100] ^= 0xFF  # same size, other content
    (root / "BIG.MOV").write_bytes(bytes(data))
    p._stop = False
    p.run_once()
    row = store.assets_in_state(A.QUARANTINED)[0]
    assert "differs from the one the clips were cut from" in row.last_error
    assert store.clips(row.asset_id)[0].state == C.PURGED and store.clips(row.asset_id)[1].state == C.PENDING


def test_a_lost_pass_through_scratch_copy_is_fetched_again(tmp_path):
    from pathlib import Path
    sink = RecordingSink(confirms=(False,))
    p, store, _src, _s, _e, _root, clock = build(tmp_path, {"A.MOV": 50_000}, sink=sink, copy_to_scratch=True)
    p.run_once()
    row = store.assets_in_state(A.FAILED)[0]
    Path(row.meta["local_path"]).unlink()
    sink.confirms, sink.confirm_calls = [True], 0
    clock.t += 400
    assert p.run_once().released == 1
