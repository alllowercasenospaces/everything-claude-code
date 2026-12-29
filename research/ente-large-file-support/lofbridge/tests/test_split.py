"""Stream mapping of the cut command, with a stand-in for ffmpeg."""
import subprocess
from pathlib import Path

import pytest

from lofbridge.model import ClipSpec
from lofbridge.split import SplitError, SplitSettings, cut_clip

SPEC = ClipSpec(1, 2, 0.0, 12.0, 0.0, 10.0, 1, 2.0)


def fake_run(calls, fail_when=lambda n: False):
    def run(cmd, **kw):
        calls.append(cmd)
        if fail_when(len(calls)):
            return subprocess.CompletedProcess(cmd, 1, "", "could not write the track")
        Path(cmd[-1]).write_bytes(b"clip bytes")
        return subprocess.CompletedProcess(cmd, 0, "", "")
    return run


def mapping(cmd):
    return cmd[cmd.index("-map"):cmd.index("-c")]


def test_data_tracks_are_not_copied_by_default(tmp_path):
    calls = []
    cut_clip("in.MOV", SPEC, tmp_path, "c.MOV", SplitSettings(), run=fake_run(calls))
    assert len(calls) == 1 and mapping(calls[0]) == ["-map", "0:v?", "-map", "0:a?", "-map", "0:s?"]
    assert "-copy_unknown" not in calls[0]


def test_data_tracks_are_tried_first_when_asked_and_dropped_when_ffmpeg_cannot_write_them(tmp_path):
    calls = []
    cut_clip("in.MOV", SPEC, tmp_path, "c.MOV", SplitSettings(data_tracks=True),
             run=fake_run(calls, fail_when=lambda n: n == 1))
    assert [mapping(c)[:2] for c in calls] == [["-map", "0"], ["-map", "0:v?"]]
    assert "-copy_unknown" in calls[0] and "-copy_unknown" not in calls[1]


def test_without_the_retry_a_data_track_failure_is_an_error(tmp_path):
    calls = []
    settings = SplitSettings(data_tracks=True, retry_without_data_streams=False)
    with pytest.raises(SplitError, match="could not write the track"):
        cut_clip("in.MOV", SPEC, tmp_path, "c.MOV", settings, run=fake_run(calls, fail_when=lambda n: True))
    assert len(calls) == 1 and not list(tmp_path.glob("*.partial"))


def test_a_clip_is_never_written_over_its_own_source(tmp_path):
    """A source below the cut threshold yields one clip that keeps the source's name; `--out` may be its own folder."""
    src = tmp_path / "c.MOV"
    src.write_bytes(b"the original")
    calls = []
    with pytest.raises(SplitError, match="over its own source"):
        cut_clip(src, ClipSpec(1, 1, 0.0, 12.0, 0.0, 12.0, 1, 0.0), tmp_path, "c.MOV", SplitSettings(), run=fake_run(calls))
    assert calls == [] and src.read_bytes() == b"the original" and not list(tmp_path.glob("*.partial"))
