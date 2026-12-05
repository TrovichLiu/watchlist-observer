#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SQLite storage for watchlist, feeds, technical state, alerts."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, List, Optional


def utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS watchlist (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    market TEXT NOT NULL,
                    full_code TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    query TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS fundamental_feed (
                    id TEXT PRIMARY KEY,
                    full_code TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    title TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    published_at TEXT,
                    source TEXT NOT NULL DEFAULT 'file',
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS technical_state (
                    full_code TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    full_code TEXT NOT NULL,
                    signal_type TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    title TEXT NOT NULL,
                    detail TEXT NOT NULL,
                    bar_date TEXT,
                    acked INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    UNIQUE(full_code, signal_type, direction, bar_date)
                );

                CREATE TABLE IF NOT EXISTS alert_cooldown (
                    key TEXT PRIMARY KEY,
                    last_fired_at TEXT NOT NULL
                );
                """
            )

    def list_watchlist(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM watchlist ORDER BY id ASC").fetchall()
        return [dict(r) for r in rows]

    def upsert_watchlist_item(self, item: dict[str, Any]) -> None:
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT id FROM watchlist WHERE full_code = ?",
                (item["full_code"],),
            ).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE watchlist
                    SET symbol=?, market=?, name=?, query=?
                    WHERE full_code=?
                    """,
                    (
                        item["symbol"],
                        item["market"],
                        item["name"],
                        item.get("query") or item["name"],
                        item["full_code"],
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO watchlist (symbol, market, full_code, name, query, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["symbol"],
                        item["market"],
                        item["full_code"],
                        item["name"],
                        item.get("query") or item["name"],
                        utcnow(),
                    ),
                )

    def replace_feeds(self, full_code: str, items: List[dict[str, Any]]) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM fundamental_feed WHERE full_code = ?", (full_code,))
            for item in items:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO fundamental_feed
                    (id, full_code, kind, title, summary, published_at, source, payload_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["id"],
                        full_code,
                        item["kind"],
                        item["title"],
                        item.get("summary") or "",
                        item.get("published_at"),
                        item.get("source") or "file",
                        json.dumps(item, ensure_ascii=False),
                        utcnow(),
                    ),
                )

    def list_feeds(self, full_code: str, limit: int = 80) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM fundamental_feed
                WHERE full_code = ?
                ORDER BY COALESCE(published_at, created_at) DESC
                LIMIT ?
                """,
                (full_code, limit),
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            payload = json.loads(d.pop("payload_json"))
            d["payload"] = payload
            d["channel"] = payload.get("channel")
            out.append(d)
        return out

    def get_feed(self, feed_id: str) -> Optional[dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM fundamental_feed WHERE id = ?", (feed_id,)
            ).fetchone()
        if not row:
            return None
        d = dict(row)
        payload = json.loads(d.pop("payload_json"))
        d["payload"] = payload
        d["channel"] = payload.get("channel")
        return d

    def upsert_technical_state(self, full_code: str, payload: dict[str, Any]) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO technical_state (full_code, payload_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(full_code) DO UPDATE SET
                  payload_json=excluded.payload_json,
                  updated_at=excluded.updated_at
                """,
                (full_code, json.dumps(payload, ensure_ascii=False), utcnow()),
            )

    def get_technical_state(self, full_code: str) -> Optional[dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM technical_state WHERE full_code = ?", (full_code,)
            ).fetchone()
        if not row:
            return None
        return {
            "full_code": row["full_code"],
            "updated_at": row["updated_at"],
            "payload": json.loads(row["payload_json"]),
        }

    def insert_alert(self, alert: dict[str, Any]) -> Optional[dict[str, Any]]:
        with self.connect() as conn:
            try:
                cur = conn.execute(
                    """
                    INSERT INTO alerts
                    (full_code, signal_type, direction, title, detail, bar_date, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        alert["full_code"],
                        alert["signal_type"],
                        alert["direction"],
                        alert["title"],
                        alert["detail"],
                        alert.get("bar_date"),
                        utcnow(),
                    ),
                )
            except sqlite3.IntegrityError:
                return None
            row = conn.execute(
                "SELECT * FROM alerts WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
        return dict(row) if row else None

    def list_alerts(self, full_code: Optional[str] = None, limit: int = 50) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if full_code:
                rows = conn.execute(
                    """
                    SELECT * FROM alerts WHERE full_code = ?
                    ORDER BY id DESC LIMIT ?
                    """,
                    (full_code, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM alerts ORDER BY id DESC LIMIT ?", (limit,)
                ).fetchall()
        return [dict(r) for r in rows]

    def get_cooldown(self, key: str) -> Optional[str]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT last_fired_at FROM alert_cooldown WHERE key = ?", (key,)
            ).fetchone()
        return row["last_fired_at"] if row else None

    def set_cooldown(self, key: str, fired_at: str) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO alert_cooldown (key, last_fired_at) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET last_fired_at=excluded.last_fired_at
                """,
                (key, fired_at),
            )
