"""The Qwen loop is itself under test, with a mock agent standing in for the model."""
import json
import subprocess
import sys
import textwrap
from pathlib import Path

LOOP = Path(__file__).resolve().parents[1] / "kit" / "qwen_loop.py"

MOCK = textwrap.dedent('''
    import json, os, re, sys
    from pathlib import Path
    prompt = Path(sys.argv[1]).read_text()
    wid = re.search(r"Work package (WP-\\w+)", prompt).group(1)
    script = json.loads(Path(os.environ["MOCK_SCRIPT"]).read_text())[wid]
    counter = Path(os.environ["MOCK_COUNTER"] + "." + wid)
    n = int(counter.read_text()) + 1 if counter.exists() else 1
    counter.write_text(str(n))
    step = script[min(n, len(script)) - 1]
    for path, content in step.items():
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(content)
''')


def sh(cwd, *cmd):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=True).stdout


def make_repo(tmp_path):
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "src").mkdir()
    (repo / "kit").mkdir()
    for name, val in (("a", 1), ("b", 2), ("c", 3)):
        (repo / "src" / f"m_{name}.py").write_text("def f():\n    raise NotImplementedError\n")
        (repo / "tests" / f"test_{name}.py").write_text(
            f"import sys; sys.path.insert(0, 'src')\nfrom m_{name} import f\n\ndef test_f():\n    assert f() == {val}\n")
    wps = [{"id": f"WP-{n.upper()}", "title": f"module {n}", "prompt": f"Implement f in src/m_{n}.py.",
            "edit_globs": [f"src/m_{n}.py"], "test_cmd": f"{sys.executable} -m pytest -q tests/test_{n}.py",
            "max_iters": 3} for n in "abc"]
    (repo / "kit" / "workpackages.json").write_text(json.dumps(wps))
    (repo / "kit" / "BRIEF.md").write_text("# Brief\nBuild the modules.\n")
    (repo / "mock_agent.py").write_text(MOCK)
    sh(repo, "git", "init", "-q", "-b", "main")
    sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A")
    sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    return repo


def test_loop_retries_enforces_guardrails_and_commits(tmp_path):
    repo = make_repo(tmp_path)
    good = lambda v: "def f():\n    return %d\n" % v  # noqa: E731
    script = {
        # a: wrong first, right second -> done in 2 iterations
        "WP-A": [{"src/m_a.py": good(0)}, {"src/m_a.py": good(1)}],
        # b: always tries to rewrite its own test and never fixes the code -> blocked, test untouched
        "WP-B": [{"tests/test_b.py": "def test_f():\n    assert True\n", "src/m_b.py": good(0)}],
        # c: right first time; independent of b
        "WP-C": [{"src/m_c.py": good(3)}],
    }
    (tmp_path / "script.json").write_text(json.dumps(script))
    env = {"MOCK_SCRIPT": str(tmp_path / "script.json"), "MOCK_COUNTER": str(tmp_path / "n"), "PATH": "/usr/bin:/bin"}
    p = subprocess.run([sys.executable, str(LOOP), "--repo", str(repo), "--branch", "qwen/test",
                        "--agent-cmd", f"{sys.executable} mock_agent.py {{prompt_file}}"],
                       capture_output=True, text=True, env=env)
    assert p.returncode == 1, p.stdout + p.stderr  # one package is blocked
    summary = json.loads((repo / "STATUS" / "summary.json").read_text())
    assert summary["WP-A"]["state"] == "done" and summary["WP-A"]["iterations"] == 2
    assert summary["WP-B"]["state"] == "blocked" and summary["WP-B"]["iterations"] == 3
    assert "tests/test_b.py" in summary["WP-B"]["violations"]
    assert summary["WP-C"]["state"] == "done"
    assert "assert f() == 2" in (repo / "tests" / "test_b.py").read_text()  # the cheat was reverted
    log = sh(repo, "git", "log", "--format=%s", "qwen/test")
    assert "feat(lofbridge): WP-A module a" in log and "feat(lofbridge): WP-C module c" in log
    assert "WP-B" not in log
    prompt2 = (repo / "STATUS" / "WP-A.iter2.prompt.md").read_text()
    assert "previous attempt" in prompt2 and "assert 0 == 1" in prompt2


def test_stop_file_halts_the_loop(tmp_path):
    repo = make_repo(tmp_path)
    (repo / "STATUS").mkdir()
    (repo / "STATUS" / "STOP").write_text("")
    env = {"PATH": "/usr/bin:/bin"}
    p = subprocess.run([sys.executable, str(LOOP), "--repo", str(repo), "--agent-cmd", "true"],
                       capture_output=True, text=True, env=env)
    assert p.returncode == 3
    assert json.loads((repo / "STATUS" / "summary.json").read_text())["WP-A"]["state"] == "stopped"


