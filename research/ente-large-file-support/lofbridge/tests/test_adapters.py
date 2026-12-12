"""Oracle for the folder and command adapters."""
import os
import sys
import time

import pytest
from fakes import write_file

from lofbridge.adapters import AdapterError, build_sink, build_source
from lofbridge.adapters.base import AssetRef, ClipMeta, IntegrityError, run_command
from lofbridge.adapters.folder import FolderSink, FolderSource

CLIP = ClipMeta("a", "X.MOV", "X.part01of02.MOV", 1, 2, 10, "s" * 64, blake2b="b" * 8)


def test_folder_source_finds_media_and_skips_unfinished_or_hidden_files(tmp_path):
    root = tmp_path / "in"
    write_file(root / "A.MOV", 100)
    write_file(root / "sub" / "B.heic", 50)
    write_file(root / ".hidden.MOV", 10)
    write_file(root / "C.MOV.partial", 10)
    write_file(root / ".IMG_9.MOV.icloud", 10)  # an iCloud Drive placeholder, not an original
    write_file(root / "notes.txt", 10)
    write_file(root / "fresh.MOV", 10, age_s=0)  # still being written
    refs = list(FolderSource(str(root), settle_seconds=60).discover())
    assert sorted((r.filename, r.kind, r.size_bytes) for r in refs) == [("A.MOV", "video", 100), ("B.heic", "photo", 50)]
    assert all("#" in r.asset_id for r in refs)  # the id includes the size, so a changed file is a new asset


def test_folder_source_never_deletes_originals(tmp_path):
    root = tmp_path / "in"
    f = write_file(root / "A.MOV", 100)
    src = FolderSource(str(root), settle_seconds=0)
    ref = next(iter(src.discover()))
    got = src.fetch(ref, tmp_path / "scratch")
    assert (got.path, got.owned) == (str(f), False)
    src.release(ref, got)
    assert f.exists()
    with pytest.raises(AdapterError):
        FolderSource(str(root), release="delete")
    with pytest.raises(AdapterError):
        FolderSource(str(root), release="move")  # needs done_dir
    with pytest.raises(AdapterError, match="prepare_cmd"):
        FolderSource(str(root), release="discard")  # a folder nothing else fills holds the owner's own files


def test_a_folder_filled_by_a_puller_can_discard_its_copy_after_release_but_not_a_changed_file(tmp_path):
    root = tmp_path / "in"
    kept = write_file(root / "B.MOV", 100)
    gone = write_file(root / "A.MOV", 100)
    src = FolderSource(str(root), settle_seconds=0, release="discard", prepare_cmd=["true"])
    refs = {r.filename: r for r in src.discover()}
    fetched = {name: src.fetch(r, tmp_path / "scratch") for name, r in refs.items()}
    assert gone.exists() and kept.exists()  # fetching never deletes
    kept.write_bytes(b"x" * 101)  # the puller rewrote it after discovery
    src.release(refs["A.MOV"], fetched["A.MOV"])
    src.release(refs["B.MOV"], fetched["B.MOV"])
    assert not gone.exists() and kept.exists()


def test_folder_source_can_copy_to_scratch_and_clean_up(tmp_path):
    root = tmp_path / "in"
    f = write_file(root / "A.MOV", 100)
    src = FolderSource(str(root), settle_seconds=0, copy_to_scratch=True)
    ref = next(iter(src.discover()))
    got = src.fetch(ref, tmp_path / "scratch")
    assert got.owned and got.path != str(f) and os.path.getsize(got.path) == 100
    src.release(ref, got)
    assert not os.path.exists(got.path) and f.exists()


def test_folder_source_prepare_runs_the_pull_command(tmp_path):
    marker = tmp_path / "pulled"
    src = FolderSource(str(tmp_path), prepare_cmd=[sys.executable, "-c", f"open({str(marker)!r},'w').write('x')"])
    src.prepare()
    assert marker.exists()
    bad = FolderSource(str(tmp_path), prepare_cmd=[sys.executable, "-c", "import sys; sys.exit(3)"])
    with pytest.raises(AdapterError):
        bad.prepare()


