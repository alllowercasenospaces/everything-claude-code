"""The orchestrator: discover, fetch, plan, cut, upload, confirm, purge, release; resumable at every step.

Peak scratch use is the source plus one clip (two when a folder sink copies it onto the same volume), because each clip
is cut, uploaded, confirmed, withdrawn from the sink and purged before the next is cut. Nothing is deleted from the
user's library, and a clip file, in scratch or in a drop folder, is deleted only after its upload is confirmed.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import logging
import os
import re
import time
from dataclasses import dataclass, field
from hashlib import sha1
from pathlib import Path

from . import __version__
from .adapters.base import AdapterError, AssetRef, ClipMeta, Fetched, IntegrityError
from .config import Config, ConfigError
from .disk import NoRoom, ensure_room, free_near, scratch_need
from .manifest import build_manifest, validate_manifest
from .model import ClipResult, ClipSpec, Policy, SourceInfo, ToolInfo
from .naming import asset_tag, clip_creation_time, clip_filename, clip_metadata
from .plan import PlanError, passthrough_plan, plan_cuts, plan_from_dict
from .probe import ProbeError, facts_summary, stream_notes
from .split import SplitError, container_for, hash_file
from .state import AssetState as S
from .state import ClipState as C
from .state import IllegalTransition, StateStore

log = logging.getLogger("lofbridge")


class Quarantine(RuntimeError):
    """The asset needs a human: unsupported file, impossible plan, or a clip that fails verification."""


class ConfirmTimeout(RuntimeError):
    """The sink did not prove the upload within confirm.timeout_s. The clip is handed over again on the next try; the
    timeout counts against confirm.max_timeouts, not pipeline.max_failures."""


class Locked(RuntimeError):
    """Another run holds the lock."""


@contextlib.contextmanager
def run_lock(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    f = open(path, "a+")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        raise Locked(f"another lofbridge run holds {path}") from None
    try:
        f.seek(0)
        f.truncate()
        f.write(str(os.getpid()))
        f.flush()
        yield
    finally:
        fcntl.flock(f, fcntl.LOCK_UN)
        f.close()


@dataclass
class RunReport:
    discovered: int = 0
    processed: int = 0
    released: int = 0
    failed: int = 0
    quarantined: int = 0
    stopped: str = ""  # why the run ended early: "no room", "stop file", "limit"
    pull: str = ""  # what the source's puller did: "pulled", "nothing to pull", "failed", "held back: ..."
    notes: list[str] = field(default_factory=list)


def _safe(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", s)[:48] + "-" + sha1(s.encode()).hexdigest()[:8]


class Pipeline:
    def __init__(self, cfg: Config, store: StateStore, source, sink, engine, *, sleep=time.sleep, now=time.time) -> None:
        if cfg.confirm.required and not getattr(sink, "can_confirm", False):
            raise ConfigError("the sink cannot confirm uploads, so clips would never be released; "
                              "configure a confirm command, or set confirm.required to false and accept the risk")
        self.cfg, self.store, self.source, self.sink, self.engine = cfg, store, source, sink, engine
        self.paths = cfg.paths.resolve()
        self._sleep, self._now = sleep, now
        self._probe_cache: dict[str, tuple] = {}
        self._stop = False

    # ---- run ------------------------------------------------------------------------------------
    def request_stop(self) -> None:
        """Called from a signal handler: finish the current step, then end the run. State stays consistent."""
        self._stop = True

    def stop_requested(self) -> bool:
        return self._stop or self.paths["stop"].exists()

    def run_once(self, *, dry_run: bool = False, limit: int | None = None) -> RunReport:
        rep = RunReport()
        refs = list(self.source.discover())
        if dry_run:  # a dry run changes nothing, so it never starts the puller either
            rep.discovered = len(refs)
            rep.notes = [self._describe(r) for r in refs]
            return rep
        self._upsert(refs)
        if getattr(self.source, "pulls", False) and self._pull(rep):
            refs = list(self.source.discover())
            self._upsert(refs)
        rep.discovered = len(refs)
        cap = self.cfg.pipeline.batch_size if limit is None else limit
        for aid in self._queue():
            if self.stop_requested():
                rep.stopped = "stop file"
                break
            if cap and rep.processed >= cap:
                rep.stopped = "limit"
                break
            try:
                self.process_asset(aid)
            except NoRoom as e:
                rep.stopped = "no room"
                rep.notes.append(str(e))
                break
            rep.processed += 1
            state = self.store.get_asset(aid).state
            rep.released += state == S.RELEASED
            rep.failed += state == S.FAILED
            rep.quarantined += state == S.QUARANTINED
        return rep

    def _upsert(self, refs) -> None:
        for r in refs:
            if self._wanted(r):
                self.store.upsert_asset(r.asset_id, r.filename, r.size_bytes, r.kind, r.created_at, dict(r.meta))

    def _wanted(self, ref) -> bool:
        return ref.kind != "photo" or self.cfg.pipeline.include_photos

    # ---- the puller ---------------------------------------------------------------------------------
    PULLER_ALARM = 3  # failures in a row after which every run reports the puller as broken

    def _pull(self, rep: RunReport) -> bool:
        """Run the source's puller (icloudpd, for example) only when nothing local waits and free space is above the
        reserve. A puller that fails or has nothing to pull never stops the pass; failures in a row are counted and
        reported. True when new files may have arrived."""
        if self.stop_requested():  # `lofbridge stop` ends runs; a pull would start hours of new work
            rep.pull = "held back: a stop was requested"
            return False
        present = getattr(self.source, "present", None)
        local = [r for r in (present() if present else self.source.discover()) if self._wanted(r)]
        waiting = [r for r in local if self._waiting(r.asset_id)]
        if waiting:
            rep.pull = f"held back: {len(waiting)} file(s) wait in the source folder"
            return False
        target = getattr(self.source, "root", None) or self.paths["scratch"]
        free = free_near(target)
        if free < self.cfg.disk.reserve_bytes:
            rep.pull = f"held back: {free} bytes free, below disk.reserve_bytes {self.cfg.disk.reserve_bytes}"
            rep.notes.append(f"the puller was not started: {rep.pull[len('held back: '):]}")
            return False
        streak = self.store.get_value("puller", {"failures": 0})
        try:
            rep.pull = self.source.prepare() or "pulled"
        except AdapterError as e:
            n = int(streak.get("failures", 0)) + 1
            since = streak.get("since") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self._now()))
            self.store.set_value("puller", {"failures": n, "since": since, "last_error": str(e)})
            rep.pull = "failed"
            msg = f"the puller failed ({n} in a row since {since}): {e}"
            if n >= self.PULLER_ALARM:
                log.error("%s; local files are still processed, but nothing new arrives until it is fixed", msg)
            else:
                log.warning(msg)
            rep.notes.append(msg)
            return False
        if streak.get("failures"):
            self.store.set_value("puller", {"failures": 0})
        return rep.pull == "pulled"

    _BUSY = (S.DISCOVERED, S.FETCHED, S.PLANNED, S.PROCESSING, S.CONFIRMED)

    def _waiting(self, aid: str) -> bool:
        """A local file that is new or in progress. A FAILED asset waits for its backoff and does not hold the puller
        back; the disk reserve bounds what piles up meanwhile."""
        a = self.store.get_asset(aid)
        return a is None or a.state in self._BUSY

    def _within_budget(self, a) -> bool:
        timeouts = int(a.meta.get("confirm_timeouts", 0))  # each timeout also counts in a.failures, the full record
        return a.failures - timeouts < self.cfg.pipeline.max_failures and timeouts < self.cfg.confirm.max_timeouts

    def _queue(self) -> list[str]:
        ids = [a.asset_id for st in (S.PROCESSING, S.PLANNED, S.CONFIRMED, S.FETCHED, S.DISCOVERED)
               for a in self.store.assets_in_state(st)]
        back = self.cfg.pipeline.retry_backoff_s or (0,)
        for a in self.store.assets_in_state(S.FAILED):
            wait = back[min(max(a.failures, 1) - 1, len(back) - 1)]
            if self._within_budget(a) and self._now() - a.updated >= wait:
                self.store.retry(a.asset_id)
                ids.append(a.asset_id)
        return ids

    def _describe(self, ref: AssetRef) -> str:
        p = self.cfg.policy
        if ref.kind != "video" or ref.size_bytes < p.passthrough_below_bytes:
            plan = "upload as is"
        elif ref.size_bytes <= p.halves_up_to_bytes:
            plan = "cut in half"
        else:
            plan = f"cut into about {-(-ref.size_bytes // p.chunk_target_bytes)} clips"
        return f"{ref.filename} ({ref.size_bytes} bytes): {plan}"

    # ---- one asset --------------------------------------------------------------------------------
    def process_asset(self, aid: str) -> None:
        try:
            row = self.store.get_asset(aid)
            if row.state == S.DISCOVERED:
                self._fetch(row)
                row = self.store.get_asset(aid)
            if row.state == S.FETCHED:
                self._plan(row)
                row = self.store.get_asset(aid)
            if row.state == S.PLANNED:
                self.store.set_asset_state(aid, S.PROCESSING)
                row = self.store.get_asset(aid)
            if row.state == S.PROCESSING:
                self._clips(row)
                row = self.store.get_asset(aid)
            if row.state == S.CONFIRMED:
                self._release(row)
        except NoRoom:
            raise
        except (Quarantine, IntegrityError) as e:
            self._fail(aid, e, quarantine=True)
        except ConfirmTimeout as e:
            n = int(self.store.get_asset(aid).meta.get("confirm_timeouts", 0)) + 1
            self.store.update_meta(aid, confirm_timeouts=n)
            self._fail(aid, e)
        except (AdapterError, SplitError, ProbeError, OSError) as e:
            self._fail(aid, e)
        except Exception as e:  # a bug must not stop the batch; the event log keeps the traceback text
            log.exception("unexpected error for %s", aid)
            self._fail(aid, e)

    def _fail(self, aid: str, err: Exception, quarantine: bool = False) -> None:
        msg = f"{type(err).__name__}: {err}"
        log.warning("asset %s: %s", aid, msg)
        self._probe_cache.pop(aid, None)
        if quarantine:
            try:
                self.store.set_asset_state(aid, S.QUARANTINED, error=msg)
                return
            except IllegalTransition:
                pass
        try:
            self.store.set_asset_state(aid, S.FAILED, error=msg)
        except IllegalTransition:
            self.store.log(aid, "note", f"could not record failure: {msg}")

    def _note(self, aid: str, notes) -> None:
        """Keep each note once per asset, in the event log and for the manifest."""
        have = list(self.store.get_asset(aid).meta.get("notes", []))
        fresh = [n for n in notes if n not in have]
        if fresh:
            for n in fresh:
                log.info("asset %s: %s", aid, n)
                self.store.log(aid, "note", n)
            self.store.update_meta(aid, notes=have + fresh)

    def _ref(self, row) -> AssetRef:
        return AssetRef(row.asset_id, row.filename, row.size_bytes, row.kind, row.created_at, row.meta)

    def _passthrough(self, row) -> bool:
        return row.kind != "video" or row.size_bytes < self.cfg.policy.passthrough_below_bytes

    # ---- stages -----------------------------------------------------------------------------------
    def _fetch_with_room(self, row) -> Fetched:
        """S7: check free space for the original, one clip and the sink's drop copy, then fetch."""
        p, scratch = self.cfg.policy, self.paths["scratch"]
        scratch.mkdir(parents=True, exist_ok=True)
        passthrough = self._passthrough(row)
        need = scratch_need(row.size_bytes, p.clip_max_bytes, 1, passthrough) if self.source.uses_scratch \
            else (0 if passthrough else p.clip_max_bytes)
        need += self._drop_copy(row.size_bytes if passthrough else p.clip_max_bytes)
        ensure_room(scratch, need, self.cfg.disk.reserve_bytes)
        return self.source.fetch(self._ref(row), scratch)

    def _fetch(self, row) -> None:
        fetched = self._fetch_with_room(row)
        path = Path(fetched.path)
        if not path.is_file():
            raise AdapterError(f"fetch returned {path}, which is not a file")
        actual = path.stat().st_size
        if self.cfg.pipeline.require_size_match and row.size_bytes and actual != row.size_bytes:
            raise AdapterError(f"fetched {actual} bytes but the source announced {row.size_bytes}")
        digest, b2 = hash_file(path)
        self.store.update_meta(row.asset_id, local_path=str(path), local_owned=fetched.owned, sha256=digest,
                               blake2b=b2, size_actual=actual)
        self.store.set_asset_state(row.asset_id, S.FETCHED)

    def _drop_copy(self, nbytes: int) -> int:
        """Bytes the sink's own copy of a clip takes on the scratch volume: a folder sink that copies into a drop folder
        on the same device holds a second copy until the clip is confirmed and withdrawn."""
        copies_onto = getattr(self.sink, "copies_onto", None)
        return nbytes if copies_onto is not None and copies_onto(self.paths["scratch"]) else 0

    def _local(self, row) -> Path:
        path = Path(row.meta.get("local_path", ""))
        if path.is_file():
            return path
        if row.state == S.PROCESSING and row.meta.get("sha256"):
            return self._refetch(row)
        raise AdapterError(f"the local original {path} is missing; the asset will be fetched again")

    def _refetch(self, row) -> Path:
        """The original of an asset in progress is gone (scratch was cleared): fetch it again and keep the clips that
        are confirmed. The new copy must have the SHA-256 that the earlier clips were cut from."""
        fetched = self._fetch_with_room(row)
        path = Path(fetched.path)
        if not path.is_file():
            raise AdapterError(f"the local original is missing and a new fetch returned {path}, which is not a file")
        digest, _b2 = hash_file(path)
        if digest != row.meta["sha256"]:
            raise Quarantine(f"the original fetched again ({digest[:12]}) differs from the one the clips were cut from "
                             f"({row.meta['sha256'][:12]}); a human must look")
        self.store.update_meta(row.asset_id, local_path=str(path), local_owned=fetched.owned)
        self.store.log(row.asset_id, "note", "the local original was missing; fetched it again with the same SHA-256")
        self._probe_cache.pop(row.asset_id, None)
        return path

    def _probe(self, row):
        hit = self._probe_cache.get(row.asset_id)
        if hit is None:
            hit = self._probe_cache[row.asset_id] = self.engine.probe(self._local(row))
        return hit

    def _plan(self, row) -> None:
        aid, p = row.asset_id, self.cfg.policy
        try:
            self._local(row)
        except AdapterError:
            self.store.update_meta(aid, local_path="")
            raise
        if self._passthrough(row):
            plan = passthrough_plan(row.size_bytes)
        else:
            try:
                container_for(row.filename)
                index, facts = self._probe(row)
                plan = plan_cuts(index, row.size_bytes, p)
            except (PlanError, ValueError, SplitError) as e:
                raise Quarantine(str(e)) from e
            self.store.update_meta(aid, tags=facts.get("tags", {}), creation_time=facts.get("creation_time"),
                                   video=facts_summary(facts), duration=index.duration)
            self._note(aid, stream_notes(facts, copies_data_tracks=self.cfg.split.data_tracks))
        self.store.set_plan(aid, plan.to_dict(), self._clip_names(aid, row.filename, plan))

    def _clip_names(self, aid: str, filename: str, plan) -> list[str]:
        """Plain names, unless another asset already uses one of them (two years of IMG_0001.MOV): then every clip of
        this asset carries the asset's tag. The names are stored with the clip rows, so a resume never renames."""
        names = [clip_filename(filename, c.index, c.count) for c in plan.clips]
        if not any(self.store.clip_name_taken(n, aid) for n in names):
            return names
        names = [clip_filename(filename, c.index, c.count, tag=asset_tag(aid)) for c in plan.clips]
        if any(self.store.clip_name_taken(n, aid) for n in names):
            raise Quarantine(f"the clip names of {filename} are taken even with the asset's tag; a human must look")
        self._note(aid, [f"another asset already uses the name {filename}; its clips carry the tag {asset_tag(aid)}"])
        return names

    def _clips(self, row) -> None:
        for crow in self.store.clips(row.asset_id):
            while crow.state != C.PURGED:
                if self.stop_requested():
                    return
                row = self.store.get_asset(row.asset_id)
                if crow.state == C.PENDING:
                    self._cut(row, crow)
                elif crow.state == C.CUT:
                    self._upload(row, crow)
                elif crow.state == C.UPLOADED:
                    self._confirm(row, crow)
                elif crow.state == C.CONFIRMED:
                    self._purge(row, crow)
                crow = next(c for c in self.store.clips(row.asset_id) if c.index == crow.index)
        if all(c.state == C.PURGED for c in self.store.clips(row.asset_id)):
            self.store.set_asset_state(row.asset_id, S.CONFIRMED)

    def _clip_meta(self, row, crow) -> ClipMeta:
        extra = row.meta.get("clips", {}).get(str(crow.index), {})
        return ClipMeta(asset_id=row.asset_id, original_filename=row.filename, filename=crow.filename, index=crow.index,
                        count=crow.count, bytes=crow.bytes or 0, sha256=crow.sha256 or "",
                        creation_time=extra.get("creation_time"), blake2b=extra.get("blake2b", ""),
                        source_creation_time=row.meta.get("creation_time") or row.created_at)

    def _cut(self, row, crow) -> None:
        aid, local = row.asset_id, self._local(row)
        row = self.store.get_asset(aid)  # a fetch-again changes local_path
        if row.plan["policy"] == Policy.PASSTHROUGH.value:
            clips = {**row.meta.get("clips", {}), str(crow.index): {"blake2b": row.meta.get("blake2b", "")}}
            self.store.update_meta(aid, clips=clips)
            self.store.set_clip_state(aid, crow.index, C.CUT, bytes=row.meta["size_actual"], sha256=row.meta["sha256"],
                                      path=str(local))
            return
        spec = ClipSpec(**row.plan["clips"][crow.index - 1])
        clip_dir = self.paths["scratch"] / "clips" / _safe(aid)
        clip_need = int(spec.est_bytes * 1.05)
        ensure_room(self.paths["scratch"], clip_need + self._drop_copy(clip_need), self.cfg.disk.reserve_bytes)
        src_ct = row.meta.get("creation_time") or row.created_at
        ct = clip_creation_time(src_ct, spec.start, spec.index) if src_ct else None
        md = clip_metadata(row.meta.get("tags", {}), spec.start, spec.index) if self.cfg.split.set_clip_creation_time else {}
        res = self.engine.cut(local, spec, clip_dir, crow.filename, metadata=md, creation_time=ct)
        index, facts = self._probe(row)
        problems = self.engine.check(index, facts, clip_dir / crow.filename, spec)
        self._note(aid, getattr(self.engine, "last_warnings", None) or [])
        if problems:
            (clip_dir / crow.filename).unlink(missing_ok=True)
            raise Quarantine(f"clip {crow.index} of {crow.count} failed verification: " + "; ".join(problems))
        clips = {**row.meta.get("clips", {}), str(spec.index): {"first_pts": res.first_pts, "creation_time": ct,
                                                                 "blake2b": res.blake2b}}
        self.store.update_meta(aid, clips=clips)
        self.store.set_clip_state(aid, crow.index, C.CUT, bytes=res.bytes, sha256=res.sha256, path=str(clip_dir / crow.filename))

    def _upload(self, row, crow) -> None:
        path = Path(crow.path or "")
        if not path.is_file() or path.stat().st_size != crow.bytes:
            if row.plan["policy"] == Policy.PASSTHROUGH.value:
                if not path.is_file() and str(path) == row.meta.get("local_path"):  # the original itself is gone
                    local = self._local(row)  # fetched again, same SHA-256, or an error
                    self.store.set_clip_state(row.asset_id, crow.index, C.CUT, path=str(local))
                    return
                raise AdapterError(f"the original {path} changed or vanished before upload")
            self.store.set_clip_state(row.asset_id, crow.index, C.PENDING)  # cut it again
            return
        ref = self.sink.upload(path, self._clip_meta(row, crow))
        self.store.set_clip_state(row.asset_id, crow.index, C.UPLOADED, upload_ref=ref or "")

    def _confirm(self, row, crow) -> None:
        if not self.cfg.confirm.required:
            self.store.log(row.asset_id, "note", f"clip {crow.index}: confirm.required is false, trusting the upload")
            self.store.set_clip_state(row.asset_id, crow.index, C.CONFIRMED)
            return
        meta = self._clip_meta(row, crow)
        deadline = self._now() + self.cfg.confirm.timeout_s
        while True:
            if self.sink.confirm(crow.upload_ref or "", meta):
                self.store.set_clip_state(row.asset_id, crow.index, C.CONFIRMED)
                return
            if self.stop_requested():  # not a failure: the clip stays UPLOADED and is confirmed again on the next run
                self.store.log(row.asset_id, "note", f"clip {crow.index}: stop requested while waiting for confirmation")
                return
            if self._now() >= deadline:
                said = " ".join((getattr(self.sink, "last_answer", "") or "").split())[-300:]
                if said:
                    self.store.log(row.asset_id, "note", f"clip {crow.index}: the confirm command last said: {said}")
                self.store.set_clip_state(row.asset_id, crow.index, C.CUT)  # hand it over again on the next try
                raise ConfirmTimeout(f"clip {crow.index} of {crow.count} was not confirmed in "
                                     f"{self.cfg.confirm.timeout_s:.0f} s" + (f"; the confirm command last said: {said}"
                                                                              if said else ""))
            self._sleep(self.cfg.confirm.poll_s)

    def _purge(self, row, crow) -> None:
        """Only for a CONFIRMED clip: the sink withdraws its copy (when the confirmation was a proof, see _proven),
        then the scratch clip goes, then the clip is PURGED.
        Each step is safe to repeat, so a crash between two of them resumes here without error."""
        if crow.state != C.CONFIRMED:
            raise IllegalTransition(f"clip {crow.index} is {crow.state.value}, not CONFIRMED; nothing is removed")
        path = Path(crow.path or "")
        local = row.meta.get("local_path", "")
        withdraw = getattr(self.sink, "withdraw", None)
        if not self._proven():  # nothing proves that Ente holds the clip, so the copy it uploads from must stay
            withdraw = None
        if withdraw is not None:
            withdraw(crow.upload_ref or "", self._clip_meta(row, crow), keep=tuple(x for x in (local, crow.path) if x))
        # A passthrough clip IS the source; release() decides its fate. Whatever the records say, only a file inside
        # lofbridge's own clip folder is ever deleted here.
        if crow.path and str(path) != local and self.paths["scratch"] / "clips" in path.parents:
            path.unlink(missing_ok=True)
            with contextlib.suppress(OSError):
                path.parent.rmdir()
        self.store.set_clip_state(row.asset_id, crow.index, C.PURGED)

    def _proven(self) -> bool:
        """True when a CONFIRMED clip was confirmed by proof: confirm.required is on and the sink does not merely trust
        its own hand-over (the unsafe trust_handover). Only then may the sink's copy be withdrawn."""
        return self.cfg.confirm.required and not getattr(self.sink, "trust", False)

    def _release(self, row) -> None:
        self._write_manifest(row)
        self.source.release(self._ref(row), Fetched(row.meta.get("local_path", ""), bool(row.meta.get("local_owned"))))
        self._probe_cache.pop(row.asset_id, None)
        self.store.set_asset_state(row.asset_id, S.RELEASED)
        log.info("released %s", row.asset_id)

    def _write_manifest(self, row) -> None:
        plan = plan_from_dict(row.plan)
        extra = row.meta.get("clips", {})
        results = []
        for spec, crow in zip(plan.clips, self.store.clips(row.asset_id)):
            e = extra.get(str(spec.index), {})
            results.append(ClipResult(spec=spec, filename=crow.filename, bytes=crow.bytes or 0, sha256=crow.sha256 or "",
                                      first_pts=e.get("first_pts"), creation_time=e.get("creation_time")))
        src = SourceInfo(filename=row.filename, bytes=row.size_bytes, sha256=row.meta.get("sha256", ""),
                         duration=plan.duration, creation_time=row.meta.get("creation_time") or row.created_at,
                         asset_id=row.asset_id, video=row.meta.get("video", {}))
        m = build_manifest(src, plan, results, ToolInfo(version=__version__, ffmpeg=self.engine.version()), self.cfg.policy,
                           notes=row.meta.get("notes", []))
        problems = validate_manifest(m)
        if problems:
            m["warnings"] = problems
            log.error("manifest for %s has problems: %s", row.asset_id, problems)
        out = self.paths["manifests"]
        out.mkdir(parents=True, exist_ok=True)
        tmp = out / f".{_safe(row.asset_id)}.tmp"
        tmp.write_text(json.dumps(m, indent=2, sort_keys=True))
        os.replace(tmp, out / f"{_safe(row.asset_id)}.clipset.json")
