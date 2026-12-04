"""Pull and normalize fundamentals / news from ComeIn MCP."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from .client import ComeInMCPClient


def _hash_id(*parts: str) -> str:
    raw = "|".join(parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]


def _first_data(payload: Any) -> Any:
    if isinstance(payload, dict):
        if "data" in payload:
            return payload["data"]
        return payload
    return payload


def _snapshot_items_to_dict(items: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for item in items or []:
        name = item.get("name_cn") or item.get("name") or ""
        if not name:
            continue
        out[name] = {
            "value": item.get("value"),
            "unit": item.get("unit"),
        }
    return out


def resolve_symbol(client: ComeInMCPClient, query: str) -> dict[str, str]:
    raw = client.call_tool("get_stock_details", {"queries": [query]})
    data = _first_data(raw)
    if isinstance(data, list) and data:
        info = data[0].get("standardized_info") or {}
        return {
            "symbol": str(info.get("stock_code") or ""),
            "market": str((info.get("stock_full_code") or "??")[:2]),
            "full_code": str(info.get("stock_full_code") or ""),
            "name": str(info.get("stock_short_name") or query),
            "query": query,
            "details": data[0],
        }
    raise ValueError(f"Unable to resolve symbol for query={query!r}")


def fetch_financial_snapshot(client: ComeInMCPClient, query: str) -> dict[str, Any]:
    raw = client.call_tool("get_financial_snapshot", {"queries": [query]})
    data = _first_data(raw)
    if isinstance(data, dict):
        # keyed by name
        for _, block in data.items():
            if isinstance(block, dict) and "snapshotItems" in block:
                return {
                    "meta": block.get("standardizedInfo") or {},
                    "metrics": _snapshot_items_to_dict(block.get("snapshotItems") or []),
                }
    return {"meta": {}, "metrics": {}}


def fetch_price_performance(client: ComeInMCPClient, query: str) -> Any:
    return client.call_tool(
        "pricePerformance",
        {
            "queries": [query],
            "include": [
                "standardized_info",
                "regular_market",
                "period_change",
                "valuation",
                "market_value",
            ],
        },
    )


def fetch_daily_reports(client: ComeInMCPClient, *, keywords: str, stock_code: str, market: str) -> str:
    result = client.call_tool(
        "research_query",
        {
            "type": "dailyReport",
            "keywords": keywords,
            "stockCode": stock_code,
            "market": market,
            "pageSize": 10,
        },
    )
    return result if isinstance(result, str) else str(result)


def fetch_research_resources(client: ComeInMCPClient, query: str, start_time: str) -> Any:
    return client.call_tool(
        "searchComeinResource",
        {
            "query": query,
            "filterImage": True,
            "topK": 8,
            "start_time": start_time,
            "contentTypes": ["comment", "domestic_report", "minutes", "article"],
        },
    )


def parse_daily_report_markdown(text: str, full_code: str) -> list[dict[str, Any]]:
    """Best-effort parse of ComeIn dailyReport markdown into feed items."""
    items: list[dict[str, Any]] = []
    if not text or "暂无数据" in text:
        return items

    # Blocks like: - [title][n] ... - 时间：... - 内容：...
    pattern = re.compile(
        r"- \[(?P<title>[^\]]+)\]\[\d+\]\s*"
        r"(?:- 时间：(?P<time>[^\n]+)\s*)?"
        r"(?:- 内容：(?P<body>.*?)(?=\n- \[|\n共 |\n> |\Z))",
        re.S,
    )
    for m in pattern.finditer(text):
        title = m.group("title").strip()
        published = (m.group("time") or "").strip() or None
        body = (m.group("body") or "").strip()
        # Keep first paragraph as summary
        summary = re.split(r"\n- 投资映射", body, maxsplit=1)[0].strip()
        summary = re.sub(r"\s+", " ", summary)[:500]
        items.append(
            {
                "id": _hash_id("daily_report", full_code, title, published or ""),
                "full_code": full_code,
                "kind": "daily_report",
                "title": title,
                "summary": summary,
                "published_at": published,
                "source": "comein",
                "payload": {"raw": body[:4000]},
            }
        )
    return items


def parse_research_resources(raw: Any, full_code: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    rows = raw if isinstance(raw, list) else []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = (row.get("title") or row.get("reportTitle") or "未命名").strip()
        viewpoint = (row.get("viewpoint") or row.get("chunkText") or row.get("mainText") or "").strip()
        summary = re.sub(r"\s+", " ", viewpoint)[:500]
        doc_id = str(row.get("docId") or row.get("businessId") or title)
        kind_map = {
            "REPORT": "research",
            "COMMENT": "comment",
            "MINUTES": "minutes",
            "ARTICLE": "article",
        }
        kind = kind_map.get(str(row.get("docType") or "").upper(), "research")
        items.append(
            {
                "id": _hash_id("resource", full_code, doc_id, title),
                "full_code": full_code,
                "kind": kind,
                "title": title,
                "summary": summary or title,
                "published_at": None,
                "source": "comein",
                "payload": {
                    "institution": row.get("institutionName"),
                    "author": row.get("author"),
                    "url": row.get("url") or row.get("displayUrl"),
                    "company": row.get("companyName"),
                    "score": row.get("score"),
                },
            }
        )
    return items


def sync_fundamentals_for_symbol(
    client: ComeInMCPClient,
    *,
    query: str,
    name: str,
    symbol: str,
    market: str,
    full_code: str,
    research_start: str = "2025-10-01",
) -> dict[str, Any]:
    details_bundle = resolve_symbol(client, query)
    details = details_bundle.get("details") or {}
    snapshot = fetch_financial_snapshot(client, query)
    price = fetch_price_performance(client, query)
    daily_md = fetch_daily_reports(
        client, keywords=name or query, stock_code=symbol, market=market
    )
    resources = fetch_research_resources(
        client,
        query=f"{name or query}近期经营动态与业绩变化",
        start_time=research_start,
    )

    feed = parse_daily_report_markdown(daily_md, full_code)
    feed.extend(parse_research_resources(resources, full_code))

    payload = {
        "symbol": symbol,
        "market": market,
        "full_code": full_code,
        "name": name,
        "details": details,
        "snapshot": snapshot,
        "price": price,
    }
    return {"payload": payload, "feed": feed}
