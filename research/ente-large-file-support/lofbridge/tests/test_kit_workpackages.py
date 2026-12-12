"""The kit must be consistent: every package names real files, a real oracle, and a way to be judged."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WPS = json.loads((ROOT / "kit" / "workpackages.json").read_text())
MUTATION = ROOT / "kit" / "mutation_check.py"


def test_every_package_has_the_fields_the_loop_needs():
    assert WPS, "no work packages"
    ids = [w["id"] for w in WPS]
    assert len(ids) == len(set(ids))
    for w in WPS:
        assert {"id", "title", "prompt", "edit_globs", "test_cmd"} <= set(w), w["id"]
        assert re.fullmatch(r"WP-Q\d+", w["id"])
        assert w["edit_globs"] and all(isinstance(g, str) and not g.startswith("/") and ".." not in g for g in w["edit_globs"])
        assert set(w.get("depends_on", [])) <= set(ids)


def test_every_package_edits_files_that_exist_and_is_judged_by_an_oracle_that_exists():
    for w in WPS:
        for g in w["edit_globs"]:
            assert list(ROOT.glob(g)), f"{w['id']}: nothing matches {g}"
        oracles = re.findall(r"tests/[\w/]+\.py", w["test_cmd"])
        assert oracles and all((ROOT / o).is_file() for o in oracles), w["id"]
        assert any(o in w["prompt"] for o in oracles) or any(Path(o).name in w["prompt"] for o in oracles), w["id"]


def test_a_package_may_never_edit_a_test_the_spec_or_the_parameters():
    for w in WPS:
        for g in w["edit_globs"]:
            assert not g.startswith(("tests/", "docs/")) and g not in ("parameters.yaml", "kit/*"), (w["id"], g)


def test_the_spec_lists_every_package_in_the_kit():
    spec = (ROOT / "docs" / "SPEC.md").read_text()
    for w in WPS:
        assert w["id"] in spec, w["id"]


def test_the_kit_documents_exist_and_name_each_other():
    for name in ("BRIEF.md", "README.md", "FABLE_EVALUATOR.md", "OPUS_TODO.template.md", "PR_BODY.md"):
        assert (ROOT / "kit" / name).is_file(), name
    readme = (ROOT / "kit" / "README.md").read_text()
    for name in ("BRIEF.md", "FABLE_EVALUATOR.md", "OPUS_TODO.template.md", "workpackages.json", "qwen_loop.py",
                 "mutation_check.py", "check_fork_patches.sh", "agent_openai_compat.py", "PR_BODY.md"):
        assert name in readme, f"kit/README.md does not mention {name}"


def test_no_text_file_carries_a_personal_path_address_or_link():
    banned = [re.compile(p) for p in (r"/home/[a-z]", r"/Users/[A-Za-z]", r"/root/", r"/tmp/claude",
                                      r"[\w.+-]+@[\w-]+\.(com|net|org)\b", r"claude\.ai/(code|artifact)", r"session_[0-9A-Za-z]{12,}")]
    allowed_mail = {"someone@example.com", "u@example.com"}
    this = Path(__file__).resolve()
    for path in ROOT.rglob("*"):
        if (not path.is_file() or path.resolve() == this or ".git" in path.parts or "__pycache__" in path.parts
                or path.suffix in (".pyc", ".sqlite", ".db") or "STATUS" in path.parts):
            continue
        try:
            text = path.read_text()
        except UnicodeDecodeError:
            continue
        for pat in banned:
            for m in pat.finditer(text):
                assert m.group(0) in allowed_mail or "example" in m.group(0), f"{path.relative_to(ROOT)}: {m.group(0)}"


def test_every_mutated_line_still_exists_exactly_once():
    p = subprocess.run([sys.executable, str(MUTATION), "--verify-sources"], capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr


def test_the_mutation_check_kills_a_mutant_and_reports_it():
    p = subprocess.run([sys.executable, str(MUTATION), "--only", "B1"], capture_output=True, text=True, timeout=300)
    assert p.returncode == 0, p.stdout + p.stderr
    assert "B1" in p.stdout and "KILLED" in p.stdout and "1 mutants: 1 killed" in p.stdout


def test_the_mutation_check_refuses_an_unknown_id():
    p = subprocess.run([sys.executable, str(MUTATION), "--only", "NOPE"], capture_output=True, text=True)
    assert p.returncode == 2 and "NOPE" in p.stderr


@pytest.mark.parametrize("name", ["gpu_free.py", "qwen_loop.py", "mutation_check.py"])
def test_kit_scripts_print_help_without_a_gpu_or_a_model(name):
    p = subprocess.run([sys.executable, str(ROOT / "kit" / name), "--help"], capture_output=True, text=True)
    assert p.returncode == 0 and "usage" in p.stdout.lower()
