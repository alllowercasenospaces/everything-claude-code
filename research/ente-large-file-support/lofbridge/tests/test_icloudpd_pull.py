"""Oracle for WP-Q1: the icloudpd date-window puller, against a shim icloudpd."""
import json
import stat
import sys
import textwrap

import pytest

from lofbridge.recipes import icloudpd_pull as pull


def shim(tmp_path, exit_code=0, make_file=True):
    log = tmp_path / "calls.jsonl"
    p = tmp_path / "icloudpd"
    p.write_text("#!" + sys.executable + "\n" + textwrap.dedent(f"""
        import json, sys, pathlib
        a = sys.argv[1:]
        open({str(log)!r}, "a").write(json.dumps(a) + "\\n")
        d = pathlib.Path(a[a.index("--directory") + 1])
        d.mkdir(parents=True, exist_ok=True)
        if {make_file!r}:
            (d / ("IMG_%d.MOV" % len(open({str(log)!r}).readlines()))).write_bytes(b"x")
        sys.exit({exit_code})
    """))
    p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return str(p), log


def calls(log):
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def run(tmp_path, tool, *extra, today="2026-06-30", env=None, monkeypatch=None):
    monkeypatch.setenv("ICLOUD_USERNAME", "someone@example.com") if env is None else None
    return pull.main(["--directory", str(tmp_path / "in"), "--cookie-dir", str(tmp_path / "cookies"),
                      "--state-file", str(tmp_path / "state.json"), "--icloudpd", tool, "--today", today, *extra])


def test_the_first_run_starts_at_the_given_date_and_advances_the_window(tmp_path, monkeypatch):
    tool, log = shim(tmp_path)
    assert run(tmp_path, tool, "--start", "2026-01-01", "--window-days", "7", monkeypatch=monkeypatch) == 0
    argv = calls(log)[0]
    assert argv[argv.index("--skip-created-before") + 1].startswith("2026-01-01")
    assert argv[argv.index("--skip-created-after") + 1].startswith("2026-01-08")
    assert json.loads((tmp_path / "state.json").read_text())["next_start"] == "2026-01-08"
    assert run(tmp_path, tool, "--window-days", "7", monkeypatch=monkeypatch) == 0  # no --start needed any more
    assert calls(log)[1][calls(log)[1].index("--skip-created-before") + 1].startswith("2026-01-08")
    assert json.loads((tmp_path / "state.json").read_text())["next_start"] == "2026-01-15"


def test_a_failed_pull_does_not_advance_the_window(tmp_path, monkeypatch):
    tool, _ = shim(tmp_path, exit_code=9)
    assert run(tmp_path, tool, "--start", "2026-01-01", monkeypatch=monkeypatch) == 5
    assert not (tmp_path / "state.json").exists()


def test_it_never_pulls_the_most_recent_days(tmp_path, monkeypatch):
    tool, log = shim(tmp_path)
    # today 2026-06-30 with a 2 day lag: windows may end no later than 2026-06-28
    assert run(tmp_path, tool, "--start", "2026-06-25", "--window-days", "30", "--lag-days", "2", monkeypatch=monkeypatch) == 0
    argv = calls(log)[0]
    assert argv[argv.index("--skip-created-after") + 1].startswith("2026-06-28")
    assert run(tmp_path, tool, "--window-days", "30", "--lag-days", "2", monkeypatch=monkeypatch) == 10  # nothing new yet
    assert len(calls(log)) == 1


def test_it_refuses_to_run_without_a_username_or_a_starting_point(tmp_path, monkeypatch):
    tool, log = shim(tmp_path)
    monkeypatch.delenv("ICLOUD_USERNAME", raising=False)
    assert run(tmp_path, tool, "--start", "2026-01-01", env="none", monkeypatch=monkeypatch) == 2
    monkeypatch.setenv("ICLOUD_USERNAME", "someone@example.com")
    assert run(tmp_path, tool, env="set", monkeypatch=monkeypatch) == 2  # no state file and no --start
    (tmp_path / "state.json").write_text("{broken")
    assert run(tmp_path, tool, env="set", monkeypatch=monkeypatch) == 2
    assert calls(log) == []


def test_the_command_line_is_built_from_an_allow_list_and_never_carries_a_password_or_delete_option(tmp_path, monkeypatch):
    tool, log = shim(tmp_path)
    run(tmp_path, tool, "--start", "2026-01-01", monkeypatch=monkeypatch)
    argv = calls(log)[0]
    flags = {a for a in argv if a.startswith("--")}
    assert flags <= pull.ALLOWED_FLAGS
    assert not any(bad in f.lower() for f in flags for bad in pull.FORBIDDEN_SUBSTRINGS)
    assert "someone@example.com" in argv  # the user name is passed; a password is never
    built = pull.build_argv("icloudpd", "/d", "/c", "u@example.com", "2026-01-01", "2026-01-08")
    assert built[0] == "icloudpd" and set(a for a in built if a.startswith("--")) <= pull.ALLOWED_FLAGS


def test_unknown_options_and_bad_values_are_usage_errors(tmp_path, monkeypatch):
    tool, _ = shim(tmp_path)
    with pytest.raises(SystemExit):
        run(tmp_path, tool, "--delete-after-download", monkeypatch=monkeypatch)
    assert run(tmp_path, tool, "--start", "2026-01-01", "--window-days", "0", monkeypatch=monkeypatch) == 2
    assert run(tmp_path, tool, "--start", "not-a-date", monkeypatch=monkeypatch) == 2


def test_a_tilde_in_a_path_means_the_home_folder(tmp_path, monkeypatch):
    """No shell runs prepare_cmd, so the recipe expands `~` itself (and lofbridge's command runner does too)."""
    tool, log = shim(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("ICLOUD_USERNAME", "someone@example.com")
    assert pull.main(["--directory", "~/in", "--cookie-dir", "~/.pyicloud", "--state-file", "~/.lofbridge/w.json",
                      "--icloudpd", tool, "--today", "2026-06-30", "--start", "2026-01-01"]) == 0
    argv = calls(log)[0]
    assert argv[argv.index("--directory") + 1] == str(tmp_path / "home" / "in")
    assert argv[argv.index("--cookie-directory") + 1] == str(tmp_path / "home" / ".pyicloud")
    assert (tmp_path / "home" / ".lofbridge" / "w.json").is_file() and not (tmp_path / "~").exists()


def test_a_pull_that_runs_too_long_is_stopped_with_icloudpd_itself_and_the_window_stays(tmp_path, monkeypatch, capsys):
    """A caller's timeout can only kill the recipe; the recipe must stop icloudpd, or it would run on unseen."""
    import os
    import time
    pidfile = tmp_path / "pid"
    tool = tmp_path / "icloudpd"
    tool.write_text("#!" + sys.executable + "\n" + textwrap.dedent(f"""
        import os, time
        open({str(pidfile)!r}, "w").write(str(os.getpid()))
        time.sleep(60)
    """))
    tool.chmod(tool.stat().st_mode | stat.S_IEXEC)
    started = time.monotonic()
    assert run(tmp_path, str(tool), "--start", "2026-01-01", "--max-seconds", "1.5", monkeypatch=monkeypatch) == 5
    assert time.monotonic() - started < 30
    assert not (tmp_path / "state.json").exists()  # the same window is pulled again
    assert "stopped after" in capsys.readouterr().err
    pid = int(pidfile.read_text())
    with pytest.raises(ProcessLookupError):  # icloudpd is gone, not orphaned
        os.kill(pid, 0)
    assert run(tmp_path, str(tool), "--start", "2026-01-01", "--max-seconds", "0", monkeypatch=monkeypatch) == 2
