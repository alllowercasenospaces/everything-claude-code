"""The specification must document every configuration key and every test it names."""
import re
from pathlib import Path

from lofbridge.config import Config, to_plain

ROOT = Path(__file__).resolve().parents[1]
SPEC = (ROOT / "docs" / "SPEC.md").read_text()


def flat(d, prefix=""):
    for k, v in d.items():
        key = f"{prefix}{k}"
        if key in ("source", "sink"):
            continue
        if isinstance(v, dict) and key != "macos.env":
            yield from flat(v, key + ".")
        else:
            yield key


def test_every_configuration_key_is_documented():
    missing = [k for k in flat(to_plain(Config())) if f"`{k}`" not in SPEC]
    assert missing == []


def test_every_test_named_in_the_spec_exists():
    names = set(re.findall(r"`(test_[a-z0-9_]+)`", SPEC))
    source = "\n".join(p.read_text() for p in (ROOT / "tests").rglob("test_*.py"))
    absent = sorted(n for n in names if f"def {n}(" not in source)
    assert absent == [], absent


def test_every_relative_link_in_the_docs_resolves():
    for md in [ROOT / "README.md", *(ROOT / "docs").glob("*.md")]:
        for target in re.findall(r"\]\((?!https?:)([^)#]+)", md.read_text()):
            assert (md.parent / target).exists(), f"{md.name}: {target}"