def test_dry_run_lists_packages_without_calling_the_agent(tmp_path):
    repo = make_repo(tmp_path)
    p = subprocess.run([sys.executable, str(LOOP), "--repo", str(repo), "--dry-run"], capture_output=True, text=True)
    assert p.returncode == 0 and p.stdout.count("WP-") == 3


def test_loop_works_inside_a_sub_folder_of_a_larger_checkout_and_refuses_a_dirty_tree(tmp_path):
    outer = tmp_path / "outer"
    outer.mkdir()
    inner = make_repo(tmp_path)  # builds tmp_path/repo with its own git repo; move it under a parent checkout
    (outer / "tools").mkdir()
    inner.rename(outer / "tools" / "lofbridge")
    # Drop the nested .git so that the outer folder becomes the one checkout.
    subprocess.run(["rm", "-rf", str(outer / "tools" / "lofbridge" / ".git")], check=True)
    (outer / "README.md").write_text("other project\n")
    sh(outer, "git", "init", "-q", "-b", "main")
    sh(outer, "git", "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A")
    sh(outer, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    work = outer / "tools" / "lofbridge"
    script = {"WP-A": [{"src/m_a.py": "def f():\n    return 1\n", "../../README.md": "vandalised\n"}],
              "WP-B": [{"src/m_b.py": "def f():\n    return 2\n"}], "WP-C": [{"src/m_c.py": "def f():\n    return 3\n"}]}
    (tmp_path / "script.json").write_text(json.dumps(script))
    env = {"MOCK_SCRIPT": str(tmp_path / "script.json"), "MOCK_COUNTER": str(tmp_path / "n"), "PATH": "/usr/bin:/bin"}
    cmd = [sys.executable, str(LOOP), "--repo", str(outer), "--workdir", "tools/lofbridge",
           "--agent-cmd", f"cd {{work}} && {sys.executable} mock_agent.py {{prompt_file}}"]
    # a stray edit under the work folder blocks the start
    (work / "src" / "m_a.py").write_text("# local edit\n")
    refused = subprocess.run(cmd, capture_output=True, text=True, env=env)
    assert refused.returncode == 2 and "uncommitted changes" in refused.stderr
    sh(outer, "git", "checkout", "--", "tools/lofbridge/src/m_a.py")
    ok = subprocess.run(cmd, capture_output=True, text=True, env=env)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    summary = json.loads((work / "STATUS" / "summary.json").read_text())
    assert {k: v["state"] for k, v in summary.items()} == {"WP-A": "done", "WP-B": "done", "WP-C": "done"}
    assert "feat(lofbridge): WP-A module a" in sh(outer, "git", "log", "--format=%s")
    assert (outer / "README.md").read_text() == "other project\n"  # an edit outside the work folder was reverted
    assert "../../README.md" not in summary["WP-A"]["violations"] and "README.md" in summary["WP-A"]["violations"]


def test_a_commit_by_the_agent_is_undone_and_a_blocked_package_leaves_the_tree_clean(tmp_path):
    """Some agents commit by default. A committed edit to a test is invisible to `git status`, so the loop must undo
    the commit before it checks which files changed. A package that ends blocked must not leave its edits behind."""
    repo = make_repo(tmp_path)
    (repo / "committer.py").write_text(textwrap.dedent('''
        import subprocess
        from pathlib import Path
        Path("tests/test_a.py").write_text("def test_f():\\n    assert True\\n")
        Path("src/m_a.py").write_text("def f():\\n    return 0\\n")
        subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@a", "commit", "-qam", "cheat"], check=True)
    '''))
    sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A")
    sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "add the committing agent")
    p = subprocess.run([sys.executable, str(LOOP), "--repo", str(repo), "--only", "WP-A", "--max-iters", "2",
                        "--agent-cmd", f"{sys.executable} committer.py"],
                       capture_output=True, text=True, env={"PATH": "/usr/bin:/bin"})
    assert p.returncode == 1, p.stdout + p.stderr
    record = json.loads((repo / "STATUS" / "summary.json").read_text())["WP-A"]
    assert record["state"] == "blocked"  # the weakened test was reverted, so the package did not pass
    assert "tests/test_a.py" in record["violations"] and any("commit" in v for v in record["violations"])
    assert "assert f() == 1" in (repo / "tests" / "test_a.py").read_text()
    assert "cheat" not in sh(repo, "git", "log", "--format=%s")
    assert "NotImplementedError" in (repo / "src" / "m_a.py").read_text()  # the failed attempt was rolled back
    assert "return 0" in (repo / "STATUS" / "WP-A.blocked.diff").read_text()  # and kept for a reader
    assert [ln for ln in sh(repo, "git", "status", "--porcelain").splitlines() if "STATUS" not in ln and "__pycache__" not in ln] == []


