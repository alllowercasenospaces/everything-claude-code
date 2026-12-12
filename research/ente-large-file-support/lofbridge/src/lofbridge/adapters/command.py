"""Command adapters: bind any tool (icloudpd, osxphotos, an Ente uploader) without writing Python.

Every command is an argument list, never a shell string. Placeholders in {braces} are substituted per
argument. Exit codes: 0 success; for confirm commands 1 means "not yet"; anything else is an error.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from .base import PULL_NOTHING, AdapterError, AssetRef, ClipMeta, Fetched, IntegrityError, run_command
from .folder import _clip_values


class CommandSource:
    """discover prints one JSON object per line: {id, filename, size, kind?, created_at?, meta?}.

    fetch must write {dest}/{filename}. release receives {id} and {path}; it must never delete
    from the user's library (see SPEC.md section 3).
    """

    uses_scratch = True

    def __init__(self, *, discover: list[str], fetch: list[str], release: list[str] | None = None,
                 prepare: list[str] | None = None, timeout_s: float = 6 * 3600, env: dict | None = None) -> None:
        self.cmds = {"discover": discover, "fetch": fetch, "release": release, "prepare": prepare}
        self.timeout, self.env = timeout_s, env
        self.pulls = bool(prepare)

    def _run(self, name: str, values: dict) -> str:
        p = run_command(self.cmds[name], values, timeout=self.timeout, env=self.env)
        if p.returncode != 0:
            raise AdapterError(f"{name} command failed ({p.returncode}): {(p.stderr or '').strip()[-300:]}")
        return p.stdout

    def prepare(self) -> str:
        if not self.cmds["prepare"]:
            return ""
        p = run_command(self.cmds["prepare"], {}, timeout=self.timeout, env=self.env)
        if p.returncode == PULL_NOTHING:
            return "nothing to pull"
        if p.returncode != 0:
            raise AdapterError(f"prepare command failed ({p.returncode}): {(p.stderr or '').strip()[-300:]}")
        return "pulled"

    def discover(self) -> Iterable[AssetRef]:
        for line in self._run("discover", {}).splitlines():
            if not line.strip():
                continue
            try:
                o = json.loads(line)
                if not _plain_name(o["filename"]):  # fetch writes {dest}/{filename} and release deletes that path
                    raise ValueError("filename must be a bare file name")
                yield AssetRef(asset_id=str(o["id"]), filename=o["filename"], size_bytes=int(o["size"]),
                               kind=o.get("kind", "video"), created_at=o.get("created_at"), meta=o.get("meta", {}))
            except (ValueError, KeyError, TypeError) as e:
                raise AdapterError(f"discover printed a bad line: {line[:120]!r}") from e

    def fetch(self, ref: AssetRef, scratch: Path) -> Fetched:
        dest = Path(scratch) / "source" / _safe(ref.asset_id)
        dest.mkdir(parents=True, exist_ok=True)
        self._run("fetch", {"id": ref.asset_id, "filename": ref.filename, "dest": str(dest), "size": str(ref.size_bytes)})
        got = dest / ref.filename
        if not got.is_file():
            raise AdapterError(f"fetch did not create {got}")
        return Fetched(str(got), owned=True)

    def release(self, ref: AssetRef, fetched: Fetched) -> None:
        if self.cmds["release"]:  # first, while the file still exists for the command to look at
            self._run("release", {"id": ref.asset_id, "path": fetched.path})
        if fetched.owned:
            Path(fetched.path).unlink(missing_ok=True)
            try:
                Path(fetched.path).parent.rmdir()
            except OSError:
                pass


class CommandSink:
    can_confirm = True

    def __init__(self, *, upload: list[str], confirm: list[str] | None = None, withdraw: list[str] | None = None,
                 timeout_s: float = 6 * 3600, confirm_timeout_s: float = 300, env: dict | None = None,
                 trust_handover: bool = False) -> None:
        self.upload_cmd, self.confirm_cmd, self.withdraw_cmd = upload, confirm, withdraw
        self.timeout, self.confirm_timeout, self.env = timeout_s, confirm_timeout_s, env
        self.can_confirm = bool(confirm) or trust_handover
        self.trust = trust_handover and not confirm
        self.last_answer = ""  # what the confirm command printed last time; logged when a wait times out

    def upload(self, path: Path, clip: ClipMeta) -> str:
        p = run_command(self.upload_cmd, {**_clip_values(str(path), clip), "path": str(path)}, timeout=self.timeout, env=self.env)
        if p.returncode != 0:
            raise AdapterError(f"upload command failed ({p.returncode}): {(p.stderr or '').strip()[-300:]}")
        lines = [ln for ln in (p.stdout or "").splitlines() if ln.strip()]
        return lines[-1].strip() if lines else ""

    def confirm(self, ref: str, clip: ClipMeta) -> bool:
        if not self.confirm_cmd:
            return self.trust  # UNSAFE when True: exit 0 from upload proves delivery, not storage
        p = run_command(self.confirm_cmd, _clip_values(ref, clip), timeout=self.confirm_timeout, env=self.env)
        self.last_answer = ((p.stdout or "") + " " + (p.stderr or "")).strip()[-300:]
        if p.returncode == 0:
            return True
        if p.returncode == 1:
            return False
        if p.returncode == 2:
            raise IntegrityError((p.stderr or p.stdout or "integrity mismatch").strip()[-300:])
        raise AdapterError(f"confirm command failed ({p.returncode}): {(p.stderr or '').strip()[-300:]}")


    def withdraw(self, ref: str, clip: ClipMeta, *, keep: tuple[str, ...] = ()) -> None:
        """Runs the optional `withdraw` command once the clip is CONFIRMED; without one, nothing happens. lofbridge
        cannot know what an upload command left behind, so it removes nothing by itself."""
        if not self.withdraw_cmd:
            return
        p = run_command(self.withdraw_cmd, _clip_values(ref, clip), timeout=self.confirm_timeout, env=self.env)
        if p.returncode != 0:
            raise AdapterError(f"withdraw command failed ({p.returncode}): {(p.stderr or '').strip()[-300:]}")


def _plain_name(name) -> bool:
    """True for a bare file name: no folder part, so it cannot point outside the folder it is joined to."""
    return isinstance(name, str) and name not in ("", ".", "..") and "/" not in name and "\\" not in name \
        and "\0" not in name


def _safe(s: str) -> str:
    import hashlib
    import re
    return re.sub(r"[^A-Za-z0-9._-]", "_", s)[:48] + "-" + hashlib.sha1(s.encode()).hexdigest()[:8]
