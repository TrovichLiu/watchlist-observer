#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Source protocols for quotes and feeds."""
from __future__ import annotations

from typing import List, Protocol, runtime_checkable

from ..models import Bar, FeedItem, Stock


class SourceError(RuntimeError):
    pass


@runtime_checkable
class QuoteSource(Protocol):
    def load_bars(self, stock: Stock) -> List[Bar]:
        ...


@runtime_checkable
class FeedSource(Protocol):
    def load_feeds(self, stock: Stock) -> tuple[List[FeedItem], List[FeedItem]]:
        """Return (digest_items, tracking_items)."""
        ...