def test_folder_sink_publishes_atomically_idempotently_and_outside_the_watched_tree(tmp_path):
    clip = tmp_path / "scratch" / "X.part01of02.MOV"
    write_file(clip, 10)
    sink = FolderSink(str(tmp_path / "watch"))
    ref = sink.upload(clip, CLIP)
    assert (tmp_path / "watch" / "X.part01of02.MOV").stat().st_size == 10
    assert not list((tmp_path / "watch").glob(".*")) and not list((tmp_path / "watch").glob("*.lofbridge-tmp"))
    before = os.stat(ref).st_mtime_ns
    time.sleep(0.01)
    assert sink.upload(clip, CLIP) == ref and os.stat(ref).st_mtime_ns == before  # a second call must not touch it


def test_folder_sink_cannot_confirm_without_a_command_or_an_explicit_trust(tmp_path):
    assert FolderSink(str(tmp_path)).can_confirm is False
    assert FolderSink(str(tmp_path)).confirm("x", CLIP) is False
    trusting = FolderSink(str(tmp_path), trust_handover=True)
    f = write_file(tmp_path / "X.part01of02.MOV", 10)
    assert trusting.can_confirm and trusting.confirm(str(f), CLIP) is True
    assert trusting.confirm(str(tmp_path / "missing"), CLIP) is False


def test_command_templates_are_arguments_not_shell_strings(tmp_path):
    p = run_command([sys.executable, "-c", "import sys; print(sys.argv[1])", "{name}"], {"name": "a; rm -rf / #"})
    assert p.stdout.strip() == "a; rm -rf / #"  # substituted into one argument, never interpreted
    with pytest.raises(AdapterError):
        run_command(["echo", "{nope}"], {"name": "x"})
    with pytest.raises(AdapterError):
        run_command("echo hi", {})
    with pytest.raises(AdapterError):
        run_command(["definitely-not-a-program-xyz"], {})


def test_command_source_round_trip(tmp_path):
    script = tmp_path / "src.py"
    script.write_text('''
import json, sys, pathlib
cmd = sys.argv[1]
if cmd == "discover":
    print(json.dumps({"id": "u-1", "filename": "BIG.MOV", "size": 7, "kind": "video", "created_at": "2026-12-01T10:00:00Z"}))
    print("")
elif cmd == "fetch":
    pathlib.Path(sys.argv[2], sys.argv[3]).write_bytes(b"1234567")
elif cmd == "release":
    pathlib.Path(sys.argv[2] + ".released").write_text("ok")
''')
    py = sys.executable
    src = build_source({"type": "command", "discover": [py, str(script), "discover"],
                        "fetch": [py, str(script), "fetch", "{dest}", "{filename}"],
                        "release": [py, str(script), "release", "{path}"]})
    refs = list(src.discover())
    assert [(r.asset_id, r.filename, r.size_bytes) for r in refs] == [("u-1", "BIG.MOV", 7)]
    got = src.fetch(refs[0], tmp_path / "scratch")
    assert got.owned and open(got.path, "rb").read() == b"1234567"
    src.release(refs[0], got)
    assert not os.path.exists(got.path) and os.path.exists(got.path + ".released")


def test_command_source_reports_bad_output_and_failures(tmp_path):
    py = sys.executable
    bad = build_source({"type": "command", "discover": [py, "-c", "print('not json')"], "fetch": ["true"]})
    with pytest.raises(AdapterError):
        list(bad.discover())
    failing = build_source({"type": "command", "discover": ["true"], "fetch": [py, "-c", "import sys; sys.exit(4)"]})
    with pytest.raises(AdapterError):
        failing.fetch(AssetRef("a", "A.MOV", 1), tmp_path)
    nofile = build_source({"type": "command", "discover": ["true"], "fetch": ["true"]})
    with pytest.raises(AdapterError):
        nofile.fetch(AssetRef("a", "A.MOV", 1), tmp_path)  # the command exited 0 but wrote nothing


