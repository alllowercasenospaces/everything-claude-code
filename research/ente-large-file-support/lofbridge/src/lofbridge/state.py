"""Crash-safe state in SQLite. See SPEC.md section 8. Implement exactly the transition rules there."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class AssetState(str, Enum):
    DISCOVERED = "DISCOVERED"  # seen in the source; nothing done
    FETCHED = "FETCHED"  # the original is local (scratch or in place) and its size and hash are recorded
    PLANNED = "PLANNED"  # the source is probed, the cut plan is chosen and the clip rows exist
    PROCESSING = "PROCESSING"  # clips are being cut, uploaded and confirmed
    CONFIRMED = "CONFIRMED"  # every clip is confirmed in Ente
    RELEASED = "RELEASED"  # clips purged, scratch original deleted, source cache released
    FAILED = "FAILED"  # retryable error; see last_error
    QUARANTINED = "QUARANTINED"  # needs a human (unsupported file, impossible plan)


class ClipState(str, Enum):
    PENDING = "PENDING"
    CUT = "CUT"  # file written, hash recorded
    UPLOADED = "UPLOADED"  # handed to the sink
    CONFIRMED = "CONFIRMED"  # the sink proves Ente has it
    PURGED = "PURGED"  # local file deleted; only legal after CONFIRMED


class IllegalTransition(RuntimeError):
    pass


@dataclass
class AssetRow:
    asset_id: str
    filename: str
    size_bytes: int
    kind: str
    state: AssetState
    created_at: str | None
    first_seen: float
    updated: float
    meta: dict = field(default_factory=dict)
    plan: dict | None = None
    failures: int = 0
    last_error: str | None = None


@dataclass
class ClipRow:
    asset_id: str
    index: int
    count: int
    filename: str
    state: ClipState
    bytes: int | None = None
    sha256: str | None = None
    path: str | None = None
    upload_ref: str | None = None


@dataclass
class Event:
    ts: float
    asset_id: str
    kind: str  # "asset_state", "clip_state", "note"
    detail: str



import json
import sqlite3
import time

ASSET_T = {
    AssetState.DISCOVERED: {AssetState.FETCHED, AssetState.FAILED, AssetState.QUARANTINED},
    AssetState.FETCHED: {AssetState.PLANNED, AssetState.FAILED, AssetState.QUARANTINED},
    AssetState.PLANNED: {AssetState.PROCESSING, AssetState.FAILED, AssetState.QUARANTINED},
    AssetState.PROCESSING: {AssetState.CONFIRMED, AssetState.FAILED, AssetState.QUARANTINED},
    AssetState.CONFIRMED: {AssetState.RELEASED, AssetState.FAILED},
    AssetState.RELEASED: set(), AssetState.FAILED: set(), AssetState.QUARANTINED: set(),
}
CLIP_T = {
    ClipState.PENDING: {ClipState.CUT},
    ClipState.CUT: {ClipState.CUT, ClipState.UPLOADED, ClipState.PENDING},
    ClipState.UPLOADED: {ClipState.CUT, ClipState.CONFIRMED, ClipState.PENDING},
    ClipState.CONFIRMED: {ClipState.PURGED},
    ClipState.PURGED: set(),
}


class StateStore:
    def __init__(self, path=":memory:", clock=time.time):
        self._clock = clock
        self.db = sqlite3.connect(str(path), isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS assets(asset_id TEXT PRIMARY KEY, filename TEXT, size_bytes INT, kind TEXT, state TEXT,
          created_at TEXT, first_seen REAL, updated REAL, meta TEXT, plan TEXT, failures INT DEFAULT 0, last_error TEXT);
        CREATE TABLE IF NOT EXISTS clips(asset_id TEXT, idx INT, count INT, filename TEXT, state TEXT, bytes INT,
          sha256 TEXT, path TEXT, upload_ref TEXT, PRIMARY KEY(asset_id, idx));
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, asset_id TEXT, kind TEXT, detail TEXT);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
        """)

    def get_value(self, key, default=None):
        """A small JSON value that belongs to the run, not to an asset (for example the puller's failure streak)."""
        r = self.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return default if r is None else json.loads(r["value"])

    def set_value(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO settings(key, value) VALUES(?, ?)", (key, json.dumps(value)))

    def close(self):
        self.db.close()

    def _asset(self, r):
        return None if r is None else AssetRow(r["asset_id"], r["filename"], r["size_bytes"], r["kind"], AssetState(r["state"]),
                                               r["created_at"], r["first_seen"], r["updated"], json.loads(r["meta"] or "{}"),
                                               json.loads(r["plan"]) if r["plan"] else None, r["failures"], r["last_error"])

    def update_meta(self, asset_id, **values):
        """Merge keys into the asset's meta dict (atomic read-modify-write). Returns the new meta."""
        a = self.get_asset(asset_id)
        if a is None:
            raise KeyError(asset_id)
        meta = {**a.meta, **values}
        self.db.execute("UPDATE assets SET meta=?, updated=? WHERE asset_id=?", (json.dumps(meta), self._clock(), asset_id))
        return meta

    def get_asset(self, asset_id):
        return self._asset(self.db.execute("SELECT * FROM assets WHERE asset_id=?", (asset_id,)).fetchone())

    def upsert_asset(self, asset_id, filename, size_bytes, kind, created_at=None, meta=None):
        now = self._clock()
        existing = self.get_asset(asset_id)
        if existing is None:
            self.db.execute("INSERT INTO assets(asset_id,filename,size_bytes,kind,state,created_at,first_seen,updated,meta) VALUES(?,?,?,?,?,?,?,?,?)",
                            (asset_id, filename, size_bytes, kind, AssetState.DISCOVERED.value, created_at, now, now, json.dumps(meta or {})))
        elif (existing.filename, existing.size_bytes) != (filename, size_bytes):  # re-discovery must not reset backoff timers
            self.db.execute("UPDATE assets SET filename=?, size_bytes=?, updated=? WHERE asset_id=?", (filename, size_bytes, now, asset_id))
        return self.get_asset(asset_id)

    def assets_in_state(self, *states, limit=None):
        q = ",".join("?" * len(states))
        sql = f"SELECT * FROM assets WHERE state IN ({q}) ORDER BY first_seen, rowid" + (f" LIMIT {int(limit)}" if limit else "")
        return [self._asset(r) for r in self.db.execute(sql, [s.value for s in states])]

    def log(self, asset_id, kind, detail=""):
        self.db.execute("INSERT INTO events(ts,asset_id,kind,detail) VALUES(?,?,?,?)", (self._clock(), asset_id, kind, detail))

    def events(self, asset_id):
        return [Event(r["ts"], r["asset_id"], r["kind"], r["detail"]) for r in
                self.db.execute("SELECT * FROM events WHERE asset_id=? ORDER BY ts, id", (asset_id,))]

    def clips(self, asset_id):
        return [ClipRow(r["asset_id"], r["idx"], r["count"], r["filename"], ClipState(r["state"]), r["bytes"], r["sha256"], r["path"], r["upload_ref"])
                for r in self.db.execute("SELECT * FROM clips WHERE asset_id=? ORDER BY idx", (asset_id,))]

    def _move(self, a, new, error=None):
        old = a.state
        self.db.execute("UPDATE assets SET state=?, updated=?, failures=failures+?, last_error=COALESCE(?, last_error) WHERE asset_id=?",
                        (new.value, self._clock(), 1 if new == AssetState.FAILED else 0, error, a.asset_id))
        self.log(a.asset_id, "asset_state", f"{old.value}->{new.value}")
        return self.get_asset(a.asset_id)

    def set_asset_state(self, asset_id, new_state, *, error=None):
        a = self.get_asset(asset_id)
        if a is None:
            raise KeyError(asset_id)
        if new_state not in ASSET_T[a.state]:
            raise IllegalTransition(f"{a.state.value}->{new_state.value}")
        states = {c.state for c in self.clips(asset_id)}
        if new_state == AssetState.CONFIRMED and not states <= {ClipState.CONFIRMED, ClipState.PURGED}:
            raise IllegalTransition("clips are not all confirmed")
        if new_state in (AssetState.CONFIRMED, AssetState.RELEASED) and not states:
            raise IllegalTransition("the asset has no clips, so nothing was uploaded")
        if new_state == AssetState.RELEASED and not states <= {ClipState.PURGED}:
            raise IllegalTransition("clips are not all purged")
        return self._move(a, new_state, error)

    def retry(self, asset_id):
        a = self.get_asset(asset_id)
        if a is None:
            raise KeyError(asset_id)
        if a.state not in (AssetState.FAILED, AssetState.QUARANTINED):
            raise IllegalTransition("only FAILED or QUARANTINED assets can be retried")
        return self._move(a, AssetState.PLANNED if a.plan else AssetState.DISCOVERED)

    def set_plan(self, asset_id, plan, clip_filenames):
        a = self.get_asset(asset_id)
        if a is None:
            raise KeyError(asset_id)
        if a.state not in (AssetState.FETCHED, AssetState.PLANNED):
            raise IllegalTransition("a plan can only be set between fetch and processing")
        self.db.execute("DELETE FROM clips WHERE asset_id=?", (asset_id,))
        n = len(clip_filenames)
        for i, fn in enumerate(clip_filenames, 1):
            self.db.execute("INSERT INTO clips(asset_id,idx,count,filename,state) VALUES(?,?,?,?,?)", (asset_id, i, n, fn, ClipState.PENDING.value))
        self.db.execute("UPDATE assets SET plan=? WHERE asset_id=?", (json.dumps(plan), asset_id))
        if a.state != AssetState.PLANNED:
            self._move(self.get_asset(asset_id), AssetState.PLANNED)

    def set_clip_state(self, asset_id, index, new_state, *, bytes=None, sha256=None, path=None, upload_ref=None):
        r = self.db.execute("SELECT * FROM clips WHERE asset_id=? AND idx=?", (asset_id, index)).fetchone()
        if r is None:
            raise KeyError((asset_id, index))
        old = ClipState(r["state"])
        if new_state not in CLIP_T[old]:
            raise IllegalTransition(f"clip {old.value}->{new_state.value}")
        self.db.execute("UPDATE clips SET state=?, bytes=COALESCE(?,bytes), sha256=COALESCE(?,sha256), path=COALESCE(?,path), upload_ref=COALESCE(?,upload_ref) WHERE asset_id=? AND idx=?",
                        (new_state.value, bytes, sha256, path, upload_ref, asset_id, index))
        self.log(asset_id, "clip_state", f"{index}:{old.value}->{new_state.value}")
        return [c for c in self.clips(asset_id) if c.index == index][0]

    def clip_name_taken(self, filename, asset_id):
        """True when another asset already has a clip of this name. Case is ignored: the Mac's file system ignores it."""
        return self.db.execute("SELECT 1 FROM clips WHERE lower(filename)=lower(?) AND asset_id!=? LIMIT 1",
                               (filename, asset_id)).fetchone() is not None

    def summary(self):
        return {r["state"]: r["n"] for r in self.db.execute("SELECT state, COUNT(*) n FROM assets GROUP BY state")}
