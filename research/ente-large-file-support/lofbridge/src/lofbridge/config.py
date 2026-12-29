"""Configuration: the defaults live in the dataclasses (and in parameters.yaml); a user file overrides any key."""
from __future__ import annotations

import difflib
import json
import re
import typing
from dataclasses import dataclass, field, fields, is_dataclass, replace
from pathlib import Path

from .params import ParamError, Params
from .split import SplitSettings

GB = 10**9
_UNITS = {"b": 1, "kb": 10**3, "mb": 10**6, "gb": 10**9, "tb": 10**12,
          "kib": 2**10, "mib": 2**20, "gib": 2**30, "tib": 2**40}
_SIZE = re.compile(r"^\s*([0-9]*\.?[0-9]+)\s*([a-z]*)\s*$", re.I)


class ConfigError(ValueError):
    pass


def parse_size(value) -> int:
    """Bytes from an int or a string such as '9.8GB' (decimal) or '10GiB' (binary)."""
    if isinstance(value, bool):
        raise ConfigError(f"not a size: {value!r}")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value == int(value):
        return int(value)
    if isinstance(value, str):
        m = _SIZE.match(value)
        if m and (m.group(2).lower() or "b") in _UNITS:
            return int(round(float(m.group(1)) * _UNITS[m.group(2).lower() or "b"]))
    raise ConfigError(f"not a size: {value!r}")


@dataclass(frozen=True)
class VerifyConfig:
    enabled: bool = True
    duration_tolerance_s: float = 0.5
    audio_seam_tolerance_packets: int = 1
    require_hdr_signature: bool = True
    on_signalling_loss: str = "warn"  # "warn": record that stream copy dropped the Dolby Vision box; "quarantine": stop

    def __post_init__(self) -> None:
        if self.on_signalling_loss not in ("warn", "quarantine"):
            raise ParamError(f"on_signalling_loss must be 'warn' or 'quarantine', not {self.on_signalling_loss!r}")


@dataclass(frozen=True)
class PathsConfig:
    state_dir: str = "~/.lofbridge"
    scratch_dir: str = ""  # empty: <state_dir>/scratch.noindex (the suffix keeps Spotlight out)
    manifest_dir: str = ""  # empty: <state_dir>/manifests

    def resolve(self) -> dict[str, Path]:
        base = Path(self.state_dir).expanduser()
        return {"state_dir": base, "db": base / "state.db", "lock": base / "run.lock", "stop": base / "STOP",
                "scratch": Path(self.scratch_dir).expanduser() if self.scratch_dir else base / "scratch.noindex",
                "manifests": Path(self.manifest_dir).expanduser() if self.manifest_dir else base / "manifests",
                "logs": base / "logs"}


@dataclass(frozen=True)
class DiskConfig:
    reserve_bytes: int = 30 * GB  # free space that must remain after the scratch need is met


@dataclass(frozen=True)
class PipelineConfig:
    batch_size: int = 1  # assets processed per run; 0 means no limit
    max_failures: int = 3  # an asset that failed this many times waits for a manual `retry`
    retry_backoff_s: tuple[int, ...] = (300, 1800, 7200)
    include_photos: bool = True
    require_size_match: bool = True  # fetched size must equal the size the source announced


@dataclass(frozen=True)
class ConfirmConfig:
    required: bool = True  # False lets a clip count as confirmed once uploaded. Unsafe: see SPEC.md section 9.
    timeout_s: float = 3600.0
    poll_s: float = 30.0
    max_timeouts: int = 24  # confirmation waits that may time out; a budget of its own, apart from max_failures


@dataclass(frozen=True)
class MacosConfig:
    label: str = "local.lofbridge"
    start_interval_s: int = 900
    keep_awake: bool = True  # wrap the run in caffeinate so the Mac does not idle-sleep (see SPEC.md section 10)
    caffeinate_flags: tuple[str, ...] = ("-i", "-m", "-s")  # idle, disk idle, system sleep (the last only on AC power)
    nice: int = 10
    run_at_load: bool = True
    exit_timeout_s: int = 60  # how long launchd waits after SIGTERM before SIGKILL
    path: str = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"  # launchd's own PATH is minimal
    env: dict = field(default_factory=dict)  # extra variables for the job. Never put secrets here.


