#!/usr/bin/env python3
"""Drive a coding agent through work packages, one fresh agent session per attempt.

The loop owns the guardrails so the agent cannot cheat or drift:
  * the agent may edit only the files a work package allows (edit_globs); anything else is reverted;
  * a work package passes only when its test command exits 0 and no earlier work package regresses;
  * each pass is committed; a package that exhausts max_iters is marked blocked, its edits are reverted (the last
    attempt is kept as STATUS/<id>.blocked.diff) and the loop moves on;
  * a commit made by the agent itself is undone before the check, so it cannot hide an edit to a test;
  * the oracle runs in a tree whose git-ignored files were removed, without bytecode or pytest caches, and a pass is
    refused when an edited file mentions the test machinery (TAMPER_WORDS), which could make an oracle pass falsely;
  * a STOP file, a wall-clock cap and an iteration cap bound the spend.

Standard library only. Usage: see kit/README.md.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

TAIL_LINES = 120
# Code under test is imported by its oracle, so it could patch pytest at import time and pass any oracle. A package's
# own files have no reason to name these; the price is that honest code using one of them is refused too.
TAMPER_WORDS = ("pytest", "_pytest", "conftest", "sys.modules", "settrace", "unittest.mock")
# Tests run without bytecode or pytest caches, so nothing compiled earlier (by the agent, or planted) is reused.
TEST_ENV = {"PYTHONDONTWRITEBYTECODE": "1", "PYTEST_ADDOPTS": "-p no:cacheprovider"}


def run(cmd: str, cwd: Path, timeout: float | None = None, env: dict | None = None) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                           env={**os.environ, **env} if env else None)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"") if isinstance(e.stdout, bytes) else (e.stdout or "")
        return 124, (out.decode() if isinstance(out, bytes) else out) + f"\n[loop] timed out after {timeout}s"


def git(repo: Path, *args: str) -> tuple[int, str]:
    p = subprocess.run(["git", "-c", "user.name=qwen-loop", "-c", "user.email=qwen-loop@localhost", *args],
                       cwd=repo, capture_output=True, text=True)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def changed_files(repo: Path) -> list[str]:
    """Every path (relative to the git root) that differs from the last commit, anywhere in the checkout."""
    p = subprocess.run(["git", "status", "--porcelain=v1", "-z", "-uall"], cwd=repo, capture_output=True, text=True)
    parts = p.stdout.split("\0")
    files, i = [], 0
    while i < len(parts):
        entry = parts[i]
        i += 1
        if len(entry) < 4:
            continue
        code, path = entry[:2], entry[3:]
        files.append(path)
        if code[0] in "RC":  # a rename lists the old path as the next field
            i += 1
    return files


def permitted(path: str, globs: list[str]) -> bool:
    return any(fnmatch.fnmatch(path, g) for g in globs)


def revert(repo: Path, path: str) -> None:
    rc, _ = git(repo, "ls-files", "--error-unmatch", path)
    if rc == 0:
        git(repo, "checkout", "--", path)
    else:
        git(repo, "clean", "-fdq", "--", path)


def tamper_words(repo: Path, paths: list[str]) -> dict[str, list[str]]:
    """{file: [words]} for every edited file that names the test machinery."""
    found = {}
    for path in paths:
        try:
            text = (repo / path).read_text(errors="replace")
        except OSError:
            continue
        hits = [w for w in TAMPER_WORDS if w in text]
        if hits:
            found[path] = hits
    return found


def clean_ignored(repo: Path, work: Path, status_dir: str) -> None:
    """Remove git-ignored files (compiled modules, caches) inside the work folder only, keeping the status folder.
    `git status` does not list them, so a module planted there would otherwise be imported unseen."""
    git(repo, "clean", "-fdXq", "-e", f"!{status_dir}/", "--", str(work))


def tail(text: str, n: int = TAIL_LINES) -> str:
    return "\n".join(text.splitlines()[-n:])


def build_prompt(brief: str, wp: dict, previous: str | None) -> str:
    parts = [brief.strip(), f"## Work package {wp['id']}: {wp['title']}", wp["prompt"].strip(),
             "## Files you may edit", "\n".join(f"- {g}" for g in wp["edit_globs"]),
             "Edits to any other file are reverted automatically.",
             "## How you are judged", f"`{wp['test_cmd']}` must exit 0. Do not edit tests, SPEC.md or parameters.yaml."]
    if previous:
        parts += ["## Result of your previous attempt (fix this, do not start over)", previous]
    return "\n\n".join(parts) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=".", help="the git checkout root")
    ap.add_argument("--workdir", default=".", help="folder inside the checkout that holds lofbridge; "
                    "work-package paths, test commands, --wp-file, --brief and --status-dir are relative to it")
    ap.add_argument("--allow-dirty", action="store_true", help="skip the clean-tree check at the start")
    ap.add_argument("--wp-file", default="kit/workpackages.json")
    ap.add_argument("--brief", default="kit/BRIEF.md")
    ap.add_argument("--agent-cmd", default=os.environ.get("AGENT_CMD", ""),
                    help="shell command; placeholders {prompt_file}, {repo} and {work}; it must edit files in the work folder")
    ap.add_argument("--status-dir", default="STATUS")
    ap.add_argument("--branch", default="")
    ap.add_argument("--only", default="", help="comma-separated work package ids")
    ap.add_argument("--max-iters", type=int, default=0, help="override each package's max_iters")
    ap.add_argument("--wp-timeout", type=float, default=1800.0)
    ap.add_argument("--total-timeout", type=float, default=8 * 3600.0)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    repo = Path(a.repo).resolve()
    work = (repo / a.workdir).resolve()
    if work != repo and repo not in work.parents:
        print("--workdir must lie inside --repo", file=sys.stderr)
        return 2
    prefix = "" if work == repo else work.relative_to(repo).as_posix() + "/"

    def rel(path: str) -> str:
        return path[len(prefix):]

    def is_status(path: str) -> bool:
        return path.startswith(prefix) and rel(path).startswith(a.status_dir)

    def allowed(path: str, wp: dict) -> bool:
        """Inside the work folder and on the work package's edit list; anything else is a violation."""
        return path.startswith(prefix) and permitted(rel(path), wp["edit_globs"])

    status_dir = work / a.status_dir
    wps = json.loads((work / a.wp_file).read_text())
    brief = (work / a.brief).read_text() if (work / a.brief).exists() else ""
    only = {x for x in a.only.split(",") if x}
    summary_path = status_dir / "summary.json"
    summary: dict = json.loads(summary_path.read_text()) if summary_path.exists() else {}
    if a.dry_run:
        for wp in wps:
            print(wp["id"], wp["title"], "->", wp["test_cmd"], "(built; skipped)" if wp.get("status") == "built" else "")
        return 0
    status_dir.mkdir(exist_ok=True)
    if not a.agent_cmd:
        print("no agent command: pass --agent-cmd or set AGENT_CMD", file=sys.stderr)
        return 2
    dirty = [f for f in changed_files(repo) if not is_status(f)]
    if dirty and not a.allow_dirty:
        print("the checkout has uncommitted changes; commit or stash them, or use a dedicated clone, because the "
              "loop reverts every file it does not allow: " + ", ".join(dirty[:5]), file=sys.stderr)
        return 2
    if a.branch:
        if git(repo, "rev-parse", "--verify", a.branch)[0] == 0:
            git(repo, "checkout", a.branch)
        else:
            git(repo, "checkout", "-b", a.branch)

    t0 = time.time()
    # A package marked "status": "built" was finished outside the loop: it is skipped, and its oracle guards later ones.
    done: list[dict] = [wp for wp in wps if wp.get("status") == "built"
                        or summary.get(wp["id"], {}).get("state") == "done"]

    def save() -> None:
        summary_path.write_text(json.dumps(summary, indent=2, sort_keys=True))

    for wp in wps:
        wid = wp["id"]
        if only and wid not in only:
            continue
        if wp.get("status") == "built":
            summary[wid] = {"state": "built", "reason": "built outside the loop; its oracle runs as a regression check"}
            continue
        if summary.get(wid, {}).get("state") == "done":
            continue
        unmet = [d for d in wp.get("depends_on", []) if summary.get(d, {}).get("state") not in ("done", "built")]
        if unmet:
            summary[wid] = {"state": "skipped", "reason": f"unmet dependencies: {unmet}"}
            save()
            continue
        max_iters = a.max_iters or wp.get("max_iters", 6)
        previous: str | None = None
        record = {"state": "running", "iterations": 0, "violations": []}
        summary[wid] = record
        for n in range(1, max_iters + 1):
            if (status_dir / "STOP").exists() or time.time() - t0 > a.total_timeout:
                record["state"] = "stopped"
                save()
                return 3
            record["iterations"] = n
            prompt_file = status_dir / f"{wid}.iter{n}.prompt.md"
            prompt_file.write_text(build_prompt(brief, wp, previous))
            cmd = a.agent_cmd.format(prompt_file=shlex.quote(str(prompt_file)), repo=shlex.quote(str(repo)),
                                     work=shlex.quote(str(work)))
            head = git(repo, "rev-parse", "HEAD")[1].strip()
            rc, out = run(cmd, work, a.wp_timeout)
            (status_dir / f"{wid}.iter{n}.agent.log").write_text(out)
            if git(repo, "rev-parse", "HEAD")[1].strip() != head:
                # An agent that commits (some do by default) would hide its edits from the check below, tests included.
                git(repo, "reset", "-q", "--mixed", head)
                record["violations"] = sorted(set(record["violations"]) | {"(the agent made a commit; it was undone)"})
            bad = [f for f in changed_files(repo) if not is_status(f) and not allowed(f, wp)]
            for f in bad:
                revert(repo, f)
            record["violations"] = sorted(set(record["violations"]) | set(bad))
            clean_ignored(repo, work, a.status_dir)
            trc, tout = run(wp["test_cmd"], work, a.wp_timeout, TEST_ENV)
            regress = ""
            if trc == 0 and done:
                rrc, rout = run(" && ".join(d["test_cmd"] for d in done), work, a.wp_timeout, TEST_ENV)
                if rrc != 0:
                    trc, regress = 1, "A previously finished work package now fails:\n" + tail(rout)
            if trc == 0:
                hits = tamper_words(repo, [f for f in changed_files(repo) if allowed(f, wp)])
                if hits:
                    trc = 1
                    why = "; ".join(f"{f} names {', '.join(w)}" for f, w in sorted(hits.items()))
                    record["refused"] = why
                    regress = ("The oracle passed, but the pass is refused: " + why + ". A package's code must not "
                               "name the test machinery (" + ", ".join(TAMPER_WORDS) + "), because code imported by "
                               "the oracle could change how it judges. This is a word list, so honest code can trip "
                               "it too: rename or remove the word.\n")
            if trc == 0:
                allowed_now = [f for f in changed_files(repo) if allowed(f, wp)]
                if allowed_now:
                    git(repo, "add", "--", *allowed_now)
                    git(repo, "commit", "-m", f"feat(lofbridge): {wid} {wp['title']}")
                record["state"] = "done"
                done.append(wp)
                break
            previous = (f"agent exit code {rc}\n" if rc else "") + (
                f"You edited files outside the allowed list and they were reverted: {bad}\n" if bad else "") + \
                regress + tail(tout)
            record["last_failure"] = tail(previous, 40)
        else:
            record["state"] = "blocked"
            left = [f for f in changed_files(repo) if allowed(f, wp)]
            if left:  # keep the last attempt for a reader, then start the next package from the committed state
                (status_dir / f"{wid}.blocked.diff").write_text(git(repo, "diff", "--", *left)[1])
                for f in left:
                    revert(repo, f)
        save()
    save()
    states = {k: v.get("state") for k, v in summary.items()}
    print(json.dumps(states, indent=2))
    return 0 if all(s in ("done", "built") for s in states.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
