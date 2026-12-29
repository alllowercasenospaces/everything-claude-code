"""Folder adapters: the simplest source (a directory of originals) and sink (a drop folder)."""
from __future__ import annotations

import hashlib
import logging
import os
import shutil
import time
from pathlib import Path
from typing import Iterable

from .base import PULL_NOTHING, AdapterError, AssetRef, ClipMeta, Fetched, IntegrityError, run_command

VIDEO_EXTS = (".mov", ".mp4", ".m4v", ".mkv", ".avi", ".3gp", ".mts", ".m2ts", ".ts", ".webm")
PHOTO_EXTS = (".heic", ".heif", ".jpg", ".jpeg", ".png", ".gif", ".tif", ".tiff", ".webp", ".avif",
              ".dng", ".raw", ".arw", ".cr2", ".cr3", ".nef", ".orf", ".rw2")


class FolderSource:
    """Files already on disk. release() leaves them, moves them to done_dir, or, for a folder that a puller fills with
    copies (prepare_cmd set), discards the copy. A file in a folder that nothing else fills is never deleted."""

    def __init__(self, root: str, *, recursive: bool = True, extensions: list[str] | None = None,
                 settle_seconds: float = 120, release: str = "leave", done_dir: str = "",
                 copy_to_scratch: bool = False, prepare_cmd: list[str] | None = None,
                 prepare_timeout_s: float = 6 * 3600, now=time.time) -> None:
        if release not in ("leave", "move", "discard"):
            raise AdapterError("release must be 'leave', 'move' or 'discard'")
        if release == "move" and not done_dir:
            raise AdapterError("release 'move' needs done_dir")
        if release == "discard" and not prepare_cmd:
            raise AdapterError("release 'discard' deletes files from the source folder, so it is allowed only when a "
                               "prepare_cmd fills that folder with copies (for example icloudpd); iCloud keeps the originals")
        self.root = Path(root).expanduser()
        self.recursive, self.settle = recursive, settle_seconds
        self.exts = tuple(e.lower() for e in (extensions or VIDEO_EXTS + PHOTO_EXTS))
        self.mode, self.done = release, Path(done_dir).expanduser() if done_dir else None
        if release == "move" and (self.done == self.root or self.root in self.done.parents):
            raise AdapterError("done_dir lies inside the source folder, so every moved original would be found again as "
                               "a new asset; name a folder outside it")
        self.uses_scratch = copy_to_scratch
        self.prepare_cmd, self.prepare_timeout, self._now = prepare_cmd, prepare_timeout_s, now
        self.pulls = bool(prepare_cmd)  # a puller fills this folder (see Pipeline._pull)

    def prepare(self) -> str:
        if not self.prepare_cmd:
            return ""
        p = run_command(self.prepare_cmd, {"root": str(self.root)}, timeout=self.prepare_timeout)
        if p.returncode == PULL_NOTHING:
            return "nothing to pull"
        if p.returncode != 0:
            raise AdapterError(f"prepare command failed ({p.returncode}): {(p.stderr or '').strip()[-300:]}")
        return "pulled"

    def discover(self) -> Iterable[AssetRef]:
        return self._scan(settled=True)

    def present(self) -> list[AssetRef]:
        """Every media file in the folder, settled or not: what a puller must not pile more on top of."""
        return list(self._scan(settled=False))

    def _scan(self, *, settled: bool) -> Iterable[AssetRef]:
        if not self.root.is_dir():
            if self.prepare_cmd:  # the puller has not created it yet
                return
            raise AdapterError(f"source folder {self.root} does not exist")
        walker = self.root.rglob("*") if self.recursive else self.root.glob("*")
        found = []
        for p in walker:
            name = p.name
            if not p.is_file() or name.startswith(".") or name.endswith((".partial", ".part", ".icloud", ".tmp")):
                continue  # hidden files, in-flight downloads and iCloud placeholders are not originals yet
            ext = p.suffix.lower()
            if ext not in self.exts:
                continue
            st = p.stat()
            if settled and self._now() - st.st_mtime < self.settle:
                continue  # still being written
            found.append((st.st_mtime, str(p), p, st.st_size, ext))
        for mtime, _s, p, size, ext in sorted(found):
            rel = p.relative_to(self.root).as_posix()
            yield AssetRef(asset_id=f"{rel}#{size}", filename=p.name, size_bytes=size,
                           kind="video" if ext in VIDEO_EXTS else "photo",
                           created_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(mtime)),
                           meta={"relpath": rel})

    def fetch(self, ref: AssetRef, scratch: Path) -> Fetched:
        src = self.root / ref.meta["relpath"]
        if not self.uses_scratch:
            return Fetched(str(src), owned=False)
        dest_dir = Path(scratch) / "source" / hashlib.sha1(ref.asset_id.encode()).hexdigest()[:12]
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / ref.filename
        shutil.copy2(src, dest)
        return Fetched(str(dest), owned=True)

    def release(self, ref: AssetRef, fetched: Fetched) -> None:
        if fetched.owned:
            Path(fetched.path).unlink(missing_ok=True)
            try:
                Path(fetched.path).parent.rmdir()
            except OSError:
                pass
        if self.mode == "discard":
            src = self.root / ref.meta["relpath"]
            if src.is_file() and src.stat().st_size == ref.size_bytes:  # a file that changed since discovery stays
                src.unlink()
        if self.mode == "move":
            src = self.root / ref.meta["relpath"]
            if src.exists():
                target = self.done / ref.meta["relpath"]
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists():
                    target = target.with_name(f"{target.stem}.{int(self._now())}{target.suffix}")
                shutil.move(str(src), str(target))


