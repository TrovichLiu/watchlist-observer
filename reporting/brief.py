#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Assemble text/JSON brief: digest + tracking + technical alerts."""
from __future__ import annotations

from typing import List, Sequence

from .models import Alert, FeedItem, Stock


def _clip(text: str, n: int = 120) -> str:
    text = " ".join((text or "").split())
    if len(text) <= n:
        return text
    return text[: n - 1].rstrip() + "…"


def _feed_line(item: FeedItem) -> str:
    label = item.kind_label or item.kind
    return f"- [{label}] {item.name} {item.code}：{item.title} — {_clip(item.summary)}"


def build_brief_markdown(
    stocks: Sequence[Stock],
    digest_items: Sequence[FeedItem],
    tracking_items: Sequence[FeedItem],
    alerts: Sequence[Alert],
    *,
    as_of: str,
) -> str:
    names = "、".join(s.name for s in stocks) or "（空）"
    lines: List[str] = [
        f"# 自选股观察简报 · {as_of}",
        "",
        f"标的：{names}",
        "",
        "## 一、资讯汇总",
    ]
    if digest_items:
        lines.extend(_feed_line(x) for x in digest_items)
    else:
        lines.append("- 本次没有读到资讯汇总。")
    lines += ["", "## 二、动态跟踪"]
    if tracking_items:
        lines.extend(_feed_line(x) for x in tracking_items)
    else:
        lines.append("- 本次没有读到动态跟踪。")
    lines += ["", "## 三、技术面提醒"]
    if alerts:
        for a in alerts:
            lines.append(f"- [{a.direction}] {a.title} — {a.detail}")
    else:
        lines.append("- 本次没有新的转折提醒。")
    lines += [
        "",
        "> 默认数据源为本地 fixtures（无远程 API）。私有情报源请在仓外适配器接入。"
        "本工具仅供信息观察与学习，不构成投资建议。",
        "",
    ]
    return "\n".join(lines)
