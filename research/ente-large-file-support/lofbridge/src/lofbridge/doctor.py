"""WP-Q2: check the machine before a run. See docs/SPEC.md section 14 and tests/test_doctor.py.

Each check reports `pass`, `warn` or `fail` with a reason. Nothing is changed except a throw-away file in the state
folder and a one-second test clip in a temporary folder. Built by hand and tested on Linux with fakes and a real
ffmpeg; it has not run on a Mac. [U]
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .config import Config
from .disk import free_bytes

CHECK_NAMES = ("python", "ffmpeg", "ffprobe", "ffmpeg_selftest", "state_dir", "scratch_space", "source", "sink",
               "confirm_command", "macos_power")
APPLE_KEY = "com.apple.quicktime.creationdate"
TIMEOUT_S = 60


@dataclass(frozen=True)
class Check:
    name: str
    status: str  # "pass", "warn" or "fail"
    detail: str


class _Env:
    """The machine as the checks see it; the oracle replaces each part with a fake."""

    def __init__(self, cfg, run, which, platform, free, python_version):
        self.cfg, self.run, self.which, self.platform, self.free = cfg, run, which, platform, free
        self.python_version = tuple(python_version)
        self.paths = cfg.paths.resolve()

    def output(self, argv) -> str:
        p = self.run(argv, capture_output=True, text=True, timeout=TIMEOUT_S)
        return (p.stdout or "") + (p.stderr or "") if p.returncode else (p.stdout or "")


def _python(env):
    v = ".".join(map(str, env.python_version))
    return ("pass", f"Python {v}") if env.python_version >= (3, 11) else ("fail", f"Python {v}; lofbridge needs 3.11 or newer")


def _tool(attr):
    def check(env):
        exe = getattr(env.cfg.split, attr)
        found = env.which(exe)
        if not found:
            return "fail", f"{exe} not found on PATH"
        if attr != "ffmpeg":
            return "pass", f"{found}"
        first = (env.output([found, "-version"]).splitlines() or [""])[0]
        version = first.split(" version ")[1].split()[0] if " version " in first else "unknown version"
        return "pass", f"{found}, version {version}"
    return check


def _selftest(env):
    """Cut a one-second clip by stream copy, as split does, and look for Apple's capture-time key in the copy."""
    ffmpeg, ffprobe = env.which(env.cfg.split.ffmpeg), env.which(env.cfg.split.ffprobe)
    if not ffmpeg or not ffprobe:
        return "fail", "the self-test could not run: ffmpeg or ffprobe is missing"
    with tempfile.TemporaryDirectory(prefix="lofbridge-doctor-") as d:
        src, cut = str(Path(d) / "src.mov"), str(Path(d) / "cut.mov")
        env.run([ffmpeg, "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=1:size=64x64:rate=10",
                 "-metadata", f"{APPLE_KEY}=2026-01-01T00:00:00+0000", "-movflags", "+use_metadata_tags", "-f", "mov", src],
                capture_output=True, text=True, timeout=TIMEOUT_S)
        env.run([ffmpeg, "-nostdin", "-v", "error", "-y", "-i", src, "-c", "copy", "-movflags", "+use_metadata_tags",
                 "-f", "mov", cut], capture_output=True, text=True, timeout=TIMEOUT_S)
        answer = env.output([ffprobe, "-v", "error", "-show_entries", "format_tags", "-of", "json", cut])
    try:
        tags = json.loads(answer).get("format", {}).get("tags", {})
    except (ValueError, AttributeError):
        return "fail", "the self-test clip could not be read back: " + (answer.strip()[-200:] or "no output")
    if APPLE_KEY in {k.lower() for k in tags}:
        return "pass", "a stream-copy cut keeps Apple's capture-time key"
    return "fail", "a stream-copy cut dropped Apple's capture-time key; clips would lose their capture time"


def _state_dir(env):
    d = env.paths["state_dir"]
    d.mkdir(parents=True, exist_ok=True)
    probe = d / ".doctor-probe"
    probe.write_text("ok")
    probe.unlink()
    return "pass", f"{d} is writable"


def _nearest(path: Path) -> Path:
    for p in (path, *path.parents):
        if p.exists():
            return p
    return path


def _scratch_space(env):
    reserve, clip = env.cfg.disk.reserve_bytes, env.cfg.policy.clip_max_bytes
    free = env.free(_nearest(env.paths["scratch"]))
    gb = f"{free / 1e9:.1f} GB free at {env.paths['scratch']}"
    if free < reserve:
        return "fail", f"{gb}, below disk.reserve_bytes ({reserve / 1e9:.1f} GB): the run would stop at once"
    if free < reserve + 2 * clip:
        return "warn", f"{gb}: above the reserve but short of two clips more; a large source will stop with no room"
    return "pass", gb


def _programs(env, section: dict, keys) -> list[str]:
    return [section[k][0] for k in keys if isinstance(section.get(k), list) and section[k]
            and not env.which(str(Path(section[k][0]).expanduser()))]


