"""Every shipped example must load, build its adapters, and keep the safety settings on."""
from pathlib import Path

import pytest

from lofbridge.adapters import build_sink, build_source
from lofbridge.config import load_config

EXAMPLES = sorted((Path(__file__).resolve().parents[1] / "docs" / "examples").glob("*.yaml"))


def test_the_examples_exist():
    assert [p.name for p in EXAMPLES] == ["folder-to-ente-watch.yaml", "icloudpd-window.yaml", "photos-library-osxphotos.yaml"]


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_example_loads_and_builds_its_adapters(path, tmp_path):
    cfg = load_config(path)
    source, sink = build_source({**cfg.source, **({"root": str(tmp_path)} if cfg.source["type"] == "folder" else {})}), \
        build_sink(cfg.sink)
    assert cfg.confirm.required is True  # no example trusts an unconfirmed upload
    assert sink.can_confirm is True
    assert hasattr(source, "discover")


def _words(value):
    """Yield every string in a nested config value, so comments never trip the check."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _words(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _words(item)


FORBIDDEN_TOKENS = ("delete", "keep-icloud", "remove-after", "trust_handover")


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_no_example_asks_any_tool_to_delete_or_trust_blindly(path):
    cfg = load_config(path)
    for section in (cfg.source, cfg.sink):
        for word in _words(section):
            assert not any(token in word.lower() for token in FORBIDDEN_TOKENS), (path.name, word)


def test_every_example_confirm_command_uses_the_placeholders_the_sink_supplies():
    for path in EXAMPLES:
        cfg = load_config(path)
        cmd = cfg.sink["confirm_cmd"]
        assert all(token in cmd for token in ("{name}", "{blake2b}", "{stored_size}")), path.name
