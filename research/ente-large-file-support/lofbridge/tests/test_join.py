"""Joining clips must give back every packet of the source, byte for byte."""
import json
import shutil

import pytest
import yaml
from ffhelpers import have_ffmpeg, make_video

from lofbridge.cli import main
from lofbridge.join import JoinError, join_clips
from lofbridge.packets import payload_packets
from lofbridge.probe import hdr_signature, probe_facts

pytestmark = [pytest.mark.ffmpeg, pytest.mark.skipif(not have_ffmpeg(), reason="needs ffmpeg with libx265 and aac")]


@pytest.fixture(scope="module", params=[False, True], ids=["closed-gop", "open-gop"])
def split_set(tmp_path_factory, request):
    d = tmp_path_factory.mktemp("join")
    src = make_video(d / "SRC.MOV", seconds=36, open_gop=request.param)
    size = src.stat().st_size
    cfg = d / "cfg.yaml"
    cfg.write_text(yaml.safe_dump({"policy": {
        "passthrough_below_bytes": size // 5, "halves_up_to_bytes": size // 3, "chunk_target_bytes": size // 3,
        "clip_max_bytes": size // 3 + size // 20, "ente_cap_bytes": size // 2, "overlap_seconds": 2.0}}))
    out = d / "clips"
    assert main(["split", str(src), "--out", str(out), "--config", str(cfg)]) == 0
    return src, out, json.loads((out / "SRC.MOV.clipset.json").read_text())


def test_join_reproduces_every_video_and_audio_packet(split_set, tmp_path):
    src, out, manifest = split_set
    assert len(manifest["clips"]) >= 3
    rep = join_clips(manifest, out, tmp_path / "JOINED.MOV")
    assert rep.clips == len(manifest["clips"]) and abs(rep.duration - 36.0) < 0.2
    assert payload_packets(tmp_path / "JOINED.MOV") == payload_packets(src)  # exact, both streams


def test_join_keeps_hdr_signalling_and_the_first_clips_metadata(split_set, tmp_path):
    src, out, manifest = split_set
    join_clips(manifest, out, tmp_path / "J.MOV")
    joined, original = probe_facts(tmp_path / "J.MOV"), probe_facts(src)
    assert hdr_signature(joined) == hdr_signature(original)
    assert joined["tags"]["com.apple.quicktime.creationdate"] == original["tags"]["com.apple.quicktime.creationdate"]
    assert joined["tags"]["com.apple.quicktime.location.iso6709"] == original["tags"]["com.apple.quicktime.location.iso6709"]


def test_join_refuses_a_clip_that_was_altered(split_set, tmp_path):
    _src, out, manifest = split_set
    work = tmp_path / "clips"
    shutil.copytree(out, work)
    victim = work / manifest["clips"][1]["filename"]
    data = bytearray(victim.read_bytes())
    data[len(data) // 2] ^= 0xFF
    victim.write_bytes(bytes(data))
    with pytest.raises(JoinError, match="SHA-256"):
        join_clips(manifest, work, tmp_path / "bad.MOV")
    assert not (tmp_path / "bad.MOV").exists()


def test_join_refuses_a_missing_clip_and_a_bad_manifest(split_set, tmp_path):
    _src, out, manifest = split_set
    work = tmp_path / "clips"
    shutil.copytree(out, work)
    (work / manifest["clips"][0]["filename"]).unlink()
    with pytest.raises(JoinError, match="missing"):
        join_clips(manifest, work, tmp_path / "x.MOV")
    with pytest.raises(JoinError, match="manifest"):
        join_clips({"schema": "nope"}, out, tmp_path / "y.MOV")


def test_a_single_clip_set_is_copied_unchanged(split_set, tmp_path):
    src, _out, _m = split_set
    from lofbridge.split import hash_file
    manifest = {"schema": "lofbridge.clipset/1", "tool": {}, "policy": "passthrough", "policy_requested": "passthrough",
                "overlap_seconds": 2.0, "limits": {}, "source": {"filename": "SRC.MOV", "bytes": src.stat().st_size,
                "sha256": hash_file(src)[0], "duration_s": 36.0, "creation_time": None, "asset_id": None, "video": {}},
                "clips": [{"index": 1, "count": 1, "filename": "SRC.MOV", "bytes": src.stat().st_size,
                           "sha256": hash_file(src)[0], "start_s": 0.0, "end_s": 36.0, "auth_start_s": 0.0,
                           "auth_end_s": 36.0, "overlap_with_next_s": 0.0}]}
    rep = join_clips(manifest, src.parent, tmp_path / "COPY.MOV")
    assert rep.clips == 1 and (tmp_path / "COPY.MOV").read_bytes() == src.read_bytes()


def test_the_command_line_can_prove_equality_with_the_source(split_set, tmp_path, capsys):
    src, out, _m = split_set
    code = main(["join", str(out / "SRC.MOV.clipset.json"), "--out", str(tmp_path / "CLI.MOV"), "--compare", str(src)])
    assert code == 0 and "every packet equals the source" in capsys.readouterr().out


def test_join_checks_clip_sizes_even_when_hash_checking_is_off(split_set, tmp_path):
    _src, out, manifest = split_set
    work = tmp_path / "clips"
    shutil.copytree(out, work)
    victim = work / manifest["clips"][0]["filename"]
    victim.write_bytes(victim.read_bytes() + b"\0")  # one extra byte
    with pytest.raises(JoinError, match="wrong size"):
        join_clips(manifest, work, tmp_path / "bad.MOV", verify_hashes=False)


def test_join_never_overwrites_an_existing_file(tmp_path, capsys):
    """`--out` may name the original itself (README quick start, before it was corrected): the file must survive."""
    original = tmp_path / "IMG_0001.MOV"
    original.write_bytes(b"the original")
    with pytest.raises(JoinError, match="already exists"):
        join_clips({"clips": []}, tmp_path, original)
    manifest = tmp_path / "m.clipset.json"
    manifest.write_text("{}")
    assert main(["join", str(manifest), "--out", str(original), "--compare", str(original)]) == 2
    assert "already exists" in capsys.readouterr().err and original.read_bytes() == b"the original"


def test_join_rebuilds_from_a_manifest_with_tagged_clip_names(split_set, tmp_path, capsys):
    """Same-named sources get tagged clip names (SPEC section 4); join reads the names from the manifest."""
    from lofbridge.naming import asset_tag, clip_filename
    src, out, manifest = split_set
    work = tmp_path / "clips"
    work.mkdir()
    tagged = json.loads(json.dumps(manifest))
    for c in tagged["clips"]:
        c["filename"] = clip_filename("SRC.MOV", c["index"], c["count"], tag=asset_tag("2022/SRC.MOV#1"))
        shutil.copy2(out / next(m["filename"] for m in manifest["clips"] if m["index"] == c["index"]), work / c["filename"])
    (work / "SRC.MOV.clipset.json").write_text(json.dumps(tagged))
    assert main(["join", str(work / "SRC.MOV.clipset.json"), "--out", str(tmp_path / "J.MOV"), "--compare", str(src)]) == 0
    assert "every packet equals the source" in capsys.readouterr().out