def test_command_sink_returns_the_reference_the_command_prints(tmp_path):
    py = sys.executable
    sink = build_sink({"type": "command", "upload": [py, "-c", "print('noise'); print('ref-42')"], "confirm": ["true"]})
    assert sink.upload(tmp_path / "x", CLIP) == "ref-42" and sink.can_confirm
    with pytest.raises(AdapterError):
        build_sink({"type": "command", "upload": [py, "-c", "import sys; sys.exit(1)"]}).upload(tmp_path / "x", CLIP)


def test_unknown_adapter_types_and_options_are_refused():
    with pytest.raises(AdapterError):
        build_source({"type": "ftp"})
    with pytest.raises(AdapterError):
        build_sink({"type": "folder", "dest": "x", "nonsense": 1})


def test_folder_sink_maps_the_confirm_exit_codes(tmp_path):
    script = tmp_path / "confirm.py"
    script.write_text("import sys; sys.exit(int(sys.argv[1]))")

    def sink(code):
        return FolderSink(str(tmp_path / "watch"), confirm_cmd=[sys.executable, str(script), str(code)])
    assert sink(0).confirm("ref", CLIP) is True
    assert sink(1).confirm("ref", CLIP) is False
    with pytest.raises(IntegrityError):
        sink(2).confirm("ref", CLIP)
    with pytest.raises(AdapterError) as e:
        sink(7).confirm("ref", CLIP)
    assert not isinstance(e.value, IntegrityError)


def test_folder_sink_never_replaces_a_different_file_that_holds_the_clips_name(tmp_path):
    """Two sources with the same file name (IMG_0001.MOV of two years) give clips with the same name. The second must
    not overwrite the first in the watched folder: the watcher may already have taken it in (S6)."""
    watch = tmp_path / "watch"
    other = write_file(watch / "X.part01of02.MOV", 33)  # another asset's clip, already in place
    before = other.read_bytes()
    clip = write_file(tmp_path / "scratch" / "X.part01of02.MOV", 10)
    with pytest.raises(IntegrityError, match="never rewritten"):
        FolderSink(str(watch)).upload(clip, CLIP)
    assert other.read_bytes() == before and clip.exists()
    assert not list((tmp_path / "watch.staging").glob("*"))  # nothing was staged either


@pytest.mark.parametrize("name", ["../../Pictures/IMG_1.MOV", "/abs/IMG_1.MOV", "sub/IMG_1.MOV", "..", ""])
def test_command_source_refuses_a_file_name_that_carries_a_path(tmp_path, name):
    """fetch writes {dest}/{filename} and release deletes that path, so a discover line must not steer it elsewhere."""
    import json
    listing = tmp_path / "discover.jsonl"
    listing.write_text(json.dumps({"id": "a", "filename": name, "size": 1}) + "\n")
    src = build_source({"type": "command", "discover": ["cat", str(listing)], "fetch": ["true"]})
    with pytest.raises(AdapterError, match="bad line"):
        list(src.discover())


def test_done_dir_inside_the_source_folder_is_refused(tmp_path):
    """A moved original would be discovered again under its new path, as a new asset, on every run."""
    root = tmp_path / "in"
    for bad in (root / "done", root):
        with pytest.raises(AdapterError, match="inside the source folder"):
            FolderSource(str(root), release="move", done_dir=str(bad))
    FolderSource(str(root), release="move", done_dir=str(tmp_path / "done"))


