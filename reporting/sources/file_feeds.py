#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Local digest/tracking JSON fixtures (open-source default)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from ..cache import fixtures_dir
from ..models import FeedItem, Stock
from .base import SourceError


def _item_from_dict(raw: Dict[str, Any], stock: Stock, channel: str) -> FeedItem:
    return FeedItem(
        id=str(raw.get("id") or f"{stock.code}-{channel}-{raw.get('title', '')[:24]}"),
        code=str(raw.get("code") or stock.code),
        name=str(raw.get("name") or stock.name),
        channel=raw.get("channel") or channel,  # type: ignore[arg-type]
        kind=str(raw.get("kind") or ("daily_report" if channel == "digest" else "research")),
        kind_label=str(raw.get("kind_label") or ""),
        title=str(raw.get("title") or ""),
        summary=str(raw.get("summary") or ""),
        body=str(raw.get("body") or ""),
        published_at=str(raw.get("published_at") or ""),
        institution=str(raw.get("institution") or ""),
        author=str(raw.get("author") or ""),
        url=str(raw.get("url") or ""),
        source=str(raw.get("source") or "file"),
    )


class FileFeedSource:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or (fixtures_dir() / "feeds")

    def load_feeds(self, stock: Stock) -> tuple[List[FeedItem], List[FeedItem]]:
        path = self.root / f"{stock.ticker}.json"
        if not path.is_file():
            # Graceful empty — demo stocks without feeds still get quotes/alerts
            return [], []
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise SourceError(f"Feed fixture must be an object: {path}")
        digest = [_item_from_dict(x, stock, "digest") for x in (raw.get("digest") or [])]
        tracking = [_item_from_dict(x, stock, "tracking") for x in (raw.get("tracking") or [])]
        return digest, tracking
