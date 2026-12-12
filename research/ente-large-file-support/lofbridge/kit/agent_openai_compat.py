#!/usr/bin/env python3
"""A minimal coding agent for kit/qwen_loop.py: one request to a chat server that speaks the OpenAI chat API.

Servers that do (vLLM, llama.cpp's server, Ollama's /v1 endpoint, LM Studio and others) can serve a local model such
as Qwen. The agent reads the prompt file the loop wrote, adds the current text of the files the prompt names, asks the
model for the complete new text of every file it wants to change, and writes only the files the work package allows.
It has no shell and no tools; the loop runs the tests and feeds any failure back on the next attempt.

    python3 kit/agent_openai_compat.py PROMPT_FILE --work DIR --base-url http://127.0.0.1:8000/v1 --model NAME

Exit codes: 0 at least one file written; 3 the model returned no usable file block; 4 the server could not be reached
or answered with an error.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

SYSTEM = ("You are a careful senior Python engineer. You change only what the task asks for and keep the existing "
          "style. You never delete user data and never read or print secrets. You answer only with file blocks.")
FORMAT = ("Answer with the COMPLETE new text of every file you change, each in exactly this form, and nothing else "
          "that matters outside the blocks:\n\n=== FILE relative/path.py ===\n<the whole file>\n=== END FILE ===\n\n"
          "Do not use diff syntax and do not abbreviate with comments such as 'rest unchanged'.")
BLOCK = re.compile(r"^=== FILE (?P<path>[^\n]+?) ===\n(?P<body>.*?)\n=== END FILE ===[ \t]*$", re.S | re.M)
CONTEXT_EXTS = (".py", ".md", ".yaml", ".yml", ".json", ".sh", ".toml")


def allowed_globs(prompt: str) -> list[str]:
    """Bullets under the loop's '## Files you may edit' heading."""
    globs, inside = [], False
    for line in prompt.splitlines():
        if line.startswith("## "):
            inside = line.strip() == "## Files you may edit"
        elif inside and line.startswith("- "):
            globs.append(line[2:].strip())
    return globs


def context_files(prompt: str, work: Path, globs: list[str]) -> list[Path]:
    """The files named in backticks plus the editable files, existing ones only, in first-seen order."""
    seen: dict[Path, None] = {}
    for name in re.findall(r"`([\w./-]+)`", prompt):
        p = work / name
        if name.endswith(CONTEXT_EXTS) and ".." not in name and p.is_file():
            seen.setdefault(p, None)
    for g in globs:
        for p in sorted(work.glob(g)):
            if p.is_file():
                seen.setdefault(p, None)
    return list(seen)


def render_context(files: list[Path], work: Path, limit: int) -> str:
    out, used = [], 0
    for p in files:
        text = p.read_text()
        if used + len(text) > limit:
            out.append(f"=== FILE {p.relative_to(work).as_posix()} ===\n[omitted: over the context budget]\n=== END FILE ===")
            continue
        used += len(text)
        out.append(f"=== FILE {p.relative_to(work).as_posix()} ===\n{text.rstrip(chr(10))}\n=== END FILE ===")
    return "\n\n".join(out)


def strip_fence(body: str) -> str:
    lines = body.splitlines()
    if lines and lines[0].startswith("```") and lines[-1].strip() == "```":
        lines = lines[1:-1]
    return "\n".join(lines) + "\n"


def safe_target(work: Path, rel: str, globs: list[str]) -> Path | None:
    rel = rel.strip().strip("`")
    parts = Path(rel).parts
    if not rel or Path(rel).is_absolute() or ".." in parts or ".git" in parts:
        return None
    if not any(fnmatch.fnmatch(rel, g) for g in globs):
        return None
    return work / rel


def ask(base_url: str, model: str, messages: list[dict], *, key: str, temperature: float, max_tokens: int,
        timeout: float) -> str:
    body = json.dumps({"model": model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens,
                       "stream": False}).encode()
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(base_url.rstrip("/") + "/chat/completions", data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (the owner chose the URL)
        return json.loads(resp.read())["choices"][0]["message"]["content"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("prompt_file")
    ap.add_argument("--work", default=".", help="the folder the work package's paths are relative to")
    ap.add_argument("--base-url", default=os.environ.get("AGENT_BASE_URL", "http://127.0.0.1:8000/v1"))
    ap.add_argument("--model", default=os.environ.get("AGENT_MODEL", ""), help="the model name the server lists")
    ap.add_argument("--api-key-env", default="AGENT_API_KEY", help="environment variable that holds a key, if any")
    ap.add_argument("--temperature", type=float, default=0.2)
    ap.add_argument("--max-tokens", type=int, default=16000)
    ap.add_argument("--timeout", type=float, default=1500.0)
    ap.add_argument("--context-chars", type=int, default=120_000)
    ap.add_argument("--dry-run", action="store_true", help="print the request and send nothing")
    a = ap.parse_args(argv)
    work = Path(a.work).resolve()
    prompt = Path(a.prompt_file).read_text()
    globs = allowed_globs(prompt)
    user = (f"{prompt.rstrip()}\n\n## Current files\n\n{render_context(context_files(prompt, work, globs), work, a.context_chars)}"
            f"\n\n## How to answer\n\n{FORMAT}\n")
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]
    if a.dry_run:
        print(json.dumps({"model": a.model, "messages": messages}, indent=2))
        return 0
    if not a.model:
        print("no model name: pass --model or set AGENT_MODEL", file=sys.stderr)
        return 4
    try:
        text = ask(a.base_url, a.model, messages, key=os.environ.get(a.api_key_env, ""), temperature=a.temperature,
                   max_tokens=a.max_tokens, timeout=a.timeout)
    except (urllib.error.URLError, OSError, KeyError, ValueError) as e:
        print(f"the chat server did not answer: {e}", file=sys.stderr)
        return 4
    written = []
    for m in BLOCK.finditer(text):
        target = safe_target(work, m["path"], globs)
        if target is None:
            print(f"skipped {m['path'].strip()!r}: not on the allowed list", file=sys.stderr)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(strip_fence(m["body"]))
        written.append(target.relative_to(work).as_posix())
    prose = BLOCK.sub("", text).strip()
    print(f"wrote {len(written)} file(s): {', '.join(written) or 'none'}")
    if prose:
        print("model notes: " + prose[:2000])
    return 0 if written else 3


if __name__ == "__main__":
    sys.exit(main())