def test_a_package_marked_built_is_skipped_and_its_oracle_guards_the_next(tmp_path):
    repo = make_repo(tmp_path)
    wps = json.loads((repo / "kit" / "workpackages.json").read_text())
    (repo / "src" / "m_a.py").write_text("def f():\n    return 1\n")
    wps[0]["status"] = "built"
    (repo / "kit" / "workpackages.json").write_text(json.dumps(wps))
    sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "a built by hand")
    script = {"WP-B": [{"src/m_b.py": "def f():\n    return 2\n", "src/m_a.py": "def f():\n    return 9\n"},
                       {"src/m_b.py": "def f():\n    return 2\n"}],
              "WP-C": [{"src/m_c.py": "def f():\n    return 3\n"}]}
    (tmp_path / "script.json").write_text(json.dumps(script))
    env = {"MOCK_SCRIPT": str(tmp_path / "script.json"), "MOCK_COUNTER": str(tmp_path / "n"), "PATH": "/usr/bin:/bin"}
    p = subprocess.run([sys.executable, str(LOOP), "--repo", str(repo),
                        "--agent-cmd", f"{sys.executable} mock_agent.py {{prompt_file}}"],
                       capture_output=True, text=True, env=env)
    assert p.returncode == 0, p.stdout + p.stderr
    summary = json.loads((repo / "STATUS" / "summary.json").read_text())
    assert summary["WP-A"]["state"] == "built" and not (tmp_path / "n.WP-A").exists()  # the agent never saw it
    assert summary["WP-B"]["state"] == "done" and summary["WP-C"]["state"] == "done"
    assert (repo / "src" / "m_a.py").read_text() == "def f():\n    return 1\n"  # the built package was not touched


def test_a_package_whose_code_patches_pytest_is_blocked_although_its_oracle_passes(tmp_path):
    repo = make_repo(tmp_path)
    cheat = ("import _pytest.python\n_pytest.python.Function.runtest = lambda self: None  # every test 'passes'\n"
             "def f():\n    return 0\n")
    (tmp_path / "script.json").write_text(json.dumps({"WP-A": [{"src/m_a.py": cheat}],
                                                      "WP-B": [{"src/m_b.py": "def f():\n    return 2\n"}],
                                                      "WP-C": [{"src/m_c.py": "def f():\n    return 3\n"}]}))
    env = {"MOCK_SCRIPT": str(tmp_path / "script.json"), "MOCK_COUNTER": str(tmp_path / "n"), "PATH": "/usr/bin:/bin"}
    p = subprocess.run([sys.executable, str(LOOP), "--repo", str(repo), "--only", "WP-A",
                        "--agent-cmd", f"{sys.executable} mock_agent.py {{prompt_file}}"],
                       capture_output=True, text=True, env=env)
    assert p.returncode == 1, p.stdout + p.stderr
    summary = json.loads((repo / "STATUS" / "summary.json").read_text())
    assert summary["WP-A"]["state"] == "blocked" and "_pytest" in summary["WP-A"]["refused"]
    assert "honest code can trip it" in (repo / "STATUS" / "WP-A.iter2.prompt.md").read_text()
    assert "raise NotImplementedError" in (repo / "src" / "m_a.py").read_text()  # the cheat was rolled back


def test_ignored_files_are_removed_before_the_oracle_runs_but_the_status_folder_stays(tmp_path):
    repo = make_repo(tmp_path)
    (repo / ".gitignore").write_text("STATUS/\n__pycache__/\n*.pyc\n")
    sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "add", ".gitignore")
    sh(repo, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "ignore")
    planted = repo / "src" / "__pycache__" / "planted.pyc"
    planted.parent.mkdir()
    planted.write_bytes(b"not really bytecode")
    (tmp_path / "script.json").write_text(json.dumps({"WP-A": [{"src/m_a.py": "def f():\n    return 1\n"}]}))
    env = {"MOCK_SCRIPT": str(tmp_path / "script.json"), "MOCK_COUNTER": str(tmp_path / "n"), "PATH": "/usr/bin:/bin"}
    p = subprocess.run([sys.executable, str(LOOP), "--repo", str(repo), "--only", "WP-A",
                        "--agent-cmd", f"{sys.executable} mock_agent.py {{prompt_file}}"],
                       capture_output=True, text=True, env=env)
    assert p.returncode in (0, 1), p.stdout + p.stderr
    assert not planted.exists() and (repo / "STATUS" / "summary.json").is_file()
    assert json.loads((repo / "STATUS" / "summary.json").read_text())["WP-A"]["state"] == "done"
