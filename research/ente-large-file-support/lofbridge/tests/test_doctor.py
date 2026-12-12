"""Oracle for WP-Q2: the pre-run machine check, driven by fake `run`, `which`, `platform` and `free`."""
import json
import subprocess

import pytest

from lofbridge.cli import main
from lofbridge.config import load_config
from lofbridge.doctor import CHECK_NAMES, Check, run_checks

GB = 10**9


class Fake:
    """A scripted stand-in for subprocess.run: answers by the first argument and the arguments' content."""

    def __init__(self, ffmpeg_version="ffmpeg version 6.1.1", keep_apple_key=True, pmset="Now drawing from 'AC Power'"):
        self.calls, self.version, self.keep, self.pmset = [], ffmpeg_version, keep_apple_key, pmset

    def __call__(self, argv, **kw):
        self.calls.append(argv)
        out = ""
        if "-version" in argv:
            out = self.version + "\n"
        elif argv[0].endswith("ffprobe") and "format_tags" in " ".join(argv):
            tags = {"com.apple.quicktime.creationdate": "2026-01-01T00:00:00+0000"} if self.keep else {}
            out = json.dumps({"format": {"tags": tags}})
        elif argv[0] == "pmset":
            out = self.pmset
        return subprocess.CompletedProcess(argv, 0, stdout=out, stderr="")


def everything(path):
    return f"/usr/bin/{path}"


def cfg_for(tmp_path, **over):
    (tmp_path / "in").mkdir(exist_ok=True)  # three separate folders, as `lofbridge run` requires
    base = {"paths": {"state_dir": str(tmp_path / "state")}, "disk": {"reserve_bytes": 30 * GB},
            "source": {"type": "folder", "root": str(tmp_path / "in")},
            "sink": {"type": "folder", "dest": str(tmp_path / "watch"),
                     "confirm_cmd": ["python3", "-m", "lofbridge.confirm_ente", "--name", "{name}"]}}
    base.update(over)
    return load_config(base)


def by_name(checks):
    return {c.name: c for c in checks}


def test_a_healthy_machine_passes_every_check_in_order(tmp_path):
    checks = run_checks(cfg_for(tmp_path), run=Fake(), which=everything, platform="darwin", free=lambda p: 500 * GB,
                        python_version=(3, 12, 1))
    assert [c.name for c in checks] == list(CHECK_NAMES)
    assert all(isinstance(c, Check) and c.status in ("pass", "warn", "fail") for c in checks)
    assert [c.status for c in checks] == ["pass"] * len(CHECK_NAMES), [(c.name, c.status, c.detail) for c in checks]
    assert "6.1.1" in by_name(checks)["ffmpeg"].detail


@pytest.mark.parametrize("kwargs,name,status", [
    ({"python_version": (3, 10, 4)}, "python", "fail"),
    ({"which": lambda n: None}, "ffmpeg", "fail"),
    ({"free": lambda p: 10 * GB}, "scratch_space", "fail"),  # below the 30 GB reserve
    ({"free": lambda p: 35 * GB}, "scratch_space", "warn"),  # above the reserve, below reserve + 2 clips
    ({"run": Fake(keep_apple_key=False)}, "ffmpeg_selftest", "fail"),  # a cut that loses Apple's keys is not safe
    ({"run": Fake(pmset="Now drawing from 'Battery Power'")}, "macos_power", "warn"),
])
def test_each_check_reports_its_own_problem(tmp_path, kwargs, name, status):
    args = {"run": Fake(), "which": everything, "platform": "darwin", "free": lambda p: 500 * GB, "python_version": (3, 12, 1)}
    args.update(kwargs)
    got = by_name(run_checks(cfg_for(tmp_path), **args))
    assert got[name].status == status, got[name]
    assert got[name].detail  # every result says why


def test_a_missing_source_folder_and_a_missing_confirm_command_fail(tmp_path):
    cfg = cfg_for(tmp_path, source={"type": "folder", "root": str(tmp_path / "nope")},
                  sink={"type": "folder", "dest": str(tmp_path / "w")})
    got = by_name(run_checks(cfg, run=Fake(), which=everything, platform="linux", free=lambda p: 500 * GB,
                             python_version=(3, 12, 0)))
    assert got["source"].status == "fail"
    assert got["confirm_command"].status == "fail" and "never be released" in got["confirm_command"].detail
    assert got["macos_power"].status == "pass" and "not macOS" in got["macos_power"].detail


def test_command_adapters_are_checked_by_resolving_their_programs(tmp_path):
    cfg = cfg_for(tmp_path, source={"type": "command", "discover": ["osxphotos-x", "query"], "fetch": ["fetch-x"]},
                  sink={"type": "command", "upload": ["upload-x"], "confirm": ["confirm-x"]})
    found = {"osxphotos-x": "/bin/osxphotos-x", "fetch-x": None, "upload-x": "/bin/upload-x", "confirm-x": "/bin/confirm-x"}
    got = by_name(run_checks(cfg, run=Fake(), which=lambda n: found.get(n, f"/usr/bin/{n}"), platform="linux",
                             free=lambda p: 500 * GB, python_version=(3, 12, 0)))
    assert got["source"].status == "fail" and "fetch-x" in got["source"].detail
    assert got["sink"].status == "pass" and got["confirm_command"].status == "pass"


def test_run_checks_never_raises(tmp_path):
    def boom(*a, **k):
        raise OSError("disk on fire")
    got = run_checks(cfg_for(tmp_path), run=boom, which=everything, platform="darwin", free=boom, python_version=(3, 12, 0))
    assert [c.name for c in got] == list(CHECK_NAMES)
    assert by_name(got)["scratch_space"].status == "fail"


def test_the_command_line_prints_each_result_and_sets_the_exit_code(tmp_path, capsys):
    cfgfile = tmp_path / "c.yaml"
    cfgfile.write_text(f"paths:\n  state_dir: {tmp_path / 'state'}\nsource:\n  type: folder\n  root: /definitely/not/here\n")
    assert main(["doctor", "--config", str(cfgfile)]) == 1
    out = capsys.readouterr().out
    assert "FAIL source:" in out and out.count("\n") >= len(CHECK_NAMES)
