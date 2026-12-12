#!/usr/bin/env python3
"""Break each safety rule on purpose and confirm that a test notices.

For every mutant the script copies the project to a temporary folder, changes one line of the library, runs a small
selection of tests there, and expects the run to fail. A mutant that no test notices "survives": the rule it breaks
is not guarded, and a test must be added. The real source tree is never touched.

    python3 kit/mutation_check.py                 # run every mutant (several minutes)
    python3 kit/mutation_check.py --list          # show the mutants and the rule each breaks
    python3 kit/mutation_check.py --only S1a,P1   # run a few
    python3 kit/mutation_check.py --verify-sources   # only check that every mutated line still exists

Exit codes: 0 all killed; 1 a mutant survived or a run ended in an unexpected state; 2 a mutant's line is stale.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

PIPE = "tests/test_pipeline.py"
FF = "tests/test_ffmpeg_integration.py"
VER = "tests/test_verify.py"
REC = "tests/test_recipes.py"
WPQ1 = "tests/test_icloudpd_pull.py"
DOC = ("tests/test_doctor.py", "tests/test_doctor_more.py")


@dataclass(frozen=True)
class Mutant:
    id: str
    rule: str  # the rule or invariant it breaks, in plain words (S1 to S11 are in docs/SPEC.md)
    file: str  # relative to src/lofbridge, or to the lofbridge folder when it starts with kit/
    old: str  # must occur exactly once
    new: str
    tests: tuple[str, ...]


MUTANTS: tuple[Mutant, ...] = (
    Mutant("S1a", "a clip is purged although the sink never confirmed it", "pipeline.py",
           '            if self.sink.confirm(crow.upload_ref or "", meta):', "            if True:", (PIPE,)),
    Mutant("S1b", "confirm.required is ignored and every upload is trusted", "pipeline.py",
           "        if not self.cfg.confirm.required:", "        if True:", (PIPE,)),
    Mutant("S1c", "a sink that cannot confirm is accepted", "pipeline.py",
           '        if cfg.confirm.required and not getattr(sink, "can_confirm", False):', "        if False:", (PIPE,)),
    Mutant("S2a", "purge deletes the user's original when the original is the clip", "pipeline.py",
           '        if crow.path and str(path) != local and self.paths["scratch"] / "clips" in path.parents:',
           "        if crow.path:", (PIPE,)),
    Mutant("S2f", "purge deletes a file outside lofbridge's own clip folder when the records disagree", "pipeline.py",
           '        if crow.path and str(path) != local and self.paths["scratch"] / "clips" in path.parents:',
           "        if crow.path and str(path) != local:", (PIPE,)),
    Mutant("S2b", "release deletes an original that lofbridge does not own", "adapters/folder.py",
           "        if fetched.owned:\n            Path(fetched.path).unlink(missing_ok=True)",
           "        if True:\n            Path(fetched.path).unlink(missing_ok=True)", ("tests/test_adapters.py", PIPE)),
    Mutant("S2c", "release moves the original although the mode is leave", "adapters/folder.py",
           '        if self.mode == "move":', "        if True:", ("tests/test_adapters.py",)),
    Mutant("S2d", "a folder that nothing fills may discard the owner's own files", "adapters/folder.py",
           '        if release == "discard" and not prepare_cmd:', "        if False:", ("tests/test_adapters.py",)),
    Mutant("S2e", "a changed file is discarded all the same", "adapters/folder.py",
           "            if src.is_file() and src.stat().st_size == ref.size_bytes:  # a file that changed since discovery stays",
           "            if src.is_file():", ("tests/test_adapters.py",)),
    Mutant("S3", "ffmpeg drops Apple's capture time and location on a cut", "split.py",
           '    movflags: str = "+use_metadata_tags"', '    movflags: str = ""', (FF,)),
    Mutant("S4a", "a clip cut one group of pictures late passes (start anchors off)", "verify.py",
           "    if s_sizes[:ANCHOR_PACKETS] != c_sizes[:ANCHOR_PACKETS]:", "    if False:", (VER, FF)),
    Mutant("S4b", "a clip cut one group of pictures early passes (end anchors off)", "verify.py",
           "    if s_sizes[-ANCHOR_PACKETS:] != c_sizes[-ANCHOR_PACKETS:]:", "    if False:", (VER, FF)),
    Mutant("S4c", "a clip with lost or repeated video packets passes", "verify.py",
           "    if v_clip != v_src:", "    if False:", (VER, FF)),
    Mutant("S4d", "a clip that lost its HDR signalling passes", "verify.py",
           "        if hdr_signature(facts) != hdr_signature(src_facts):", "        if False:", (VER, FF)),
    Mutant("S4g", "a lost Dolby Vision box never blocks, even when the owner asked for it to", "verify.py",
           '        (warnings if warnings is not None and on_signalling_loss == "warn" else problems).extend(losses)',
           "        (warnings if warnings is not None else problems).extend(losses)", (VER,)),
    Mutant("S4h", "lost signalling is not even reported", "verify.py",
           "        losses = signalling_losses(src_facts, facts)", "        losses = []", (VER,)),
    Mutant("S4i", "a lost or changed rotation passes", "probe.py",
           '"color_transfer", "color_primaries", "rotation")', '"color_transfer", "color_primaries")', (VER,)),
    Mutant("S11", "data tracks are copied by default and may leave broken Apple tracks in every clip", "split.py",
           "    data_tracks: bool = False", "    data_tracks: bool = True", ("tests/test_split.py",)),
    Mutant("S12", "stream notes and warnings are not kept for the manifest", "pipeline.py",
           '        self._note(aid, getattr(self.engine, "last_warnings", None) or [])', "        pass", (PIPE,)),
    Mutant("S4e", "a clip at or over the Ente cap passes", "verify.py",
           "    if size >= ente_cap_bytes:", "    if False:", (VER, FF)),
    Mutant("S4f", "a failed verification does not stop the upload", "pipeline.py",
           "        if problems:\n            (clip_dir / crow.filename).unlink(missing_ok=True)",
           "        if False:\n            (clip_dir / crow.filename).unlink(missing_ok=True)", (PIPE,)),
    Mutant("S5", "an integrity mismatch is retried instead of quarantined", "pipeline.py",
           "        except (Quarantine, IntegrityError) as e:", "        except Quarantine as e:", (PIPE,)),
    Mutant("S5b", "a confirm command's exit code 2 is not an integrity error", "adapters/folder.py",
           "            if p.returncode == 2:", "            if p.returncode == 99:", ("tests/test_adapters.py",)),
    Mutant("S6", "a clip already handed over is written again", "adapters/folder.py",
           "        if final.is_file() and final.stat().st_size == clip.bytes:", "        if False:",
           ("tests/test_adapters.py",)),
    Mutant("S7a", "the disk guard never refuses", "disk.py",
           "    if free < need_bytes + reserve_bytes:", "    if False:", ("tests/test_disk.py", PIPE)),
    Mutant("S7b", "the fetch does not check for room first", "pipeline.py",
           "        ensure_room(scratch, need, self.cfg.disk.reserve_bytes)\n", "", (PIPE,)),
    Mutant("S8", "two runs may hold the lock together", "pipeline.py",
           "        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)", "        fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)",
           (PIPE,)),
    Mutant("S9", "a fetched file of the wrong size is accepted", "pipeline.py",
           "        if self.cfg.pipeline.require_size_match and row.size_bytes and actual != row.size_bytes:",
           "        if False:", (PIPE,)),
    Mutant("S10", "the manifest is not written before the original is released", "pipeline.py",
           "        self._write_manifest(row)\n        self.source.release(", "        self.source.release(", (PIPE,)),
    Mutant("B1", "the batch limit is ignored", "pipeline.py",
           "            if cap and rep.processed >= cap:", "            if False:", (PIPE,)),
    Mutant("B2", "the stop file is ignored", "pipeline.py",
           '        return self._stop or self.paths["stop"].exists()', "        return self._stop", (PIPE,)),
    Mutant("B3", "failed assets are retried without waiting", "pipeline.py",
           "            if self._within_budget(a) and self._now() - a.updated >= wait:",
           "            if self._within_budget(a):", (PIPE,)),
    Mutant("B4", "failed assets are retried without limit", "pipeline.py",
           "            if self._within_budget(a) and self._now() - a.updated >= wait:",
           "            if self._now() - a.updated >= wait:", (PIPE,)),
    Mutant("O1", "confirmation timeouts are retried without limit", "pipeline.py",
           " and timeouts < self.cfg.confirm.max_timeouts", "", (PIPE,)),
    Mutant("O2", "confirmation timeouts use up the general failure budget, so a slow line parks the asset", "pipeline.py",
           "        return a.failures - timeouts < self.cfg.pipeline.max_failures",
           "        return a.failures < self.cfg.pipeline.max_failures", (PIPE,)),
    Mutant("O3", "a stop request during confirmation counts as a failure and sends the clip back", "pipeline.py",
           '"note", f"clip {crow.index}: stop requested while waiting for confirmation")\n                return',
           '"note", f"clip {crow.index}: stop requested while waiting for confirmation")\n'
           '                self.store.set_clip_state(row.asset_id, crow.index, C.CUT)\n'
           '                raise ConfirmTimeout("stopped")', (PIPE,)),
    Mutant("O4", "the confirm command's last answer is lost when a wait times out", "pipeline.py",
           "                if said:\n", "                if False:\n", (PIPE,)),
    Mutant("P1", "the two-second overlap is dropped", "plan.py",
           "        e = D if last else min(D, starts[i + 1] + params.overlap_seconds)",
           "        e = D if last else min(D, starts[i + 1])", ("tests/test_plan.py",)),
    Mutant("P2", "a file of exactly the halves limit is chunked, not halved", "plan.py",
           "    elif source_bytes <= params.halves_up_to_bytes:", "    elif source_bytes < params.halves_up_to_bytes:",
           ("tests/test_plan.py",)),
    Mutant("P3", "a file of exactly the pass-through size is cut", "plan.py",
           "    if source_bytes < params.passthrough_below_bytes:", "    if source_bytes <= params.passthrough_below_bytes:",
           ("tests/test_plan.py",)),
    Mutant("P4", "clips may exceed the chunk target", "plan.py",
           "            if index.cum_bytes(e) - index.cum_bytes(s) <= target:", "            if True:", ("tests/test_plan.py",)),
    Mutant("P5", "the clips leave a gap in the authoritative ranges", "plan.py",
           "        auth_end = D if last else starts[i + 1]", "        auth_end = D if last else starts[i + 1] + 1.0",
           ("tests/test_plan.py",)),
    Mutant("N1", "clip numbers lose their zero padding and sort wrongly", "naming.py",
           "    w = max(2, len(str(count)))", "    w = 1", ("tests/test_naming.py",)),
    Mutant("E1", "Ente confirmation ignores the hash", "confirm_ente.py",
           '        if i.get(hash_field) == hash_b64 and int(i.get(size_field) or -1) == size:',
           '        if int(i.get(size_field) or -1) == size:', ("tests/test_confirm_ente.py",)),
    Mutant("E2", "Ente confirmation ignores the stored size", "confirm_ente.py",
           '        if i.get(hash_field) == hash_b64 and int(i.get(size_field) or -1) == size:',
           '        if i.get(hash_field) == hash_b64:', ("tests/test_confirm_ente.py",)),
    Mutant("E3", "the stored-size formula is off by one byte per chunk", "confirm_ente.py",
           "    return n + 17 * -(-n // (4 * 1024 * 1024))", "    return n + 16 * -(-n // (4 * 1024 * 1024))",
           ("tests/test_confirm_ente.py",)),
    Mutant("J1", "join accepts a clip whose hash differs from the manifest", "join.py",
           '        if verify_hashes and hash_file(f)[0] != c["sha256"]:', "        if False:", ("tests/test_join.py",)),
    Mutant("J2", "join accepts a clip of the wrong size", "join.py",
           '        if not f.is_file() or f.stat().st_size != c["bytes"]:', "        if not f.is_file():", ("tests/test_join.py",)),
    Mutant("F2", "a file that is still being written counts as an original", "adapters/folder.py",
           "            if settled and self._now() - st.st_mtime < self.settle:", "            if False:",
           ("tests/test_adapters.py",)),
    Mutant("F3", "hidden files count as originals", "adapters/folder.py",
           'if not p.is_file() or name.startswith(".") or', "if not p.is_file() or False or", ("tests/test_adapters.py",)),
    Mutant("T1", "an asset may jump from processing to released", "state.py",
           "    AssetState.PROCESSING: {AssetState.CONFIRMED, AssetState.FAILED, AssetState.QUARANTINED},",
           "    AssetState.PROCESSING: {AssetState.CONFIRMED, AssetState.RELEASED, AssetState.FAILED, AssetState.QUARANTINED},",
           ("tests/test_state.py",)),
    Mutant("T2", "a clip may be confirmed without having been uploaded", "state.py",
           "    ClipState.CUT: {ClipState.CUT, ClipState.UPLOADED, ClipState.PENDING},",
           "    ClipState.CUT: {ClipState.CUT, ClipState.UPLOADED, ClipState.CONFIRMED, ClipState.PENDING},",
           ("tests/test_state.py",)),
    Mutant("E4", "the stored size rounds the chunk count down", "confirm_ente.py",
           "    return n + 17 * -(-n // (4 * 1024 * 1024))", "    return n + 17 * (n // (4 * 1024 * 1024))",
           ("tests/test_confirm_ente.py",)),
    Mutant("E5", "the hash is not the 64-byte BLAKE2b that Ente lists", "confirm_ente.py",
           "    h = hashlib.blake2b(digest_size=64)", "    h = hashlib.blake2b(digest_size=32)", ("tests/test_confirm_ente.py",)),
    Mutant("S6b", "a different file that already holds the clip's name in the drop folder is replaced", "adapters/folder.py",
           "        if final.exists():", "        if False:", ("tests/test_adapters.py",)),
    Mutant("S13", "split writes a one-clip result over its own source", "split.py",
           "    if final.resolve() == Path(src).resolve():", "    if False:", ("tests/test_split.py",)),
    Mutant("J3", "join overwrites an existing file, which may be the original", "join.py",
           "    if Path(out_path).exists():", "    if False:", ("tests/test_join.py",)),
    Mutant("A1", "a discover line may name a file outside the scratch folder", "adapters/command.py",
           '                if not _plain_name(o["filename"]):', "                if False:", ("tests/test_adapters.py",)),
    Mutant("R1", "the Photos fetch recipe builds and removes folders from an id that carries a path", "recipes/osxphotos_fetch.py",
           '    if not re.fullmatch(r"[A-Za-z0-9_-]+", a.uuid) or', "    if False or", ("tests/test_recipes.py",)),
    Mutant("E6", "a usage error of the confirm command reads as a mismatch", "confirm_ente.py",
           "        self.exit(3, ", "        self.exit(2, ", ("tests/test_confirm_ente.py",)),
    Mutant("S5c", "a command sink counts 'not yet' as confirmed", "adapters/command.py",
           "        if p.returncode == 1:\n            return False", "        if p.returncode == 1:\n            return True",
           ("tests/test_confirm_ente.py",)),
    Mutant("S5d", "a folder sink counts 'not yet' as confirmed", "adapters/folder.py",
           "            if p.returncode == 1:\n                return False", "            if p.returncode == 1:\n                return True",
           ("tests/test_adapters.py",)),
    Mutant("S1d", "a folder sink without a confirm command claims that it can confirm", "adapters/folder.py",
           "        self.can_confirm = bool(confirm_cmd) or trust_handover", "        self.can_confirm = True",
           ("tests/test_adapters.py",)),
    Mutant("T3", "a clip may be purged straight after the upload, before Ente confirmed it", "state.py",
           "    ClipState.UPLOADED: {ClipState.CUT, ClipState.CONFIRMED, ClipState.PENDING},",
           "    ClipState.UPLOADED: {ClipState.CUT, ClipState.CONFIRMED, ClipState.PURGED, ClipState.PENDING},",
           ("tests/test_state.py",)),
    Mutant("T4", "an asset is released while a clip is not yet purged", "state.py",
           "        if new_state == AssetState.RELEASED and not states <= {ClipState.PURGED}:", "        if False:",
           ("tests/test_state.py",)),
    Mutant("T5", "an asset counts as confirmed while a clip is not", "state.py",
           "        if new_state == AssetState.CONFIRMED and not states <= {ClipState.CONFIRMED, ClipState.PURGED}:",
           "        if False:", ("tests/test_state.py",)),
    Mutant("U1", "a clip file that changed on disk after the cut is uploaded all the same", "pipeline.py",
           "        if not path.is_file() or path.stat().st_size != crow.bytes:", "        if not path.is_file():", (PIPE,)),
    Mutant("C1", "confirmation is off by default", "config.py",
           "    required: bool = True  #", "    required: bool = False  #", ("tests/test_config.py", PIPE)),
    Mutant("C2", "a fetched file of the wrong size is accepted by default", "config.py",
           "    require_size_match: bool = True", "    require_size_match: bool = False", ("tests/test_config.py", PIPE)),
    Mutant("N2", "a clip name that another asset already uses is used again", "pipeline.py",
           "        if not any(self.store.clip_name_taken(n, aid) for n in names):\n            return names",
           "        if True:\n            return names", (PIPE,)),
    Mutant("N3", "the taken-name check minds letter case, which the Mac's file system ignores", "state.py",
           "WHERE lower(filename)=lower(?) AND", "WHERE filename=? AND", (PIPE,)),
    Mutant("Q1", "the puller starts while local files still wait, so the incoming folder piles up", "pipeline.py",
           "        if waiting:\n", "        if False:\n", (PIPE,)),
    Mutant("Q2", "the puller starts although free space is below the reserve", "pipeline.py",
           "        if free < self.cfg.disk.reserve_bytes:", "        if False:", (PIPE,)),
    Mutant("Q3", "a failing puller stops the pass, so waiting assets are never taken up", "pipeline.py",
           '            rep.pull = "failed"', "            raise", (PIPE,)),
    Mutant("Q4", "a puller with nothing to pull counts as failed", "adapters/folder.py",
           "        if p.returncode == PULL_NOTHING:", "        if False:", ("tests/test_adapters.py", PIPE)),
    Mutant("Q5", "a ~ in a command argument is passed on literally", "adapters/base.py",
           "        argv = [_home(a).format_map(", "        argv = [a.format_map(", ("tests/test_adapters.py",)),
    Mutant("Q6", "files still being written do not hold the puller back", "adapters/folder.py",
           "        return list(self._scan(settled=False))", "        return list(self._scan(settled=True))",
           ("tests/test_adapters.py", PIPE)),
    Mutant("Q7", "repeated puller failures are not counted", "pipeline.py",
           '            n = int(streak.get("failures", 0)) + 1', "            n = 1", (PIPE,)),
    Mutant("R2", "icloudpd_pull advances the window after a failed pull", "recipes/icloudpd_pull.py",
           "    if p.returncode != 0:\n", "    if False:\n", (WPQ1,)),
    Mutant("R3", "icloudpd_pull pulls the newest days, which may still be uploading from the phone",
           "recipes/icloudpd_pull.py", "today - timedelta(days=a.lag_days))", "today)", (WPQ1,)),
    Mutant("R4", "icloudpd_pull passes a value that icloudpd could read as an option", "recipes/icloudpd_pull.py",
           '        if not value or value.startswith("-"):', "        if False:", (REC,)),
    Mutant("R5", "icloudpd may wait for a password on a terminal that nobody watches", "recipes/icloudpd_pull.py",
           "        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, timeout=a.max_seconds)",
           "        p = subprocess.run(cmd, timeout=a.max_seconds)", (REC,)),
    Mutant("R7", "icloudpd_pull lets icloudpd run without a time limit, so only its caller's timeout ends the pull "
           "and icloudpd runs on as an orphan", "recipes/icloudpd_pull.py",
           "stdin=subprocess.DEVNULL, timeout=a.max_seconds)", "stdin=subprocess.DEVNULL)", (WPQ1,)),
    Mutant("R6", "icloudpd_pull leaves ~ unexpanded", "recipes/icloudpd_pull.py",
           "    return Path(path).expanduser()", "    return Path(path)", (WPQ1,)),
    Mutant("D1", "doctor passes a confirm command whose Python cannot import lofbridge", "doctor.py",
           "        if p.returncode != 0:\n", "        if False:\n", DOC),
    Mutant("D2", "doctor passes an ffmpeg whose stream copy drops Apple's capture time", "doctor.py",
           "    if APPLE_KEY in {k.lower() for k in tags}:", "    if True:", DOC),
    Mutant("D3", "doctor passes a disk below the reserve", "doctor.py",
           "    if free < reserve:", "    if False:", DOC),
    Mutant("D4", "doctor passes a configuration that can never confirm", "doctor.py",
           "    if not cmd:\n", "    if False:\n", DOC),
    Mutant("T6", "an asset without clips can be confirmed and released", "state.py",
           "        if new_state in (AssetState.CONFIRMED, AssetState.RELEASED) and not states:", "        if False:",
           ("tests/test_state.py",)),
    Mutant("L1", "an original fetched again with other content is cut and uploaded", "pipeline.py",
           '        if digest != row.meta["sha256"]:', "        if False:", (PIPE,)),
    Mutant("L2", "a lost original of an asset in progress is never fetched again", "pipeline.py",
           '        if row.state == S.PROCESSING and row.meta.get("sha256"):', "        if False:", (PIPE,)),
    Mutant("L3", "a drop folder or scratch inside the source folder is accepted", "cli.py",
           "            if x == y or x in y.parents or y in x.parents:", "            if False:", ("tests/test_cli.py",)),
    Mutant("K1", "the build loop accepts a package whose code names the test machinery", "kit/qwen_loop.py",
           "                if hits:\n", "                if False:\n", ("tests/test_kit_loop.py",)),
    Mutant("K2", "the build loop runs the oracle beside ignored files that git does not show", "kit/qwen_loop.py",
           "            clean_ignored(repo, work, a.status_dir)\n", "", ("tests/test_kit_loop.py",)),
    Mutant("W1", "the drop file is removed straight after the upload, before Ente confirmed the clip", "pipeline.py",
           '        self.store.set_clip_state(row.asset_id, crow.index, C.UPLOADED, upload_ref=ref or "")',
           '        self.sink.withdraw(ref or "", self._clip_meta(row, crow))\n'
           '        self.store.set_clip_state(row.asset_id, crow.index, C.UPLOADED, upload_ref=ref or "")', (PIPE,)),
    Mutant("W2", "purge runs for a clip that is not CONFIRMED", "pipeline.py",
           "        if crow.state != C.CONFIRMED:", "        if False:", (PIPE,)),
    Mutant("W3", "the folder sink withdraws a drop file whose size differs from the clip's", "adapters/folder.py",
           "        if final.is_file() and st.st_size == clip.bytes:", "        if final.is_file():",
           ("tests/test_adapters.py",)),
    Mutant("W4", "the folder sink withdraws a path it was told to keep (the original)", "adapters/folder.py",
           "        if any(final.resolve() == Path(k).resolve() for k in keep):", "        if False:",
           ("tests/test_adapters.py",)),
    Mutant("W5", "the disk guard ignores the drop copy on the scratch volume", "pipeline.py",
           '        return nbytes if copies_onto is not None and copies_onto(self.paths["scratch"]) else 0',
           "        return 0", (PIPE,)),
    Mutant("W7", "the drop copy is withdrawn although nothing proved that Ente holds the clip", "pipeline.py",
           "        if not self._proven():  # nothing proves", "        if False:  # nothing proves", (PIPE,)),
    Mutant("W8", "sink.withdraw: false is ignored and the drop copies are deleted anyway", "adapters/folder.py",
           "        if not self.withdraws:  # the owner keeps", "        if False:  # the owner keeps", (PIPE,)),
    Mutant("D9", "doctor calls a machine ready although the drop folder lies inside the source folder",
           "doctor.py", "        check_folders(env.cfg)\n", "        pass\n", DOC),
    Mutant("P9", "the puller starts although a stop was requested", "pipeline.py",
           "        if self.stop_requested():  # `lofbridge stop` ends runs;", "        if False:  # `lofbridge stop` ends runs;",
           (PIPE,)),
    Mutant("W6", "the scratch clip is purged but the drop copy is never withdrawn", "pipeline.py",
           "        if withdraw is not None:\n            withdraw(", "        if False:\n            withdraw(", (PIPE,)),
)

# Not mutated on purpose: the ".icloud" suffix test in FolderSource.discover is redundant with the extension filter
# (an equivalent mutant), so no test can tell it apart.
RUN_TIMEOUT_S = 240


def source_path(root: Path, m: Mutant) -> Path:
    return root / m.file if m.file.startswith("kit/") else root / "src" / "lofbridge" / m.file


def run_tests(workdir: Path, tests: tuple[str, ...]) -> tuple[str, str]:
    """("killed" | "survived" | "error" | "timeout", the first failing test or a reason)."""
    cmd = [sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "-rf", *tests]
    try:
        # No bytecode cache: two mutants of one file can have the same size within the same second, and Python would
        # then run the previous mutant's cached code.
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        p = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True, timeout=RUN_TIMEOUT_S, env=env)
    except subprocess.TimeoutExpired:
        return "timeout", f"no result in {RUN_TIMEOUT_S} s (a hang counts as noticed)"
    out = p.stdout + p.stderr
    if p.returncode == 0:
        return "survived", ""
    if p.returncode == 1:
        first = next((ln[7:].split(" - ")[0] for ln in out.splitlines() if ln.startswith("FAILED ")), "a test failed")
        return "killed", first
    tail = " | ".join(out.strip().splitlines()[-3:])
    return "error", f"pytest exit {p.returncode}: {tail}"


def stale(root: Path, mutants) -> list[str]:
    bad = []
    for m in mutants:
        text = source_path(root, m).read_text()
        n = text.count(m.old)
        if n != 1:
            bad.append(f"{m.id}: {m.file} has {n} copies of the mutated text (need exactly 1)")
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=str(Path(__file__).resolve().parents[1]), help="the lofbridge folder")
    ap.add_argument("--only", default="", help="comma-separated mutant ids")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--verify-sources", action="store_true", help="only check that every mutated line exists once")
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    wanted = {x for x in a.only.split(",") if x}
    chosen = [m for m in MUTANTS if not wanted or m.id in wanted]
    unknown = wanted - {m.id for m in MUTANTS}
    if unknown:
        print("unknown mutant ids: " + ", ".join(sorted(unknown)), file=sys.stderr)
        return 2
    if a.list:
        for m in chosen:
            print(f"{m.id:5} {m.file:22} {m.rule}")
        return 0
    problems = stale(root, chosen)
    if problems:
        print("stale mutants; update kit/mutation_check.py:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 2
    if a.verify_sources:
        print(f"{len(chosen)} mutants, every mutated line found once")
        return 0
    results: list[tuple[Mutant, str, str]] = []
    with tempfile.TemporaryDirectory(prefix="lofbridge-mutants-") as tmp:
        work = Path(tmp) / "work"
        shutil.copytree(root, work, ignore=shutil.ignore_patterns(".git", "__pycache__", "STATUS", "*.egg-info", ".pytest_cache"))
        for m in chosen:
            target = source_path(work, m)
            original = target.read_text()
            target.write_text(original.replace(m.old, m.new))
            try:
                status, detail = run_tests(work, m.tests)
            finally:
                target.write_text(original)
            results.append((m, status, detail))
            print(f"{m.id:5} {status.upper():9} {m.rule}" + (f"\n        by {detail}" if detail else ""), flush=True)
    counts = {s: sum(1 for _, st, _ in results if st == s) for s in ("killed", "timeout", "survived", "error")}
    print(f"\n{len(results)} mutants: {counts['killed']} killed, {counts['timeout']} timed out, "
          f"{counts['survived']} survived, {counts['error']} errors")
    return 0 if counts["survived"] == 0 and counts["error"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
