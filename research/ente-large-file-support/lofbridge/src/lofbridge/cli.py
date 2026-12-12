"""Command line: plan and split a single file, run the pipeline, inspect and steer it."""
from __future__ import annotations

import argparse
import json
import logging
import logging.handlers
import signal
import sys
import time
from pathlib import Path

from . import __version__
from .adapters import AdapterError, build_sink, build_source
from .config import Config, ConfigError, load_config, to_plain
from .engine import FfmpegEngine
from .launchd import POWER_ADVICE, install_script, render_plist
from .manifest import build_manifest, validate_manifest
from .model import SourceInfo, ToolInfo
from .naming import clip_creation_time, clip_filename, clip_metadata
from .pipeline import Locked, Pipeline, run_lock
from .plan import PlanError, plan_cuts
from .probe import ProbeError, facts_summary, stream_notes
from .split import SplitError, container_for, hash_file
from .state import AssetState, StateStore


def _cfg(args) -> Config:
    return load_config(args.config) if getattr(args, "config", None) else load_config()


def _setup_logging(cfg: Config, verbose: bool) -> None:
    paths = cfg.paths.resolve()
    paths["logs"].mkdir(parents=True, exist_ok=True)
    handlers = [logging.StreamHandler(sys.stderr)]
    logfile = Path(cfg.logging.file).expanduser() if cfg.logging.file else paths["logs"] / "lofbridge.log"
    handlers.append(logging.handlers.RotatingFileHandler(logfile, maxBytes=5_000_000, backupCount=5))
    logging.basicConfig(level=logging.DEBUG if verbose else getattr(logging, cfg.logging.level.upper(), logging.INFO),
                        format="%(asctime)s %(levelname)s %(message)s", handlers=handlers, force=True)


def _fmt_plan(plan) -> str:
    rows = [f"policy {plan.policy.value} (size called for {plan.policy_requested.value}); "
            f"{len(plan.clips)} clip(s); duration {plan.duration:.2f} s; source {plan.source_bytes} bytes"]
    for c in plan.clips:
        rows.append(f"  clip {c.index}/{c.count}: start {c.start:.3f}  end {c.end:.3f}  authoritative to {c.auth_end:.3f}"
                    f"  about {c.est_bytes} bytes  overlap {c.overlap_with_next:.3f} s")
    return "\n".join(rows)


def cmd_plan(args) -> int:
    cfg = _cfg(args)
    engine = FfmpegEngine(cfg)
    src = Path(args.file)
    size = src.stat().st_size
    try:
        index, _facts = engine.probe(src)
        plan = plan_cuts(index, size, cfg.policy)
    except (ProbeError, PlanError, ValueError) as e:
        print(f"cannot plan {src.name}: {e}", file=sys.stderr)
        return 2
    print(json.dumps(plan.to_dict(), indent=2) if args.json else _fmt_plan(plan))
    return 0


def cmd_split(args) -> int:
    """One-shot and stateless: cut a file into verified clips plus a manifest. Upload them any way you like."""
    cfg = _cfg(args)
    engine = FfmpegEngine(cfg)
    src, out = Path(args.file), Path(args.out)
    size = src.stat().st_size
    try:
        container_for(src.name)
        index, facts = engine.probe(src)
        plan = plan_cuts(index, size, cfg.policy)
    except (ProbeError, PlanError, SplitError, ValueError) as e:
        print(f"cannot split {src.name}: {e}", file=sys.stderr)
        return 2
    print(_fmt_plan(plan))
    notes = stream_notes(facts, copies_data_tracks=cfg.split.data_tracks)
    for n in notes:
        print(f"  note: {n}")
    if args.dry_run:
        return 0
    results, bad = [], False
    for spec in plan.clips:
        name = clip_filename(src.name, spec.index, spec.count)
        ct = clip_creation_time(facts.get("creation_time"), spec.start, spec.index) if facts.get("creation_time") else None
        md = clip_metadata(facts.get("tags", {}), spec.start, spec.index) if cfg.split.set_clip_creation_time else {}
        try:
            res = engine.cut(src, spec, out, name, metadata=md, creation_time=ct)
        except SplitError as e:
            print(f"cannot split {src.name}: {e}", file=sys.stderr)
            return 2
        problems = engine.check(index, facts, out / name, spec)
        for w in engine.last_warnings:
            if f"note: {w}" not in notes:
                notes.append(w)
                print(f"  note: {w}")
        print(f"  {name}: {res.bytes} bytes  " + ("OK" if not problems else "PROBLEMS: " + "; ".join(problems)))
        bad |= bool(problems)
        results.append(res)
    sha, _b2 = hash_file(src)
    info = SourceInfo(filename=src.name, bytes=size, sha256=sha, duration=plan.duration,
                      creation_time=facts.get("creation_time"), video=facts_summary(facts))
    manifest = build_manifest(info, plan, results, ToolInfo(version=__version__, ffmpeg=engine.version()), cfg.policy,
                              notes=notes)
    manifest_problems = validate_manifest(manifest)
    (out / f"{src.name}.clipset.json").write_text(json.dumps(manifest, indent=2, sort_keys=True))
    for p in manifest_problems:
        print(f"  manifest: {p}", file=sys.stderr)
    return 1 if bad or manifest_problems else 0


