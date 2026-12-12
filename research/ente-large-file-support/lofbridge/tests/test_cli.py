"""End-to-end through the command line, with real ffmpeg for the cutting commands."""
import json

import pytest
import yaml
from fakes import write_file
from ffhelpers import have_ffmpeg, make_video

from lofbridge.cli import main


def write_cfg(tmp_path, **extra):
    cfg = {"paths": {"state_dir": str(tmp_path / "state")}, "disk": {"reserve_bytes": 0},
           "pipeline": {"batch_size": 0},
           "source": {"type": "folder", "root": str(tmp_path / "in"), "settle_seconds": 0},
           "sink": {"type": "folder", "dest": str(tmp_path / "watch"), "trust_handover": True}}
    cfg.update(extra)
    p = tmp_path / "cfg.yaml"
    p.write_text(yaml.safe_dump(cfg))
    return str(p)


def test_run_status_and_idempotence(tmp_path, capsys):
    write_file(tmp_path / "in" / "A.MOV", 1000)
    write_file(tmp_path / "in" / "B.HEIC", 500)
    cfg = write_cfg(tmp_path)
    assert main(["run", "--once", "--config", cfg]) == 0
    # trust_handover confirmed each file by its presence in the watch folder, which proves nothing about Ente, so the
    # copies stay there for the desktop app (a proven confirmation withdraws them: tests/test_pipeline.py, OT-1)
    assert sorted(x.name for x in (tmp_path / "watch").iterdir()) == ["A.MOV", "B.HEIC"]
    assert (tmp_path / "in" / "A.MOV").exists()  # the original is untouched
    capsys.readouterr()
    assert main(["status", "--config", cfg]) == 0
    assert json.loads(capsys.readouterr().out.split("\n}")[0] + "\n}") == {"RELEASED": 2}
    assert main(["run", "--once", "--config", cfg]) == 0  # nothing new: a second run changes nothing
    assert len(list((tmp_path / "state" / "manifests").glob("*.clipset.json"))) == 2


def test_a_failing_puller_does_not_fail_the_run_and_status_names_it(tmp_path, capsys):
    import sys
    cfg = write_cfg(tmp_path, source={"type": "folder", "root": str(tmp_path / "in"), "settle_seconds": 0,
                                      "prepare_cmd": [sys.executable, "-c", "import sys; sys.exit('session expired')"]})
    assert main(["run", "--once", "--config", cfg]) == 0
    capsys.readouterr()
    assert main(["status", "--config", cfg]) == 0
    assert "PULLER: 1 failure(s) in a row" in capsys.readouterr().out


def test_dry_run_writes_nothing(tmp_path, capsys):
    write_file(tmp_path / "in" / "A.MOV", 1000)
    cfg = write_cfg(tmp_path)
    assert main(["run", "--dry-run", "--config", cfg]) == 0
    assert "A.MOV" in capsys.readouterr().out and not (tmp_path / "watch").exists()


def test_a_bad_config_is_a_clear_error(tmp_path, capsys):
    p = tmp_path / "bad.yaml"
    p.write_text("policy:\n  overlap_second: 2\n")
    assert main(["params", "--config", str(p)]) == 2
    assert "did you mean overlap_seconds" in capsys.readouterr().err


def test_stop_and_resume_toggle_the_stop_file(tmp_path):
    cfg = write_cfg(tmp_path)
    assert main(["stop", "--config", cfg]) == 0 and (tmp_path / "state" / "STOP").exists()
    assert main(["stop", "--resume", "--config", cfg]) == 0 and not (tmp_path / "state" / "STOP").exists()


