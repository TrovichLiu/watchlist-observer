"""Scan one symbol using ComeIn K-line + local indicator engine."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from ..comein.client import ComeInMCPClient
from ..config import Settings
from ..db import Database, utcnow
from .indicators import detect_cross, macd, sma, zigzag


def _bars_from_kline(raw: Any) -> list[dict[str, Any]]:
    data = raw.get("data") if isinstance(raw, dict) else raw
    if not isinstance(data, dict):
        return []
    bars = data.get("bars") or []
    # normalize ascending by date
    def key(b: dict[str, Any]) -> str:
        return str(b.get("period_end_date") or b.get("bar_end_time") or "")

    return sorted(bars, key=key)


def _cooldown_ok(db: Database, key: str, cooldown_days: int) -> bool:
    last = db.get_cooldown(key)
    if not last:
        return True
    try:
        last_dt = datetime.fromisoformat(last.replace("Z", "+00:00"))
    except ValueError:
        return True
    return datetime.now(timezone.utc) - last_dt >= timedelta(days=cooldown_days)


def scan_symbol(
    client: ComeInMCPClient,
    db: Database,
    item: dict[str, Any],
    settings: Settings,
) -> dict[str, Any]:
    query = item.get("query") or item.get("name") or item["full_code"]
    # ComeIn returns the *oldest* N bars when order=asc + limit.
    # Fetch newest first, then sort ascending for indicator math.
    raw = client.call_tool(
        "get_stock_kline",
        {
            "query": query,
            "freq": settings.kline_freq,
            "limit": settings.kline_limit,
            "order": "desc",
            "adjust": "front",
        },
    )
    bars = _bars_from_kline(raw)
    closes = [float(b["close_price"]) for b in bars if b.get("close_price") is not None]
    dates = [str(b.get("period_end_date") or "") for b in bars if b.get("close_price") is not None]

    ma_s = sma(closes, settings.ma_short)
    ma_l = sma(closes, settings.ma_long)
    dif, dea, hist = macd(closes)
    zz = zigzag(closes, step=3)

    ma_crosses = detect_cross(ma_s, ma_l)
    macd_crosses = detect_cross(dif, dea)

    latest = {
        "full_code": item["full_code"],
        "name": item.get("name"),
        "freq": settings.kline_freq,
        "bar_count": len(closes),
        "latest_date": dates[-1] if dates else None,
        "latest_close": closes[-1] if closes else None,
        "ma_short": ma_s[-1] if ma_s else None,
        "ma_long": ma_l[-1] if ma_l else None,
        "macd_dif": dif[-1] if dif else None,
        "macd_dea": dea[-1] if dea else None,
        "macd_hist": hist[-1] if hist else None,
        "zigzag_recent": [
            {
                "date": dates[p["index"]] if p["index"] < len(dates) else None,
                "price": p["price"],
                "type": p["type"],
            }
            for p in zz[-5:]
        ],
        "ma_cross_recent": [
            {"date": dates[e["index"]], "direction": e["direction"]}
            for e in ma_crosses[-3:]
            if e["index"] < len(dates)
        ],
        "macd_cross_recent": [
            {"date": dates[e["index"]], "direction": e["direction"]}
            for e in macd_crosses[-3:]
            if e["index"] < len(dates)
        ],
    }
    db.upsert_technical_state(item["full_code"], latest)

    new_alerts: list[dict[str, Any]] = []

    def maybe_alert(
        signal_type: str,
        direction: str,
        index: int,
        title: str,
        detail: str,
    ) -> None:
        if index < 0 or index >= len(dates):
            return
        # only alert on recent bars (last 3 trading days worth)
        if index < len(dates) - 3:
            return
        bar_date = dates[index]
        cd_key = f"{item['full_code']}:{signal_type}:{direction}"
        if not _cooldown_ok(db, cd_key, settings.alert_cooldown_days):
            return
        alert = db.insert_alert(
            {
                "full_code": item["full_code"],
                "signal_type": signal_type,
                "direction": direction,
                "title": title,
                "detail": detail,
                "bar_date": bar_date,
            }
        )
        if alert:
            db.set_cooldown(cd_key, utcnow())
            new_alerts.append(alert)

    if ma_crosses:
        e = ma_crosses[-1]
        maybe_alert(
            "ma_cross",
            e["direction"],
            e["index"],
            f"{item.get('name') or item['full_code']} 均线交叉",
            f"MA{settings.ma_short}/MA{settings.ma_long} {e['direction']} @ {dates[e['index']]}",
        )

    if macd_crosses:
        e = macd_crosses[-1]
        maybe_alert(
            "macd_cross",
            e["direction"],
            e["index"],
            f"{item.get('name') or item['full_code']} MACD 交叉",
            f"DIF/DEA {e['direction']} @ {dates[e['index']]}",
        )

    if zz:
        last = zz[-1]
        direction = "bearish" if last["type"] == "peak" else "bullish"
        maybe_alert(
            "zigzag_pivot",
            direction,
            last["index"],
            f"{item.get('name') or item['full_code']} ZigZag 转折",
            f"{last['type']} @ {dates[last['index']]} price={last['price']}",
        )

    return {"state": latest, "alerts": new_alerts, "bars_preview": bars[-5:]}
