from __future__ import annotations

import logging
from typing import Any

from ..comein.client import ComeInMCPClient
from ..config import Settings
from ..db import Database
from ..events import bus
from ..technical.scanner import scan_symbol

logger = logging.getLogger(__name__)


async def run_technical_scan(
    client: ComeInMCPClient,
    db: Database,
    settings: Settings,
    full_code: str | None = None,
) -> list[dict[str, Any]]:
    items = db.list_watchlist()
    if full_code:
        items = [i for i in items if i["full_code"] == full_code]
    results = []
    for item in items:
        try:
            scanned = scan_symbol(client, db, item, settings)
            for alert in scanned["alerts"]:
                await bus.publish(
                    "alerts",
                    {
                        "type": "alert",
                        "symbol": item["full_code"],
                        "payload": alert,
                    },
                )
            results.append(
                {
                    "full_code": item["full_code"],
                    "alert_count": len(scanned["alerts"]),
                    "latest_close": scanned["state"].get("latest_close"),
                }
            )
        except Exception:
            logger.exception("technical scan failed for %s", item.get("full_code"))
            results.append({"full_code": item.get("full_code"), "error": True})
    return results