def cmd_join(args) -> int:
    """Rebuild one file from its clips and manifest; with --compare, prove it equals the source packet for packet."""
    from .join import JoinError, join_clips
    from .packets import payload_packets
    cfg = _cfg(args)
    manifest = json.loads(Path(args.manifest).read_text())
    try:
        rep = join_clips(manifest, args.dir or Path(args.manifest).parent, args.out, ffmpeg=cfg.split.ffmpeg,
                         ffprobe=cfg.split.ffprobe)
    except JoinError as e:
        print(f"cannot join: {e}", file=sys.stderr)
        return 2
    print(f"joined {rep.clips} clip(s) into {rep.out}: {rep.duration:.3f} s (source {rep.source_duration:.3f} s)")
    if args.compare:
        same = payload_packets(args.compare, ffmpeg=cfg.split.ffmpeg, ffprobe=cfg.split.ffprobe) == \
            payload_packets(args.out, ffmpeg=cfg.split.ffmpeg, ffprobe=cfg.split.ffprobe)
        print("every packet equals the source" if same else "PACKETS DIFFER from the source", file=sys.stderr if not same else sys.stdout)
        return 0 if same else 1
    return 0


def check_folders(cfg: Config) -> None:
    """The scratch folder, a folder sink's drop folder and a folder source's root must be separate: a drop folder or
    scratch inside a scanned source makes every clip a new source, and a source inside the drop folder is uploaded raw."""
    paths = cfg.paths.resolve()
    named = {"paths.scratch_dir": paths["scratch"]}
    if cfg.sink.get("type", "folder") == "folder" and cfg.sink.get("dest"):
        named["sink.dest"] = Path(cfg.sink["dest"]).expanduser()
    if cfg.source.get("type", "folder") == "folder" and cfg.source.get("root"):
        named["source.root"] = Path(cfg.source["root"]).expanduser()
    full = {k: Path(v).resolve() for k, v in named.items()}
    keys = sorted(full)
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            x, y = full[a], full[b]
            if x == y or x in y.parents or y in x.parents:
                raise ConfigError(f"{a} ({named[a]}) and {b} ({named[b]}) overlap; one lies inside the other. Use "
                                  "three separate folders")


def build_pipeline(cfg: Config, store: StateStore | None = None) -> Pipeline:
    check_folders(cfg)
    paths = cfg.paths.resolve()
    paths["state_dir"].mkdir(parents=True, exist_ok=True)
    store = store or StateStore(paths["db"])
    return Pipeline(cfg, store, build_source(cfg.source), build_sink(cfg.sink), FfmpegEngine(cfg))


def cmd_run(args) -> int:
    cfg = _cfg(args)
    _setup_logging(cfg, args.verbose)
    log = logging.getLogger("lofbridge")
    paths = cfg.paths.resolve()
    try:
        pipe = build_pipeline(cfg)
    except (ConfigError, AdapterError) as e:
        print(f"configuration problem: {e}", file=sys.stderr)
        return 2
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: pipe.request_stop())
    try:
        with run_lock(paths["lock"]):
            while True:
                try:
                    rep = pipe.run_once(dry_run=args.dry_run, limit=args.limit)
                except AdapterError as e:
                    log.error("source or sink unavailable: %s", e)
                    return 1
                for n in rep.notes:
                    print(n)
                log.info("run: discovered %d, processed %d, released %d, failed %d, quarantined %d%s%s", rep.discovered,
                         rep.processed, rep.released, rep.failed, rep.quarantined,
                         f", puller: {rep.pull}" if rep.pull else "", f", stopped: {rep.stopped}" if rep.stopped else "")
                if args.once or args.dry_run or pipe.stop_requested() or rep.stopped in ("no room", "stop file"):
                    return 0
                if rep.processed == 0:  # nothing left that is eligible right now
                    if not args.loop:
                        return 0
                    time.sleep(args.interval)
    except Locked as e:
        log.info("%s; exiting quietly", e)
        return 0


