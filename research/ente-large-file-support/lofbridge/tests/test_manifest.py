"""Oracle for WP-Q02, part 2: the sidecar manifest."""
import copy
import json

import pytest
from helpers import SCALED as P

from lofbridge.manifest import SCHEMA, build_manifest, validate_manifest
from lofbridge.model import ClipResult, ClipSpec, Plan, Policy, SourceInfo, ToolInfo

SHA = ["a" * 64, "b" * 64, "c" * 64, "d" * 64]


def make(policy=Policy.CHUNKS):
    # Three clips over a 300 s video; seams at 96 s and 192 s; 2 s overlap; scaled byte sizes.
    specs = (
        ClipSpec(1, 3, 0.0, 98.0, 0.0, 96.0, 98_000, 2.0),
        ClipSpec(2, 3, 96.0, 194.0, 96.0, 192.0, 98_000, 2.0),
        ClipSpec(3, 3, 192.0, 300.0, 192.0, 300.0, 56_000, 0.0),
    )
    plan = Plan(policy, policy, 252_000, 300.0, specs)
    source = SourceInfo("IMG_9.MOV", 252_000, SHA[3], 300.0, "2026-12-01T10:11:12Z", asset_id="A-1",
                        video={"codec": "hevc", "transfer": "arib-std-b67"})
    clips = [
        ClipResult(specs[0], "IMG_9.part01of03.MOV", 98_000, SHA[0], 0.0, "2026-12-01T10:11:12.000Z"),
        ClipResult(specs[1], "IMG_9.part02of03.MOV", 98_000, SHA[1], 96.0, "2026-12-01T10:12:48.000Z"),
        ClipResult(specs[2], "IMG_9.part03of03.MOV", 56_000, SHA[2], 192.0, "2026-12-01T10:14:24.000Z"),
    ]
    return build_manifest(source, plan, clips, ToolInfo(ffmpeg="6.1.1"), P)


def test_a_built_manifest_validates_clean():
    m = make()
    assert validate_manifest(m) == []


def test_layout_and_json_round_trip():
    m = make()
    assert m["schema"] == SCHEMA == "lofbridge.clipset/1"
    assert m["policy"] == "chunks" and m["overlap_seconds"] == 2.0
    assert m["limits"]["clip_max_bytes"] == P.clip_max_bytes
    assert m["source"]["filename"] == "IMG_9.MOV" and m["source"]["duration_s"] == 300.0
    assert [c["index"] for c in m["clips"]] == [1, 2, 3]
    c = m["clips"][1]
    for key in ("count", "filename", "bytes", "sha256", "start_s", "end_s", "auth_start_s", "auth_end_s",
                "overlap_with_next_s", "first_pts_s", "creation_time"):
        assert key in c
    assert json.loads(json.dumps(m)) == m


def _mut(fn):
    m = copy.deepcopy(make())
    fn(m)
    return m


@pytest.mark.parametrize("name,fn,needle", [
    ("schema", lambda m: m.__setitem__("schema", "other/9"), "schema"),
    ("missing sha", lambda m: m["clips"][1].pop("sha256"), "sha256"),
    ("bad sha", lambda m: m["clips"][0].__setitem__("sha256", "XYZ"), "sha256"),
    ("duplicate filename", lambda m: m["clips"][1].__setitem__("filename", m["clips"][0]["filename"]), "filename"),
    ("path in filename", lambda m: m["clips"][1].__setitem__("filename", "x/y.MOV"), "filename"),
    ("bad index", lambda m: m["clips"][1].__setitem__("index", 5), "index"),
    ("wrong count", lambda m: m["clips"][2].__setitem__("count", 4), "count"),
    ("gap between clips", lambda m: m["clips"][1].__setitem__("auth_start_s", 101.0), "tile"),
    ("short coverage", lambda m: m["clips"][2].__setitem__("auth_end_s", 290.0), "duration"),
    ("overlap too small", lambda m: m["clips"][0].__setitem__("end_s", 96.5), "overlap"),
    ("overlap field wrong", lambda m: m["clips"][0].__setitem__("overlap_with_next_s", 7.0), "overlap"),
    ("clip too big", lambda m: m["clips"][0].__setitem__("bytes", P.clip_max_bytes + 1), "bytes"),
    ("zero bytes", lambda m: m["clips"][0].__setitem__("bytes", 0), "bytes"),
    ("start differs from auth start", lambda m: m["clips"][1].__setitem__("start_s", 90.0), "start"),
])
def test_validation_names_the_problem(name, fn, needle):
    problems = validate_manifest(_mut(fn))
    assert problems, f"{name}: expected at least one problem"
    assert needle in " | ".join(problems).lower(), f"{name}: {problems}"


@pytest.mark.parametrize("junk", [None, [], "text", 7, {}, {"schema": SCHEMA}])
def test_validation_never_raises_on_malformed_input(junk):
    assert validate_manifest(junk)  # type: ignore[arg-type]


def test_passthrough_manifest_has_one_untouched_clip():
    spec = ClipSpec(1, 1, 0.0, 60.0, 0.0, 60.0, 60_000, 0.0)
    plan = Plan(Policy.PASSTHROUGH, Policy.PASSTHROUGH, 60_000, 60.0, (spec,))
    source = SourceInfo("IMG_1.MOV", 60_000, SHA[0], 60.0, None)
    clips = [ClipResult(spec, "IMG_1.MOV", 60_000, SHA[0], 0.0, None)]
    m = build_manifest(source, plan, clips, ToolInfo(), P)
    assert validate_manifest(m) == []
    m["clips"][0]["sha256"] = SHA[1]
    assert any("passthrough" in p.lower() for p in validate_manifest(m))
