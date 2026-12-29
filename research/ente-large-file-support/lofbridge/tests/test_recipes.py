"""Oracle for the osxphotos recipes, run against shim executables that stand in for osxphotos."""
import json
import stat
import sys
import textwrap

import pytest

from lofbridge.recipes import osxphotos_discover as disc
from lofbridge.recipes import osxphotos_fetch as fetch

ITEMS = [
    {"uuid": "U3", "original_filename": "C.MOV", "original_filesize": 30_000_000_000, "ismovie": True,
     "date": "2026-03-01T10:00:00+01:00", "incloud": True, "ismissing": True},
    {"uuid": "U1", "original_filename": "A.MOV", "original_filesize": 12_000_000_000, "ismovie": True,
     "date": "2026-01-01T10:00:00+01:00", "incloud": True, "ismissing": True},
    {"uuid": "U2", "original_filename": "B.MOV", "original_filesize": 5_000_000_000, "ismovie": True, "date": "2026-02-01T10:00:00"},
    {"uuid": "P1", "original_filename": "P.HEIC", "original_filesize": 11_000_000_000, "ismovie": False, "date": None},
    {"uuid": "", "original_filename": "bad.MOV", "original_filesize": 1},
    "not a dict",
    {"uuid": "U9", "original_filename": "Z.MOV", "original_filesize": 0, "ismovie": True},
]


def test_discover_maps_filters_and_sorts():
    lines, skipped = disc.map_items(ITEMS, min_size=9_900_000_000)
    assert [d["id"] for d in lines] == ["U1", "U3"]  # oldest first; photos and small files dropped
    assert lines[0] == {"id": "U1", "filename": "A.MOV", "size": 12_000_000_000, "kind": "video",
                        "created_at": "2026-01-01T10:00:00+01:00",
                        "meta": {"uuid": "U1", "incloud": True, "ismissing": True}}
    assert skipped == 3  # empty uuid, a non-dict, a zero size


def test_discover_can_include_photos_and_exclude_uuids():
    lines, _ = disc.map_items(ITEMS, min_size=9_900_000_000, only_movies=False, exclude=frozenset({"U3"}))
    assert [(d["id"], d["kind"]) for d in lines] == [("U1", "video"), ("P1", "photo")]


def test_discover_dates_without_a_zone_count_as_utc():
    lines, _ = disc.map_items(ITEMS, min_size=1, only_movies=True)
    assert next(d for d in lines if d["id"] == "U2")["created_at"] == "2026-02-01T10:00:00+00:00"


def test_discover_command_line_from_a_file(tmp_path, capsys):
    f = tmp_path / "q.json"
    f.write_text(json.dumps(ITEMS))
    ex = tmp_path / "skip.txt"
    ex.write_text("# already done\nU3  # the big one\n")
    assert disc.main(["--input", str(f), "--exclude-file", str(ex)]) == 0
    out = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [d["id"] for d in out] == ["U1"]