def cmd_status(args) -> int:
    cfg = _cfg(args)
    paths = cfg.paths.resolve()
    if not paths["db"].exists():
        print("no state yet")
        return 0
    store = StateStore(paths["db"])
    print(json.dumps(store.summary(), indent=2, sort_keys=True))
    puller = store.get_value("puller", {})
    if puller.get("failures"):
        print(f"PULLER: {puller['failures']} failure(s) in a row since {puller.get('since')}: {puller.get('last_error')}")
    for st in (AssetState.FAILED, AssetState.QUARANTINED):
        for a in store.assets_in_state(st):
            print(f"{st.value}: {a.asset_id} ({a.filename}, {a.failures} failure(s)): {a.last_error}")
    if args.assets:
        for st in AssetState:
            for a in store.assets_in_state(st):
                print(f"{st.value:12} {a.asset_id}")
    return 0


def cmd_retry(args) -> int:
    cfg = _cfg(args)
    store = StateStore(cfg.paths.resolve()["db"])
    ids = [a.asset_id for st in (AssetState.FAILED, AssetState.QUARANTINED) for a in store.assets_in_state(st)] \
        if args.all else [args.asset_id]
    for i in ids:
        store.retry(i)
        print(f"queued {i} again")
    return 0


def cmd_stop(args) -> int:
    p = _cfg(args).paths.resolve()["stop"]
    p.parent.mkdir(parents=True, exist_ok=True)
    if args.resume:
        p.unlink(missing_ok=True)
        print("resumed: runs may continue")
    else:
        p.write_text("")
        print(f"stop file written at {p}; the current step finishes, then runs end")
    return 0


def cmd_params(args) -> int:
    import yaml
    print(yaml.safe_dump(to_plain(_cfg(args)), sort_keys=False, default_flow_style=False))
    return 0


def cmd_launchd(args) -> int:
    if not args.config:  # the job reads its configuration by path; a relative default would resolve nowhere
        print("launchd needs --config FILE: the LaunchAgent must name the file it reads", file=sys.stderr)
        return 2
    cfg = _cfg(args)
    cfgpath = str(Path(args.config).expanduser().resolve())
    if args.script:
        print(install_script(cfg, f"~/Library/LaunchAgents/{cfg.macos.label}.plist"))
    else:
        sys.stdout.write(render_plist(cfg, cfgpath).decode())
    print(POWER_ADVICE, file=sys.stderr)
    return 0


def cmd_doctor(args) -> int:
    from .doctor import report, run_checks
    text, code = report(run_checks(_cfg(args)))
    print(text)
    return code


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="lofbridge", description="Split very large videos under Ente's per-file cap, "
                                 "upload, confirm, free space.")
    ap.add_argument("--version", action="version", version=f"lofbridge {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_):
        p = sub.add_parser(name, help=help_)
        p.add_argument("--config", help="YAML file overriding parameters.yaml defaults")
        p.set_defaults(fn=fn)
        return p

    p = add("plan", cmd_plan, "show how one file would be cut")
    p.add_argument("file")
    p.add_argument("--json", action="store_true")
    p = add("split", cmd_split, "cut one file into verified clips plus a manifest (stateless)")
    p.add_argument("file")
    p.add_argument("--out", required=True)
    p.add_argument("--dry-run", action="store_true")
    p = add("join", cmd_join, "rebuild one file from its clips and manifest")
    p.add_argument("manifest")
    p.add_argument("--dir", help="folder holding the clips (default: next to the manifest)")
    p.add_argument("--out", required=True)
    p.add_argument("--compare", help="the original file; prove the joined file equals it packet for packet")
    p = add("run", cmd_run, "run the pipeline: fetch, cut, upload, confirm, free space")
    p.add_argument("--once", action="store_true", help="one pass, then exit (what the LaunchAgent uses)")
    p.add_argument("--loop", action="store_true", help="keep polling when idle (for a foreground Terminal session)")
    p.add_argument("--interval", type=float, default=300.0)
    p.add_argument("--limit", type=int, default=None, help="assets per pass; 0 means no limit")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("-v", "--verbose", action="store_true")
    p = add("status", cmd_status, "counts by state, failures and quarantined assets")
    p.add_argument("--assets", action="store_true")
    p = add("retry", cmd_retry, "send a failed or quarantined asset through the pipeline again")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("asset_id", nargs="?")
    g.add_argument("--all", action="store_true")
    p = add("stop", cmd_stop, "ask a running pipeline to stop after the current step (or resume)")
    p.add_argument("--resume", action="store_true")
    add("params", cmd_params, "print the effective configuration")
    add("doctor", cmd_doctor, "check the machine before a run: ffmpeg, disk, folders, commands, power")
    p = add("launchd", cmd_launchd, "print the LaunchAgent plist (or install commands) for macOS")
    p.add_argument("--script", action="store_true")
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except ConfigError as e:
        print(f"configuration problem: {e}", file=sys.stderr)
        return 2
    except (OSError, KeyError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
