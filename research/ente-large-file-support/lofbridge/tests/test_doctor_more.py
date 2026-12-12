"""Checks of `lofbridge doctor` beyond its oracle in tests/test_doctor.py, which built WP-Q2."""
import subprocess

from test_doctor import GB, Fake, by_name, cfg_for, everything

from lofbridge.doctor import run_checks


def checks(cfg, **over):
    args = {"run": Fake(), "which": everything, "platform": "darwin", "free": lambda p: 500 * GB,
            "python_version": (3, 12, 1)}
    args.update(over)
    return by_name(run_checks(cfg, **args))


def test_a_confirm_python_that_cannot_import_lofbridge_fails():
    """RUNBOOK step 4: another python3 exits 1, which lofbridge would read as 'not yet' until every timeout."""
    class NoModule(Fake):
        def __call__(self, argv, **kw):
            if argv[1:2] == ["-c"]:
                self.calls.append(argv)
                return subprocess.CompletedProcess(argv, 1, stdout="", stderr="No module named lofbridge")
            return super().__call__(argv, **kw)
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as d:
        got = checks(cfg_for(Path(d)), run=NoModule())
    assert got["confirm_command"].status == "fail" and "cannot import lofbridge.confirm_ente" in got["confirm_command"].detail


def test_a_folder_that_the_puller_creates_passes_but_a_missing_puller_fails(tmp_path):
    src = {"type": "folder", "root": str(tmp_path / "incoming"), "prepare_cmd": ["icloudpd-x", "{root}"]}
    assert checks(cfg_for(tmp_path, source=src))["source"].status == "pass"
    got = checks(cfg_for(tmp_path, source=src), which=lambda n: None if n == "icloudpd-x" else f"/usr/bin/{n}")
    assert got["source"].status == "fail" and "icloudpd-x" in got["source"].detail


def test_an_unreadable_power_answer_warns_and_says_so(tmp_path):
    got = checks(cfg_for(tmp_path), run=Fake(pmset="garbled"))
    assert got["macos_power"].status == "warn" and "could not read" in got["macos_power"].detail


def test_folders_that_overlap_fail_here_as_they_do_in_run(tmp_path):
    """`run` refuses a drop folder inside the source folder; doctor must not call that machine ready."""
    (tmp_path / "in" / "watch").mkdir(parents=True)
    src = {"type": "folder", "root": str(tmp_path / "in")}
    sink = {"type": "folder", "dest": str(tmp_path / "in" / "watch"), "confirm_cmd": ["true"]}
    got = checks(cfg_for(tmp_path, source=src, sink=sink))
    assert got["sink"].status == "fail" and "overlap" in got["sink"].detail
    (tmp_path / "watch").mkdir()
    sink["dest"] = str(tmp_path / "watch")
    assert checks(cfg_for(tmp_path, source=src, sink=sink))["sink"].status == "pass"