def test_folder_sink_withdraws_only_a_drop_file_that_still_has_the_clips_size(tmp_path):
    watch = tmp_path / "watch"
    clip = write_file(tmp_path / "scratch" / "X.part01of02.MOV", 10)
    sink = FolderSink(str(watch))
    sink.upload(clip, CLIP)
    sink.withdraw("ref", CLIP)
    assert not (watch / CLIP.filename).exists() and clip.exists()  # the scratch clip is the pipeline's to delete
    sink.withdraw("ref", CLIP)  # already gone: a resume after a crash, not an error
    other = write_file(watch / CLIP.filename, 33)  # a file of another size under the clip's name
    sink.withdraw("ref", CLIP)
    assert other.stat().st_size == 33


def test_folder_sink_never_withdraws_a_path_it_was_told_to_keep(tmp_path):
    """If the drop folder were the source folder, the drop 'copy' of a pass-through clip would be the original."""
    original = write_file(tmp_path / "in" / CLIP.filename, 10)
    FolderSink(str(tmp_path / "in")).withdraw("ref", CLIP, keep=(str(tmp_path / "in" / "." / CLIP.filename),))
    assert original.exists()


def test_folder_sink_reports_a_second_copy_on_the_same_volume_unless_it_hard_links(tmp_path):
    assert FolderSink(str(tmp_path / "watch")).copies_onto(tmp_path / "scratch") is True
    assert FolderSink(str(tmp_path / "watch"), mode="hardlink").copies_onto(tmp_path / "scratch") is False


def test_command_sink_withdraws_only_through_its_own_optional_command(tmp_path):
    marker = tmp_path / "withdrawn"
    py = sys.executable
    build_sink({"type": "command", "upload": ["true"], "confirm": ["true"]}).withdraw("ref", CLIP)  # nothing to run
    sink = build_sink({"type": "command", "upload": ["true"], "confirm": ["true"],
                       "withdraw": [py, "-c", f"open({str(marker)!r},'w').write('{{name}}')"]})
    sink.withdraw("ref", CLIP)
    assert marker.read_text() == CLIP.filename
    with pytest.raises(AdapterError, match="withdraw command failed"):
        build_sink({"type": "command", "upload": ["true"], "withdraw": ["false"]}).withdraw("ref", CLIP)


def test_a_tilde_at_the_start_of_a_template_argument_is_the_home_folder(tmp_path, monkeypatch):
    """No shell runs a command, so lofbridge expands `~` itself: in the configured arguments, never in a value."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    p = run_command([sys.executable, "-c", "import sys; print(sys.argv[1:])", "~/.pyicloud", "~", "a~/b", "{name}"],
                    {"name": "~/not-expanded"})
    home = str(tmp_path / "home")
    assert p.stdout.strip() == str([home + "/.pyicloud", home, "a~/b", "~/not-expanded"])


def test_a_prepare_command_that_has_nothing_to_pull_is_not_an_error(tmp_path):
    py = sys.executable
    assert FolderSource(str(tmp_path), prepare_cmd=[py, "-c", "import sys; sys.exit(10)"]).prepare() == "nothing to pull"
    assert FolderSource(str(tmp_path), prepare_cmd=[py, "-c", "pass"]).prepare() == "pulled"
    assert FolderSource(str(tmp_path)).prepare() == "" and not FolderSource(str(tmp_path)).pulls
    cmd = build_source({"type": "command", "discover": ["true"], "fetch": ["true"],
                        "prepare": [py, "-c", "import sys; sys.exit(10)"]})
    assert cmd.pulls and cmd.prepare() == "nothing to pull"
    with pytest.raises(AdapterError, match="prepare command failed"):
        build_source({"type": "command", "discover": ["true"], "fetch": ["true"], "prepare": ["false"]}).prepare()


def test_a_folder_that_its_puller_has_not_created_yet_is_empty_not_an_error(tmp_path):
    assert list(FolderSource(str(tmp_path / "incoming"), prepare_cmd=["true"]).discover()) == []
    with pytest.raises(AdapterError, match="does not exist"):
        list(FolderSource(str(tmp_path / "incoming")).discover())
