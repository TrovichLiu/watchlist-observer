#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""领域模型：股票、行情 Bar、Feed 条目、技术提醒。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional

FeedChannel = Literal["digest", "tracking"]


@dataclass(frozen=True)
class Stock:
    code: str
    suffix: str  # SZ / SH / HK / US / BJ
    name: str
    status: str = "watch"  # holding / watch
    sector: str = ""
    sector_name: str = ""
    index: str = ""
    index_name: str = ""

    @property
    def ticker(self) -> str:
        return f"{self.code}.{self.suffix}"

    @property
    def full_code(self) -> str:
        return f"{self.suffix.lower()}{self.code}"

    @property
    def is_watch(self) -> bool:
        return self.status == "watch"


@dataclass
class Bar:
    date: str
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


@dataclass
class FeedItem:
    id: str
    code: str
    name: str
    channel: FeedChannel
    kind: str
    title: str
    summary: str = ""
    body: str = ""
    published_at: str = ""
    kind_label: str = ""
    institution: str = ""
    author: str = ""
    url: str = ""
    source: str = "file"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "channel": self.channel,
            "kind": self.kind,
            "kind_label": self.kind_label,
            "title": self.title,
            "summary": self.summary,
            "body": self.body,
            "published_at": self.published_at,
            "institution": self.institution,
            "author": self.author,
            "url": self.url,
            "source": self.source,
        }


@dataclass
class Alert:
    full_code: str
    signal_type: str
    direction: str
    title: str
    detail: str
    bar_date: str = ""
    acked: bool = False
    created_at: str = ""
    id: Optional[int] = None


@dataclass
class TechnicalState:
    full_code: str
    name: str
    payload: Dict[str, Any] = field(default_factory=dict)


@dataclass
class BriefBundle:
    stocks: List[Stock]
    digest_items: List[FeedItem]
    tracking_items: List[FeedItem]
    alerts: List[Alert]
    body: str = ""
