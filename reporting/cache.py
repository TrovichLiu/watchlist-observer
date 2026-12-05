#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Simple JSON cache under ./cache."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / "cache"


def cache_path(*parts: str) -> Path:
    path = CACHE_DIR.joinpath(*parts)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def write_json(rel_parts: tuple[str, ...] | list[str], payload: Any) -> Path:
    path = cache_path(*rel_parts)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def read_json(rel_parts: tuple[str, ...] | list[str], default: Any = None) -> Any:
    path = CACHE_DIR.joinpath(*rel_parts)
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def project_root() -> Path:
    return ROOT


def fixtures_dir() -> Path:
    env = os.environ.get("WATCHLIST_FIXTURES")
    if env:
        return Path(env)
    return ROOT / "fixtures"
