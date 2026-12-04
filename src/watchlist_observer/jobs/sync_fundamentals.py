from __future__ import annotations

import logging
from typing import Any

from ..comein.client import ComeInMCPClient
from ..comein.fundamentals import sync_fundamentals_for_symbol
from ..db import Database
from ..events import bus

logger = logging.getLogger(__name__)


def _flatten_metrics(payload: dict[str, Any]) -> dict[str, Any]:
    metrics = ((payload.get("snapshot") or {}).get("metrics")) or {}
    flat = {}
    for k, v in metrics.items():
        if isinstance(v, dict):
            flat[k] = v.get("value")
        else:
            flat[k] = v
    return flat


def _diff_fields(old: dict[str, Any] | None, new_payload: dict[str, Any]) -> list[str]:
    if not old:
        return list(_flatten_metrics(new_payload).keys())[:20]
    old_m = _flatten_metrics(old.get("payload") or old)
    new_m = _flatten_metrics(new_payload)
    changed = []
    for k, v in new_m.items():
        if old_m.get(k) != v:
            changed.append(k)
    return changed


async def run_fundamentals_sync(
    client: ComeInMCPClient,
    db: Database,
    full_code: str | None = None,
) -> list[dict[str, Any]]:
    items = db.list_watchlist()
    if full_code:
        items = [i for i in items if i["full_code"] == full_code]
    results = []
    for item in items:
        try:
            prev = db.get_fundamental_snapshot(item["full_code"])
            synced = sync_fundamentals_for_symbol(
                client,
                query=item["query"],
                name=item["name"],
                symbol=item["symbol"],
                market=item["market"],
                full_code=item["full_code"],
            )
            changed = _diff_fields(prev, synced["payload"])
            db.upsert_fundamental_snapshot(item["full_code"], synced["payload"], changed)
            new_feed = []
            for feed_item in synced["feed"]:
                inserted = db.upsert_feed_item(feed_item)
                if inserted:
                    new_feed.append(feed_item)
                    await bus.publish(
                        "fundamentals",
                        {
                            "type": "feed",
                            "symbol": item["full_code"],
                            "payload": feed_item,
                        },
                    )
            if changed:
                await bus.publish(
                    "fundamentals",
                    {
                        "type": "snapshot",
                        "symbol": item["full_code"],
                        "payload": {
                            "changed_fields": changed,
                            "updated_at": True,
                        },
                    },
                )
            results.append(
                {
                    "full_code": item["full_code"],
                    "changed_fields": changed,
                    "new_feed_count": len(new_feed),
                }
            )
        except Exception:
            logger.exception("fundamentals sync failed for %s", item.get("full_code"))
            results.append({"full_code": item.get("full_code"), "error": True})
    return results
