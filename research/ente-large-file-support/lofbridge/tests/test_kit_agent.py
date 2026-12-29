"""The stand-alone agent for the build loop, against a tiny local server that plays the model."""
import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

AGENT = Path(__file__).resolve().parents[1] / "kit" / "agent_openai_compat.py"

PROMPT = """# Brief
Build it.

## Work package WP-X: demo
Implement `src/m.py` so that `tests/test_m.py` passes. Do not touch `docs/SPEC.md`.

## Files you may edit
- src/m.py
- src/extra_*.py
Edits to any other file are reverted automatically.

## How you are judged
`pytest` must exit 0.
"""

REPLY = """I rewrote the module.

=== FILE src/m.py ===
```python
def f():
    return 1
```
=== END FILE ===

=== FILE src/extra_one.py ===
X = 1
=== END FILE ===

=== FILE docs/SPEC.md ===
vandalised
=== END FILE ===

=== FILE ../outside.py ===
boom
=== END FILE ===

=== FILE src/other.py ===
not allowed
=== END FILE ===
"""


@pytest.fixture
def server():
    seen = {}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            seen["path"] = self.path
            seen["auth"] = self.headers.get("Authorization")
            seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            code, payload = seen.get("reply", (200, {"choices": [{"message": {"content": REPLY}}]}))
            data = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    seen["url"] = f"http://127.0.0.1:{srv.server_port}/v1"
    yield seen
    srv.shutdown()


def project(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "docs").mkdir()
    (tmp_path / "src" / "m.py").write_text("def f():\n    raise NotImplementedError\n")
    (tmp_path / "docs" / "SPEC.md").write_text("the spec\n")
    (tmp_path / "prompt.md").write_text(PROMPT)
    return tmp_path


def run(tmp_path, url, *extra, env=None):
    return subprocess.run([sys.executable, str(AGENT), str(tmp_path / "prompt.md"), "--work", str(tmp_path),
                           "--base-url", url, "--model", "qwen-test", *extra],
                          capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", **(env or {})})


def test_the_agent_writes_only_allowed_files_and_sends_the_task_and_current_files(tmp_path, server):
    project(tmp_path)
    p = run(tmp_path, server["url"])
    assert p.returncode == 0, p.stderr
    assert (tmp_path / "src" / "m.py").read_text() == "def f():\n    return 1\n"  # the code fence was removed
    assert (tmp_path / "src" / "extra_one.py").read_text() == "X = 1\n"  # a glob entry is honoured
    assert (tmp_path / "docs" / "SPEC.md").read_text() == "the spec\n"
    assert not (tmp_path / "src" / "other.py").exists() and not (tmp_path.parent / "outside.py").exists()
    assert "wrote 2 file(s)" in p.stdout and "not on the allowed list" in p.stderr
    sent = server["body"]["messages"][1]["content"]
    assert server["path"] == "/v1/chat/completions" and server["body"]["model"] == "qwen-test"
    assert "raise NotImplementedError" in sent and "=== FILE src/m.py ===" in sent and "Build it." in sent
    assert server["auth"] is None  # no key was configured, so none is sent


def test_the_key_comes_from_the_environment_only(tmp_path, server):
    project(tmp_path)
    run(tmp_path, server["url"], env={"AGENT_API_KEY": "sk-test"})
    assert server["auth"] == "Bearer sk-test"


def test_a_reply_without_file_blocks_is_reported(tmp_path, server):
    project(tmp_path)
    server["reply"] = (200, {"choices": [{"message": {"content": "I would change m.py but here is only prose."}}]})
    p = run(tmp_path, server["url"])
    assert p.returncode == 3 and "wrote 0 file(s)" in p.stdout


def test_an_unreachable_or_failing_server_is_reported(tmp_path, server):
    project(tmp_path)
    assert run(tmp_path, "http://127.0.0.1:9/v1", "--timeout", "2").returncode == 4
    server["reply"] = (500, {"error": "boom"})
    assert run(tmp_path, server["url"]).returncode == 4


def test_dry_run_prints_the_request_and_sends_nothing(tmp_path):
    project(tmp_path)
    p = run(tmp_path, "http://127.0.0.1:9/v1", "--dry-run")
    assert p.returncode == 0 and json.loads(p.stdout)["messages"][0]["role"] == "system"
