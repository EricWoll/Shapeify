"""Remembers recently opened/saved files (a small JSON file in the user's config folder)."""
from __future__ import annotations

import json
import os
import sys
from typing import List

MAX_RECENT = 10


def _config_dir() -> str:
    override = os.environ.get("SHAPEIFY_CONFIG_DIR")
    if override:
        return override
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "shapeify")


def _file() -> str:
    return os.path.join(_config_dir(), "recent.json")


def load() -> List[str]:
    """Recent files, newest first. Missing files are dropped; any problem reading gives []."""
    try:
        with open(_file(), "r", encoding="utf-8") as handle:
            paths = json.load(handle)
        return [p for p in paths if isinstance(p, str) and os.path.isfile(p)][:MAX_RECENT]
    except (OSError, ValueError):
        return []


def add(path: str) -> None:
    path = os.path.abspath(path)
    paths = [p for p in load() if p != path]
    paths.insert(0, path)
    try:
        os.makedirs(_config_dir(), exist_ok=True)
        with open(_file(), "w", encoding="utf-8") as handle:
            json.dump(paths[:MAX_RECENT], handle)
    except OSError:
        pass          # remembering files is a convenience, never an error
