#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Local pipeline: fixtures → indicators → feeds → cache → optional web."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional, Sequence

from .brief import build_brief_markdown
from .cache import cache_path, fixtures_dir, project_root, write_json
from .indicators import analyze_bars
from .models import Alert, FeedItem, Stock
from .sources.file_feeds import FileFeedSource
from .sources.file_quotes import FileQuoteSource
from .storage.sqlite import Database, utcnow


def load_stocks(path: Optional[Path] = None) -> List[Stock]:
    p = path or (fixtures_dir() / "stocks.json")
    raw = json.loads(p.read_text(encoding="utf-8"))
    stocks: List[Stock] = []
    for row in raw:
        stocks.append(
            Stock(
                code=str(row["code"]),
                suffix=str(row["suffix"]),
                name=str(row["name"]),
                status=str(row.get("status") or "watch"),
                sector=str(row.get("sector") or ""),
                sector_name=str(row.get("sector_name") or ""),
                index=str(row.get("index") or ""),
                index_name=str(row.get("index_name") or ""),
            )
        )
    return stocks


def _cooldown_ok(db: Database, key: str, cooldown_days: int) -> bool:
    last = db.get_cooldown(key)
    if not last:
        return True
    try:
        last_dt = datetime.fromisoformat(last.replace("Z", "+00:00"))
    except ValueError:
        return True
    return datetime.now(timezone.utc) - last_dt >= timedelta(days=cooldown_days)


def _emit_alerts(
    db: Database,
    stock: Stock,
    analysis: dict,
    *,
    cooldown_days: int = 3,
) -> List[Alert]:
    dates = analysis.get("_dates") or []
    new_alerts: List[Alert] = []

    def maybe(signal_type: str, direction: str, index: int, title: str, detail: str) -> None:
        if index < 0 or index >= len(dates):
            return
        if index < len(dates) - 3:
            return
        bar_date = dates[index]
        cd_key = f"{stock.full_code}:{signal_type}:{direction}"
        if not _cooldown_ok(db, cd_key, cooldown_days):
            return
        row = db.insert_alert(
            {
                "full_code": stock.full_code,
                "signal_type": signal_type,
                "direction": direction,
                "title": title,
                "detail": detail,
                "bar_date": bar_date,
            }
        )
        if row:
            db.set_cooldown(cd_key, utcnow())
            new_alerts.append(
                Alert(
                    id=row.get("id"),
                    full_code=row["full_code"],
                    signal_type=row["signal_type"],
                    direction=row["direction"],
                    title=row["title"],
                    detail=row["detail"],
                    bar_date=row.get("bar_date") or "",
                    created_at=row.get("created_at") or "",
                )
            )

    ma_crosses = analysis.get("_ma_crosses") or []
    macd_crosses = analysis.get("_macd_crosses") or []
    zz = analysis.get("_zigzag") or []
    short_p = analysis.get("ma_short_period", 5)
    long_p = analysis.get("ma_long_period", 20)

    if ma_crosses:
        e = ma_crosses[-1]
        maybe(
            "ma_cross",
            e["direction"],
            e["index"],
            f"{stock.name} 均线交叉",
            f"MA{short_p}/MA{long_p} {e['direction']} @ {dates[e['index']]}",
        )
    if macd_crosses:
        e = macd_crosses[-1]
        maybe(
            "macd_cross",
            e["direction"],
            e["index"],
            f"{stock.name} MACD 交叉",
            f"DIF/DEA {e['direction']} @ {dates[e['index']]}",
        )
    if zz:
        last = zz[-1]
        direction = "bearish" if last["type"] == "peak" else "bullish"
        maybe(
            "zigzag_pivot",
            direction,
            last["index"],
            f"{stock.name} ZigZag 转折",
            f"{last['type']} @ {dates[last['index']]} price={last['price']}",
        )
    return new_alerts


def run_local(
    *,
    stocks_path: Optional[Path] = None,
    db_path: Optional[Path] = None,
    ma_short: int = 5,
    ma_long: int = 20,
) -> dict:
    root = project_root()
    day = date.today().isoformat()
    stocks = load_stocks(stocks_path)
    quotes = FileQuoteSource()
    feeds = FileFeedSource()
    db = Database(db_path or (root / "data" / "watchlist.db"))

    all_digest: List[FeedItem] = []
    all_tracking: List[FeedItem] = []
    all_alerts: List[Alert] = []

    for stock in stocks:
        db.upsert_watchlist_item(
            {
                "symbol": stock.code,
                "market": stock.suffix.lower(),
                "full_code": stock.full_code,
                "name": stock.name,
                "query": stock.name,
            }
        )

        bars = quotes.load_bars(stock)
        analysis = analyze_bars(bars, ma_short=ma_short, ma_long=ma_long)
        public = {k: v for k, v in analysis.items() if not k.startswith("_")}
        public["full_code"] = stock.full_code
        public["name"] = stock.name
        public["freq"] = "day"
        db.upsert_technical_state(stock.full_code, public)
        write_json(("technical", day, f"{stock.ticker}.json"), public)

        digest, tracking = feeds.load_feeds(stock)
        all_digest.extend(digest)
        all_tracking.extend(tracking)
        feed_payload = {
            "code": stock.code,
            "name": stock.name,
            "date": day,
            "digest": [x.to_dict() for x in digest],
            "tracking": [x.to_dict() for x in tracking],
        }
        write_json(("feeds", day, f"{stock.ticker}.json"), feed_payload)
        db.replace_feeds(
            stock.full_code,
            [x.to_dict() for x in digest] + [x.to_dict() for x in tracking],
        )

        alerts = _emit_alerts(db, stock, analysis)
        all_alerts.extend(alerts)

    brief = build_brief_markdown(
        stocks, all_digest, all_tracking, all_alerts, as_of=day
    )
    brief_path = cache_path("briefs", f"brief_{day}.md")
    brief_path.write_text(brief, encoding="utf-8")
    write_json(
        ("briefs", f"brief_{day}.json"),
        {
            "as_of": day,
            "stocks": [s.ticker for s in stocks],
            "digest_count": len(all_digest),
            "tracking_count": len(all_tracking),
            "alert_count": len(all_alerts),
        },
    )

    return {
        "day": day,
        "stocks": len(stocks),
        "digest": len(all_digest),
        "tracking": len(all_tracking),
        "alerts": len(all_alerts),
        "brief": str(brief_path),
        "db": str(db.path),
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Watchlist Observer local pipeline")
    parser.add_argument(
        "mode",
        nargs="?",
        default="local",
        choices=["local"],
        help="Run mode (only local/fixtures shipped in OSS)",
    )
    parser.add_argument("--web", action="store_true", help="Start web UI after pipeline")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--stocks", type=Path, default=None)
    args = parser.parse_args(list(argv) if argv is not None else None)

    result = run_local(stocks_path=args.stocks)
    print(
        f"[local] stocks={result['stocks']} digest={result['digest']} "
        f"tracking={result['tracking']} alerts={result['alerts']}"
    )
    print(f"[local] brief: {result['brief']}")

    if args.web:
        from .webapp import serve

        print(f"[local] web http://{args.host}:{args.port}")
        serve(host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