def test_discover_bad_input_and_missing_tool(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{nope")
    assert disc.main(["--input", str(bad)]) == 2
    assert disc.main(["--osxphotos", "definitely-not-installed-xyz"]) == 3


def shim(tmp_path, body):
    p = tmp_path / "osxphotos"
    p.write_text("#!" + sys.executable + "\n" + textwrap.dedent(body))
    p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return str(p)


def test_discover_runs_only_the_query_subcommand(tmp_path, capsys):
    log = tmp_path / "argv.json"
    tool = shim(tmp_path, f"""
        import json, sys
        json.dump(sys.argv[1:], open({str(log)!r}, "w"))
        print(json.dumps({ITEMS[:2]!r}))
    """.replace("'", '"'))
    assert disc.main(["--osxphotos", tool, "--min-size", "9.9GB"]) == 0
    argv = json.loads(log.read_text())
    assert argv == ["query", "--only-movies", "--min-size", "9900000000", "--json"]
    assert set(a for a in argv if a.startswith("--")) <= set(disc.QUERY_FLAGS)


def test_fetch_exports_one_asset_and_cleans_up(tmp_path):
    log = tmp_path / "log.json"
    tool = shim(tmp_path, f"""
        import json, os, sys, pathlib
        a = sys.argv[1:]
        json.dump({{"argv": a, "timeout_env": os.environ.get("OSXPHOTOS_PHOTOKIT_TIMEOUT")}}, open({str(log)!r}, "w"))
        stage = pathlib.Path(a[1])
        (stage / "IMG_0001 (1).MOV").write_bytes(b"x" * 25)   # osxphotos renamed it on a name collision
        (stage / ".osxphotos_export.db").write_bytes(b"db")
    """)
    dest = tmp_path / "dest"
    assert fetch.main(["--uuid", "U1", "--filename", "IMG_0001.MOV", "--dest", str(dest), "--size", "25", "--osxphotos", tool]) == 0
    assert (dest / "IMG_0001.MOV").read_bytes() == b"x" * 25
    assert sorted(p.name for p in dest.iterdir()) == ["IMG_0001.MOV"]  # stage and tmp directories removed
    seen = json.loads(log.read_text())
    assert seen["timeout_env"] == "0"  # PhotoKit's own 300 s limit is switched off
    argv = seen["argv"]
    assert argv[0] == "export" and argv[2:4] == ["--uuid", "U1"]
    assert {a for a in argv if a.startswith("--")} == set(fetch.ALLOWED_FLAGS)


def test_fetch_reports_each_failure_with_its_own_exit_code(tmp_path):
    ok = "(stage / 'a.MOV').write_bytes(b'12345')"
    cases = [("sys.exit(7)", 5), ("pass", 3), (ok, 4)]
    for n, (body, want) in enumerate(cases):
        tool = shim(tmp_path / f"t{n}" if (tmp_path / f"t{n}").mkdir() is None else tmp_path,
                    f"import sys, pathlib\nstage = pathlib.Path(sys.argv[2])\n{body}\n")
        rc = fetch.main(["--uuid", "U", "--filename", "a.MOV", "--dest", str(tmp_path / f"d{n}"), "--size", "99", "--osxphotos", tool])
        assert rc == want, (body, rc)
        assert not (tmp_path / f"d{n}" / "a.MOV").exists()
    assert fetch.main(["--uuid", "U", "--filename", "a.MOV", "--dest", str(tmp_path / "dx"), "--osxphotos", "no-such-tool-xyz"]) == 3


def test_fetch_refuses_flags_outside_the_allow_list(tmp_path):
    with pytest.raises(SystemExit):  # argparse rejects unknown options before anything runs
        fetch.main(["--uuid", "U", "--filename", "a", "--dest", str(tmp_path), "--add-to-album", "x"])
    for bad in ("--add-to-album", "--delete", "--cleanup", "--post-command", "--update"):
        assert bad not in fetch.ALLOWED_FLAGS


@pytest.mark.parametrize("uuid, filename", [("x/../../../victim", "a.MOV"), ("..", "a.MOV"), ("U1", "../a.MOV"),
                                            ("U1", "/abs/a.MOV"), ("U1", "..")])
def test_fetch_refuses_an_id_or_a_name_that_carries_a_path(tmp_path, uuid, filename):
    """The stage folders are named after the id and removed with rmtree; the result is moved to DEST/FILENAME."""
    victim = tmp_path / "victim"
    victim.mkdir()
    (victim / "keep.txt").write_text("keep")
    tool = shim(tmp_path, "import sys\nsys.exit(0)\n")
    dest = tmp_path / "scratch" / "source" / "x"
    assert fetch.main(["--uuid", uuid, "--filename", filename, "--dest", str(dest), "--osxphotos", tool]) == 2
    assert (victim / "keep.txt").read_text() == "keep" and not dest.exists()


# ---- icloudpd_pull (WP-Q1): checks beyond its oracle in tests/wp/test_icloudpd_pull.py

def test_icloudpd_pull_refuses_a_value_that_looks_like_an_option():
    from lofbridge.recipes import icloudpd_pull as pull
    with pytest.raises(ValueError, match="refused icloudpd value"):
        pull.build_argv("icloudpd", "/d", "/c", "--delete-after-download", "2026-01-01", "2026-01-08")
    assert pull.main(["--directory", "/d", "--cookie-dir", "/c", "--state-file", "/nonexistent/s.json",
                      "--username=-x", "--start", "2026-01-01", "--today", "2026-06-30", "--icloudpd", "false"]) == 2


def test_icloudpd_runs_without_a_terminal_so_an_expired_session_cannot_wait_for_a_password(tmp_path):
    """Run the recipe the way lofbridge does, with a standard input that never answers: icloudpd must see /dev/null."""
    import os
    import subprocess
    from pathlib import Path
    seen = tmp_path / "stdin"
    tool = tmp_path / "icloudpd"
    tool.write_text("#!" + sys.executable + "\nimport os, sys\n"
                    f"open({str(seen)!r}, 'w').write(str(os.path.samestat(os.fstat(0), os.stat(os.devnull))))\n")
    tool.chmod(tool.stat().st_mode | stat.S_IEXEC)
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"), "ICLOUD_USERNAME": "u"}
    p = subprocess.run([sys.executable, "-m", "lofbridge.recipes.icloudpd_pull", "--directory", str(tmp_path / "in"),
                        "--cookie-dir", str(tmp_path / "c"), "--state-file", str(tmp_path / "s.json"),
                        "--start", "2026-01-01", "--today", "2026-06-30", "--icloudpd", str(tool)],
                       stdin=subprocess.PIPE, capture_output=True, text=True, env=env, timeout=60)
    assert p.returncode == 0, p.stderr
    assert seen.read_text() == "True"
