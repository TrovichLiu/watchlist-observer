from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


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

                CREATE TABLE IF NOT EXISTS fundamental_snapshots (
                    full_code TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    changed_fields_json TEXT NOT NULL DEFAULT '[]',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS fundamental_feed (
                    id TEXT PRIMARY KEY,
                    full_code TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    title TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    published_at TEXT,
                    source TEXT NOT NULL DEFAULT 'comein',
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

    # --- watchlist ---
    def list_watchlist(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM watchlist ORDER BY id ASC"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_watchlist_item(self, full_code: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM watchlist WHERE full_code = ?", (full_code,)
            ).fetchone()
        return dict(row) if row else None

    def add_watchlist(
        self,
        *,
        symbol: str,
        market: str,
        full_code: str,
        name: str,
        query: str,
    ) -> dict[str, Any]:
        now = utcnow()
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT * FROM watchlist WHERE full_code = ?", (full_code,)
            ).fetchone()
            if existing:
                return dict(existing)
            cur = conn.execute(
                """
                INSERT INTO watchlist (symbol, market, full_code, name, query, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (symbol, market, full_code, name, query, now),
            )
            row = conn.execute(
                "SELECT * FROM watchlist WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
        return dict(row)

    def delete_watchlist(self, item_id: int) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM watchlist WHERE id = ?", (item_id,))
            return cur.rowcount > 0

    # --- fundamentals ---
    def upsert_fundamental_snapshot(
        self, full_code: str, payload: dict[str, Any], changed_fields: list[str]
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO fundamental_snapshots (full_code, payload_json, changed_fields_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(full_code) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    changed_fields_json = excluded.changed_fields_json,
                    updated_at = excluded.updated_at
                """,
                (full_code, json.dumps(payload, ensure_ascii=False), json.dumps(changed_fields), utcnow()),
            )

    def get_fundamental_snapshot(self, full_code: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM fundamental_snapshots WHERE full_code = ?", (full_code,)
            ).fetchone()
        if not row:
            return None
        return {
            "full_code": row["full_code"],
            "payload": json.loads(row["payload_json"]),
            "changed_fields": json.loads(row["changed_fields_json"]),
            "updated_at": row["updated_at"],
        }

    def upsert_feed_item(self, item: dict[str, Any]) -> bool:
        """Insert feed item if new. Returns True if inserted."""
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT id FROM fundamental_feed WHERE id = ?", (item["id"],)
            ).fetchone()
            if existing:
                return False
            conn.execute(
                """
                INSERT INTO fundamental_feed
                (id, full_code, kind, title, summary, published_at, source, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item["id"],
                    item["full_code"],
                    item["kind"],
                    item["title"],
                    item["summary"],
                    item.get("published_at"),
                    item.get("source", "comein"),
                    json.dumps(item.get("payload", {}), ensure_ascii=False),
                    utcnow(),
                ),
            )
            return True

    def list_feed(self, full_code: str, limit: int = 50) -> list[dict[str, Any]]:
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
            out.append(
                {
                    "id": r["id"],
                    "full_code": r["full_code"],
                    "kind": r["kind"],
                    "title": r["title"],
                    "summary": r["summary"],
                    "published_at": r["published_at"],
                    "source": r["source"],
                    "payload": json.loads(r["payload_json"]),
                    "created_at": r["created_at"],
                }
            )
        return out

    # --- technical ---
    def upsert_technical_state(self, full_code: str, payload: dict[str, Any]) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO technical_state (full_code, payload_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(full_code) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                (full_code, json.dumps(payload, ensure_ascii=False), utcnow()),
            )

    def get_technical_state(self, full_code: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM technical_state WHERE full_code = ?", (full_code,)
            ).fetchone()
        if not row:
            return None
        return {
            "full_code": row["full_code"],
            "payload": json.loads(row["payload_json"]),
            "updated_at": row["updated_at"],
        }

    def insert_alert(self, alert: dict[str, Any]) -> dict[str, Any] | None:
        with self.connect() as conn:
            try:
                cur = conn.execute(
                    """
                    INSERT INTO alerts
                    (full_code, signal_type, direction, title, detail, bar_date, acked, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, 0, ?)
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

    def list_alerts(
        self, full_code: str | None = None, unacked_only: bool = False, limit: int = 100
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM alerts WHERE 1=1"
        params: list[Any] = []
        if full_code:
            sql += " AND full_code = ?"
            params.append(full_code)
        if unacked_only:
            sql += " AND acked = 0"
        sql += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)
        with self.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def ack_alert(self, alert_id: int) -> bool:
        with self.connect() as conn:
            cur = conn.execute(
                "UPDATE alerts SET acked = 1 WHERE id = ?", (alert_id,)
            )
            return cur.rowcount > 0

    def get_cooldown(self, key: str) -> str | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT last_fired_at FROM alert_cooldown WHERE key = ?", (key,)
            ).fetchone()
        return row["last_fired_at"] if row else None

    def set_cooldown(self, key: str, fired_at: str) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO alert_cooldown (key, last_fired_at)
                VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET last_fired_at = excluded.last_fired_at
                """,
                (key, fired_at),
            )
