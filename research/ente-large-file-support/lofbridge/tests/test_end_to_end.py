"""The whole chain on real media: originals folder, real ffmpeg, drop folder, a stand-in for Ente's album listing,
confirmation by name, hash and stored size, withdrawal from the drop folder, release; then the video is rebuilt from
copies of the clips taken just before they left the drop folder, and compared."""
import json
import shutil
import sys
from pathlib import Path

import pytest
from ffhelpers import have_ffmpeg, make_video

from lofbridge.adapters import build_sink, build_source
from lofbridge.cli import main
from lofbridge.config import load_config
from lofbridge.engine import FfmpegEngine
from lofbridge.pipeline import Pipeline
from lofbridge.state import AssetState as A
from lofbridge.state import StateStore

pytestmark = [pytest.mark.ffmpeg, pytest.mark.skipif(not have_ffmpeg(), reason="needs ffmpeg with libx265 and aac")]

SRC_DIR = str(Path(__file__).resolve().parents[1] / "src")

# What `ente photos file list --album NAME --json` would print for the files that the desktop app has taken in.
FAKE_ENTE = '''
import base64, hashlib, json, sys
from pathlib import Path
watch = Path(sys.argv[1])
items = []
for i, p in enumerate(sorted(watch.glob("*.MOV"))):
    h = hashlib.blake2b(digest_size=64)
    h.update(p.read_bytes())
    n = p.stat().st_size
    items.append({"id": i, "name": p.name, "hash": base64.b64encode(h.digest()).decode(),
                  "sizeBytes": n + 17 * -(-n // (4 * 1024 * 1024))})
print(json.dumps(items))
'''


@pytest.mark.parametrize("open_gop", [False, True], ids=["closed-gop", "open-gop"])
def test_original_to_confirmed_clips_to_an_identical_rebuild(tmp_path, monkeypatch, capsys, open_gop):
    monkeypatch.setenv("PYTHONPATH", SRC_DIR)  # the confirm command runs as a separate process
    originals, done, watch = tmp_path / "originals", tmp_path / "done", tmp_path / "watch"
    originals.mkdir()
    src = make_video(originals / "IMG_0001.MOV", seconds=36, open_gop=open_gop)
    size = src.stat().st_size
    fake = tmp_path / "fake_ente.py"
    fake.write_text(FAKE_ENTE)
    cfg = load_config({
        "policy": {"passthrough_below_bytes": size // 5, "halves_up_to_bytes": size // 3, "chunk_target_bytes": size // 3,
                   "clip_max_bytes": size // 3 + size // 20, "ente_cap_bytes": size // 2, "overlap_seconds": 2.0},
        "paths": {"state_dir": str(tmp_path / "state")}, "disk": {"reserve_bytes": 0},
        "source": {"type": "folder", "root": str(originals), "settle_seconds": 0, "release": "move", "done_dir": str(done)},
        "sink": {"type": "folder", "dest": str(watch),
                 "confirm_cmd": [sys.executable, "-m", "lofbridge.confirm_ente", "--album", "Videos", "--name", "{name}",
                                 "--hash", "{blake2b}", "--size", "{stored_size}",
                                 "--ente-cmd", sys.executable, str(fake), str(watch)]},
        "confirm": {"required": True, "timeout_s": 120, "poll_s": 0.2},
    })
    store = StateStore(":memory:")
    sink = build_sink(cfg.sink)
    saved = tmp_path / "saved"  # what Ente holds: each clip as it was when the confirmation passed
    saved.mkdir()
    withdraw = sink.withdraw

    def save_then_withdraw(ref, clip, *, keep=()):
        shutil.copy2(watch / clip.filename, saved / clip.filename)
        withdraw(ref, clip, keep=keep)
    sink.withdraw = save_then_withdraw
    pipeline = Pipeline(cfg, store, build_source(cfg.source), sink, FfmpegEngine(cfg))

    report = pipeline.run_once()

    assert (report.released, report.failed, report.quarantined) == (1, 0, 0), store.summary()
    row = store.assets_in_state(A.RELEASED)[0]
    assert list(watch.iterdir()) == []  # every clip left the drop folder once Ente confirmed it
    clips = sorted(saved.glob("IMG_0001.part*.MOV"))
    assert len(clips) >= 3 and [c.name for c in clips] == [c.filename for c in store.clips(row.asset_id)]
    assert all(c.stat().st_size < cfg.policy.clip_max_bytes for c in clips)
    assert not list(pipeline.paths["scratch"].rglob("*.MOV"))  # every clip was purged after confirmation
    assert (done / "IMG_0001.MOV").stat().st_size == size and not (originals / "IMG_0001.MOV").exists()
    manifest_file = next(pipeline.paths["manifests"].glob("*.clipset.json"))
    manifest = json.loads(manifest_file.read_text())
    assert [c["filename"] for c in manifest["clips"]] == [c.name for c in clips]

    capsys.readouterr()
    rebuilt = tmp_path / "REBUILT.MOV"
    assert main(["join", str(manifest_file), "--dir", str(saved), "--out", str(rebuilt), "--compare",
                 str(done / "IMG_0001.MOV")]) == 0
    assert "every packet equals the source" in capsys.readouterr().out
