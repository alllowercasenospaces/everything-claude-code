import dataclasses

import pytest

from lofbridge.params import ENTE_CAP_BYTES, ParamError, Params


def test_defaults_match_the_owners_rules():
    p = Params()
    assert p.passthrough_below_bytes == 9_900_000_000
    assert p.halves_up_to_bytes == 19_800_000_000
    assert p.chunk_target_bytes == 9_800_000_000
    assert p.overlap_seconds == 2.0
    assert ENTE_CAP_BYTES == 10_737_418_240
    assert p.chunk_target_bytes <= p.clip_max_bytes < p.ente_cap_bytes


def test_params_are_frozen():
    with pytest.raises(dataclasses.FrozenInstanceError):
        Params().overlap_seconds = 3.0  # type: ignore[misc]


@pytest.mark.parametrize("kw", [
    {"overlap_seconds": -0.1},
    {"passthrough_below_bytes": 0},
    {"passthrough_below_bytes": 20_000_000_000},  # above halves_up_to_bytes
    {"chunk_target_bytes": 10_500_000_000},  # above clip_max_bytes
    {"clip_max_bytes": 10_737_418_240},  # not below Ente's cap
    {"passthrough_below_bytes": 9_900_000_000, "halves_up_to_bytes": 9_900_000_000, "clip_max_bytes": 9_000_000_000,
     "chunk_target_bytes": 9_000_000_000},  # passthrough above clip max
])
def test_invalid_parameter_sets_are_rejected(kw):
    with pytest.raises(ParamError):
        Params(**kw)
