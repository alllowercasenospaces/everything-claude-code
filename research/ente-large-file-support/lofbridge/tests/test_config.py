"""The shipped parameters.yaml must stay in step with the code, and bad input must name its key."""
from pathlib import Path

import pytest

from lofbridge.config import Config, ConfigError, load_config, parse_size, to_plain

YAML = Path(__file__).resolve().parents[1] / "parameters.yaml"


def test_parameters_yaml_loads_and_only_overrides_what_it_documents():
    cfg = load_config(YAML)
    base = Config()
    plain, default = to_plain(cfg), to_plain(base)
    # The shipped file documents a folder source and a folder sink; everything else equals the code defaults.
    for key in ("policy", "split", "verify", "paths", "disk", "pipeline", "confirm", "macos", "logging"):
        assert plain[key] == default[key], key
    assert plain["source"]["type"] == "folder" and plain["sink"]["type"] == "folder"


def test_defaults_are_the_owners_rules():
    p = Config().policy
    assert (p.passthrough_below_bytes, p.halves_up_to_bytes, p.chunk_target_bytes, p.overlap_seconds) == (
        9_900_000_000, 19_800_000_000, 9_800_000_000, 2.0)
    assert p.clip_max_bytes < p.ente_cap_bytes == 10 * 1024**3


@pytest.mark.parametrize("value,want", [("9.8GB", 9_800_000_000), ("10GiB", 10 * 1024**3), (5, 5), ("1 MB", 10**6),
                                        (2.0, 2), ("512", 512)])
def test_sizes_accept_units(value, want):
    assert parse_size(value) == want


@pytest.mark.parametrize("bad", ["lots", "9.8 parsecs", True, [1], "-5GB", None])
def test_bad_sizes_are_refused(bad):
    with pytest.raises(ConfigError):
        parse_size(bad)


@pytest.mark.parametrize("data,fragment", [
    ({"policy": {"overlap_second": 2}}, "did you mean overlap_seconds"),
    ({"pipeline": {"batch_size": "many"}}, "pipeline.batch_size"),
    ({"policy": {"chunk_target_bytes": "11GB"}}, "chunk_target_bytes"),
    ({"verify": {"enabled": "yes"}}, "verify.enabled"),
    ({"mystery": 1}, "mystery"),
    ({"policy": 3}, "expected a mapping"),
])
def test_bad_config_names_the_key(data, fragment):
    with pytest.raises(ConfigError) as e:
        load_config(data)
    assert fragment in str(e.value)


def test_lists_become_tuples_and_units_work_inside_policy():
    cfg = load_config({"policy": {"chunk_target_bytes": "9.7GB"}, "pipeline": {"retry_backoff_s": [1, 2, 3]},
                       "macos": {"caffeinate_flags": ["-i"]}})
    assert cfg.policy.chunk_target_bytes == 9_700_000_000
    assert cfg.pipeline.retry_backoff_s == (1, 2, 3) and cfg.macos.caffeinate_flags == ("-i",)
