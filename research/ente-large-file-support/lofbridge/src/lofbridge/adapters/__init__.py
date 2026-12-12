"""Adapter registry: build a Source or Sink from the `source:` and `sink:` sections of the configuration."""
from __future__ import annotations

from .base import AdapterError, AssetRef, ClipMeta, Fetched, IntegrityError, Sink, Source
from .command import CommandSink, CommandSource
from .folder import FolderSink, FolderSource

__all__ = ["AdapterError", "IntegrityError", "AssetRef", "ClipMeta", "Fetched", "Sink", "Source", "build_source", "build_sink"]


def build_source(section: dict):
    opts = dict(section)
    kind = opts.pop("type", "folder")
    try:
        if kind == "folder":
            return FolderSource(**opts)
        if kind == "command":
            return CommandSource(**opts)
    except TypeError as e:
        raise AdapterError(f"source {kind}: {e}") from e
    raise AdapterError(f"unknown source type {kind!r}; use folder or command")


def build_sink(section: dict):
    opts = dict(section)
    kind = opts.pop("type", "folder")
    try:
        if kind == "folder":
            return FolderSink(**opts)
        if kind == "command":
            return CommandSink(**opts)
    except TypeError as e:
        raise AdapterError(f"sink {kind}: {e}") from e
    raise AdapterError(f"unknown sink type {kind!r}; use folder or command")