def test_launchd_prints_a_plist(tmp_path, capsys):
    assert main(["launchd", "--config", write_cfg(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("<?xml") and "local.lofbridge" in out and "caffeinate" in out


@pytest.mark.ffmpeg
@pytest.mark.skipif(not have_ffmpeg(), reason="needs ffmpeg with libx265")
def test_plan_and_split_a_real_video(tmp_path, capsys):
    src = make_video(tmp_path / "CLIP.MOV", seconds=36)
    size = src.stat().st_size
    policy = {"passthrough_below_bytes": size // 5, "halves_up_to_bytes": size // 3,
              "chunk_target_bytes": size // 3, "clip_max_bytes": size // 3 + size // 20,
              "ente_cap_bytes": size // 2, "overlap_seconds": 2.0}
    cfg = write_cfg(tmp_path, policy=policy)
    assert main(["plan", str(src), "--config", cfg]) == 0
    assert "CHUNKS".lower() in capsys.readouterr().out.lower()
    out = tmp_path / "out"
    assert main(["split", str(src), "--out", str(out), "--config", cfg]) == 0
    manifest = json.loads((out / "CLIP.MOV.clipset.json").read_text())
    names = [c["filename"] for c in manifest["clips"]]
    assert len(names) >= 3 and all((out / n).is_file() for n in names)
    assert manifest["source"]["bytes"] == size and manifest["policy"] == "chunks"
    assert main(["split", str(src), "--out", str(tmp_path / "dry"), "--dry-run", "--config", cfg]) == 0
    assert not (tmp_path / "dry").exists()


@pytest.mark.ffmpeg
@pytest.mark.skipif(not have_ffmpeg(), reason="needs ffmpeg with libx265")
def test_split_prints_and_records_what_the_cut_cannot_carry(tmp_path, capsys, monkeypatch):
    from lofbridge import cli
    src = make_video(tmp_path / "CLIP.MOV", seconds=36)
    size = src.stat().st_size
    policy = {"passthrough_below_bytes": size // 5, "halves_up_to_bytes": size // 3, "chunk_target_bytes": size // 3,
              "clip_max_bytes": size // 3 + size // 20, "ente_cap_bytes": size // 2, "overlap_seconds": 2.0}
    cfg = write_cfg(tmp_path, policy=policy)
    monkeypatch.setattr(cli, "stream_notes", lambda facts, copies_data_tracks=False: ["Dolby Vision (profile 8): demo note"])
    out = tmp_path / "out"
    assert main(["split", str(src), "--out", str(out), "--config", cfg]) == 0
    assert "note: Dolby Vision (profile 8): demo note" in capsys.readouterr().out
    assert json.loads((out / "CLIP.MOV.clipset.json").read_text())["notes"] == ["Dolby Vision (profile 8): demo note"]


def test_launchd_needs_a_config_file_and_writes_its_absolute_path(tmp_path, capsys):
    assert main(["launchd"]) == 2
    out, err = capsys.readouterr()
    assert out == "" and "--config" in err
    cfg = write_cfg(tmp_path)
    assert main(["launchd", "--config", cfg]) == 0
    assert f"<string>{cfg}</string>" in capsys.readouterr().out


@pytest.mark.parametrize("layout", ["dest in root", "root in dest", "scratch in root", "same"])
def test_the_scratch_drop_and_source_folders_must_not_lie_inside_each_other(tmp_path, layout):
    from lofbridge.cli import build_pipeline
    from lofbridge.config import ConfigError, load_config
    root, dest, state = tmp_path / "in", tmp_path / "watch", tmp_path / "state"
    if layout == "dest in root":
        dest = root / "watch"
    elif layout == "root in dest":
        root = dest / "in"
    elif layout == "scratch in root":
        state = root / ".lofbridge"
    else:
        dest = root
    cfg = load_config({"paths": {"state_dir": str(state)}, "source": {"type": "folder", "root": str(root)},
                       "sink": {"type": "folder", "dest": str(dest), "trust_handover": True}})
    with pytest.raises(ConfigError, match="overlap"):
        build_pipeline(cfg)
    cfg = load_config({"paths": {"state_dir": str(tmp_path / "s2")}, "source": {"type": "folder", "root": str(tmp_path / "i2")},
                       "sink": {"type": "folder", "dest": str(tmp_path / "w2"), "trust_handover": True}})
    build_pipeline(cfg)