@dataclass(frozen=True)
class LoggingConfig:
    level: str = "INFO"
    file: str = ""  # empty: <state_dir>/logs/lofbridge.log


@dataclass(frozen=True)
class Config:
    policy: Params = field(default_factory=Params)
    split: SplitSettings = field(default_factory=SplitSettings)
    verify: VerifyConfig = field(default_factory=VerifyConfig)
    paths: PathsConfig = field(default_factory=PathsConfig)
    disk: DiskConfig = field(default_factory=DiskConfig)
    pipeline: PipelineConfig = field(default_factory=PipelineConfig)
    confirm: ConfirmConfig = field(default_factory=ConfirmConfig)
    source: dict = field(default_factory=lambda: {"type": "folder"})
    sink: dict = field(default_factory=lambda: {"type": "folder"})
    macos: MacosConfig = field(default_factory=MacosConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)


def _coerce(tp, value, where: str):
    origin = typing.get_origin(tp)
    if tp is int:
        if where.endswith("_bytes"):
            return parse_size(value)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value):
            raise ConfigError(f"{where}: expected an integer, got {value!r}")
        return int(value)
    if tp is float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ConfigError(f"{where}: expected a number, got {value!r}")
        return float(value)
    if tp is bool:
        if not isinstance(value, bool):
            raise ConfigError(f"{where}: expected true or false, got {value!r}")
        return value
    if tp is str:
        if not isinstance(value, str):
            raise ConfigError(f"{where}: expected text, got {value!r}")
        return value
    if tp is dict:
        if not isinstance(value, dict):
            raise ConfigError(f"{where}: expected a mapping, got {value!r}")
        return dict(value)
    if origin is tuple:
        if not isinstance(value, (list, tuple)):
            raise ConfigError(f"{where}: expected a list, got {value!r}")
        inner = typing.get_args(tp)[0]
        return tuple(_coerce(inner, v, where) for v in value)
    return value


def _build(cls, data: dict, where: str):
    if not isinstance(data, dict):
        raise ConfigError(f"{where or 'config'}: expected a mapping, got {data!r}")
    hints = typing.get_type_hints(cls)
    names = {f.name for f in fields(cls)}
    out = {}
    for key, value in data.items():
        path = f"{where}.{key}" if where else key
        if key not in names:
            near = difflib.get_close_matches(key, sorted(names), n=1)
            raise ConfigError(f"{path}: unknown key" + (f"; did you mean {near[0]}?" if near else ""))
        tp = hints[key]
        out[key] = _build(tp, value, path) if is_dataclass(tp) else _coerce(tp, value, path)
    try:
        return cls(**out)
    except ParamError as e:
        raise ConfigError(f"{where or 'config'}: {e}") from e


def load_config(source=None) -> Config:
    """Defaults, or defaults overridden by a YAML/JSON file path or a plain dict."""
    if source is None:
        return Config()
    if isinstance(source, (str, Path)):
        text = Path(source).expanduser().read_text()
        if str(source).endswith(".json"):
            data = json.loads(text)
        else:
            import yaml
            data = yaml.safe_load(text) or {}
    else:
        data = source
    data = dict(data)
    data.pop("version", None)
    return _build(Config, data, "")


def to_plain(cfg: Config) -> dict:
    """The effective configuration as plain data (for `lofbridge params` and for tests)."""
    def conv(v):
        if is_dataclass(v):
            return {f.name: conv(getattr(v, f.name)) for f in fields(v)}
        if isinstance(v, tuple):
            return [conv(x) for x in v]
        if isinstance(v, dict):
            return {k: conv(x) for k, x in v.items()}
        return v
    return conv(cfg)


def with_policy(cfg: Config, **changes) -> Config:
    return replace(cfg, policy=replace(cfg.policy, **changes))