class FolderSink:
    """Drops clips into a directory (for example one that the Ente desktop app watches).

    The file appears under its final name only when complete, so a watcher never sees a partial clip.
    confirm_cmd is how Ente is asked whether it holds the clip; without it the sink cannot confirm.
    """

    def __init__(self, dest: str, *, mode: str = "copy", confirm_cmd: list[str] | None = None,
                 trust_handover: bool = False, confirm_timeout_s: float = 120, staging_dir: str = "",
                 withdraw: bool = True) -> None:
        if mode not in ("copy", "hardlink", "move"):
            raise AdapterError("mode must be copy, hardlink or move")
        if not isinstance(withdraw, bool):
            raise AdapterError("sink.withdraw must be true or false")
        self.withdraws = withdraw  # False: confirmed clips stay in the drop folder (and in their Ente album)
        self.dest = Path(dest).expanduser()
        # Staged beside the watched folder, not inside it: a watcher never sees a half-written clip.
        self.staging = Path(staging_dir).expanduser() if staging_dir else self.dest.with_name(self.dest.name + ".staging")
        self.mode, self.confirm_cmd, self.confirm_timeout = mode, confirm_cmd, confirm_timeout_s
        self.trust = trust_handover and not confirm_cmd  # UNSAFE when True; a confirm command always wins
        self.can_confirm = bool(confirm_cmd) or trust_handover
        self.last_answer = ""  # what the confirm command printed last time; logged when a wait times out

    def upload(self, path: Path, clip: ClipMeta) -> str:
        self.dest.mkdir(parents=True, exist_ok=True)
        self.staging.mkdir(parents=True, exist_ok=True)
        final = self.dest / clip.filename
        if final.is_file() and final.stat().st_size == clip.bytes:
            return str(final)  # already handed over; touching it again could make a watcher upload it twice
        if final.exists():
            raise IntegrityError(f"{final} already exists and is not this clip ({clip.bytes} bytes expected); a drop "
                                 "file in place is never rewritten, so a human must look")
        tmp = self.staging / f"{clip.filename}.lofbridge-tmp"
        tmp.unlink(missing_ok=True)
        if self.mode == "hardlink":
            try:
                os.link(path, tmp)
            except OSError:
                shutil.copyfile(path, tmp)
        else:
            shutil.copyfile(path, tmp)
        try:
            os.replace(tmp, final)  # atomic when staging and dest share a filesystem (the default layout)
        except OSError:
            shutil.copyfile(tmp, final.with_name(f".{final.name}.lofbridge-tmp"))
            os.replace(final.with_name(f".{final.name}.lofbridge-tmp"), final)
            tmp.unlink(missing_ok=True)
        return str(final)

    def withdraw(self, ref: str, clip: ClipMeta, *, keep: tuple[str, ...] = ()) -> None:
        """Remove the clip's copy from the drop folder once Ente confirmed it. Only a file that still has the clip's size
        is removed, and never a path in `keep`. A file that is already gone is fine (a resume after a crash)."""
        if not self.withdraws:  # the owner keeps the drop copies (sink.withdraw: false)
            return
        final = self.dest / clip.filename
        if any(final.resolve() == Path(k).resolve() for k in keep):
            logging.getLogger("lofbridge").warning("%s is the original itself; left in place", final)
            return
        try:
            st = final.stat()
        except FileNotFoundError:
            return
        if final.is_file() and st.st_size == clip.bytes:
            final.unlink()
        else:
            logging.getLogger("lofbridge").warning("%s is not this clip (%d bytes expected); left in place",
                                                   final, clip.bytes)

    def copies_onto(self, path: Path) -> bool:
        """True when upload() writes a second full copy on the file system that holds `path` (the disk guard counts it).
        A hard link on the same file system costs no space."""
        if self.mode == "hardlink":
            return False
        return _device(self.dest) == _device(Path(path))

    def confirm(self, ref: str, clip: ClipMeta) -> bool:
        if self.confirm_cmd:
            p = run_command(self.confirm_cmd, _clip_values(ref, clip), timeout=self.confirm_timeout)
            self.last_answer = ((p.stdout or "") + " " + (p.stderr or "")).strip()[-300:]
            if p.returncode == 0:
                return True
            if p.returncode == 1:
                return False
            if p.returncode == 2:
                raise IntegrityError((p.stderr or p.stdout or "integrity mismatch").strip()[-300:])
            raise AdapterError(f"confirm command failed ({p.returncode}): {(p.stderr or '').strip()[-300:]}")
        if self.trust:  # UNSAFE: the file reached the drop folder, which proves nothing about Ente
            return Path(ref).is_file() and Path(ref).stat().st_size == clip.bytes
        return False


def _device(path: Path) -> int | None:
    """st_dev of the path, or of its nearest folder that exists."""
    for p in (path, *path.parents):
        try:
            return os.stat(p).st_dev
        except OSError:
            continue
    return None


def _clip_values(ref: str, c: ClipMeta) -> dict:
    return {"ref": ref, "path": ref, "blake2b": c.blake2b, "stored_size": str(c.stored_size), "name": c.filename, "original_name": c.original_filename, "asset_id": c.asset_id,
            "sha256": c.sha256, "bytes": str(c.bytes), "index": str(c.index), "count": str(c.count),
            "creation_time": c.creation_time or "", "source_creation_time": c.source_creation_time or ""}