def _source(env):
    s = env.cfg.source
    if s.get("type", "folder") == "command":
        missing = _programs(env, s, ("discover", "fetch", "release", "prepare"))
        return ("fail", "not found: " + ", ".join(missing)) if missing else ("pass", "the source commands resolve")
    root = Path(s.get("root", "")).expanduser()
    missing = _programs(env, s, ("prepare_cmd",))
    if missing:
        return "fail", "the puller is not found: " + ", ".join(missing)
    if root.is_dir():
        return "pass", f"{root} is a folder"
    if s.get("prepare_cmd") and _nearest(root.parent).is_dir():
        return "pass", f"{root} does not exist yet; the puller creates it"
    return "fail", f"{root} does not exist or is not a folder"


def _sink(env):
    from .cli import check_folders  # the same rule `lofbridge run` enforces; imported here because cli imports doctor
    from .config import ConfigError
    try:
        check_folders(env.cfg)
    except ConfigError as e:
        return "fail", str(e)
    s = env.cfg.sink
    if s.get("type", "folder") == "command":
        missing = _programs(env, s, ("upload", "withdraw"))
        return ("fail", "not found: " + ", ".join(missing)) if missing else ("pass", "the upload command resolves")
    dest = Path(s.get("dest", "")).expanduser()
    if dest.is_dir():
        return "pass", f"{dest} exists"
    if dest.parent.is_dir():
        return "pass", f"{dest} does not exist yet and will be created"
    return "fail", f"neither {dest} nor its parent folder exists"


def _confirm(env):
    s = env.cfg.sink
    cmd = s.get("confirm") if s.get("type", "folder") == "command" else s.get("confirm_cmd")
    if not cmd:
        if not env.cfg.confirm.required:
            return "warn", "confirm.required is false: uploads count as confirmed without proof (unsafe)"
        return "fail", "no confirm command: no clip would ever be confirmed, so the original would never be released"
    found = env.which(str(Path(cmd[0]).expanduser()))
    if not found:
        return "fail", f"{cmd[0]} not found on PATH"
    if len(cmd) >= 3 and cmd[1] == "-m":  # `python3 -m lofbridge.confirm_ente`: the Python must have lofbridge
        p = env.run([found, "-c", f"import {cmd[2]}"], capture_output=True, text=True, timeout=TIMEOUT_S)
        if p.returncode != 0:
            return "fail", f"{found} cannot import {cmd[2]}; it would answer 'not yet' for ever"
    return "pass", f"{found}"


def _power(env):
    if env.platform != "darwin":
        return "pass", f"not macOS ({env.platform}); nothing to check"
    answer = env.output(["pmset", "-g", "batt"])
    if "AC Power" in answer:
        return "pass", "on AC power"
    if "Battery Power" in answer:
        return "warn", "on battery: caffeinate cannot keep the Mac awake; plug it in before an unattended run"
    return "warn", "could not read the power source from pmset"


_CHECKS = {"python": _python, "ffmpeg": _tool("ffmpeg"), "ffprobe": _tool("ffprobe"), "ffmpeg_selftest": _selftest,
           "state_dir": _state_dir, "scratch_space": _scratch_space, "source": _source, "sink": _sink,
           "confirm_command": _confirm, "macos_power": _power}


def run_checks(cfg: Config, *, run=subprocess.run, which=shutil.which, platform: str = sys.platform,
               free=free_bytes, python_version=tuple(sys.version_info[:3])) -> list[Check]:
    """One Check per name in CHECK_NAMES, in that order. Never raises; a check that cannot run reports `fail`."""
    out = []
    try:
        env = _Env(cfg, run, which, platform, free, python_version)
    except Exception as e:  # a configuration that cannot even resolve its paths fails every check
        return [Check(n, "fail", f"{type(e).__name__}: {e}") for n in CHECK_NAMES]
    for name in CHECK_NAMES:
        try:
            status, detail = _CHECKS[name](env)
        except Exception as e:  # one broken check must not hide the others
            status, detail = "fail", f"{type(e).__name__}: {e}"
        out.append(Check(name, status, detail or "no detail"))
    return out


def report(checks) -> tuple[str, int]:
    text = "\n".join(f"{c.status.upper()} {c.name}: {c.detail}" for c in checks)
    return text, 1 if any(c.status == "fail" for c in checks) else 0


def main(argv=None) -> int:
    """Print `PASS|WARN|FAIL name: detail` per check; exit 0 when nothing failed, else 1."""
    import argparse

    from .config import ConfigError, load_config
    ap = argparse.ArgumentParser(prog="lofbridge doctor", description="Check the machine before a run.")
    ap.add_argument("--config", help="YAML file overriding parameters.yaml defaults")
    a = ap.parse_args(argv)
    try:
        cfg = load_config(a.config) if a.config else load_config()
    except (ConfigError, OSError) as e:
        print(f"configuration problem: {e}", file=sys.stderr)
        return 2
    text, code = report(run_checks(cfg))
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
