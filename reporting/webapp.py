#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Thin FastAPI layer over local storage/cache (no remote MCP)."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .cache import project_root
from .pipeline import run_local
from .storage.sqlite import Database

WEB_DIR = project_root() / "web"
DB_PATH = project_root() / "data" / "watchlist.db"


def create_app(db_path: Optional[Path] = None) -> FastAPI:
    app = FastAPI(title="Watchlist Observer", version="0.2.0")
    db = Database(db_path or DB_PATH)
    app.state.db = db

    @app.get("/api/v1/health")
    def health():
        items = db.list_watchlist()
        return {
            "ok": True,
            "source": "file",
            "watchlist_count": len(items),
        }

    @app.get("/api/v1/watchlist")
    def watchlist():
        return db.list_watchlist()

    @app.get("/api/v1/fundamentals/{symbol}/feed")
    def feed(symbol: str, limit: int = Query(80, ge=1, le=200)):
        return db.list_feeds(symbol, limit=limit)

    @app.get("/api/v1/fundamentals/feed/{feed_id}")
    def feed_detail(feed_id: str):
        item = db.get_feed(feed_id)
        if not item:
            raise HTTPException(404, "feed not found")
        return item

    @app.post("/api/v1/fundamentals/{symbol}/sync")
    def sync_feeds(symbol: str):
        # Re-run local pipeline (fixtures) — no remote calls
        result = run_local(db_path=db.path)
        return {"ok": True, "symbol": symbol, "result": result}

    @app.get("/api/v1/technical/{symbol}")
    def technical(symbol: str):
        state = db.get_technical_state(symbol)
        if not state:
            raise HTTPException(404, "technical state missing — run pipeline.py local")
        return state

    @app.post("/api/v1/technical/{symbol}/scan")
    def scan(symbol: str):
        result = run_local(db_path=db.path)
        state = db.get_technical_state(symbol)
        return {"ok": True, "result": result, "state": state}

    @app.get("/api/v1/alerts")
    def alerts(symbol: Optional[str] = None):
        return db.list_alerts(full_code=symbol)

    @app.get("/")
    def index():
        return FileResponse(WEB_DIR / "index.html")

    if (WEB_DIR / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=str(WEB_DIR / "assets")), name="assets")

    return app


def serve(host: str = "127.0.0.1", port: int = 8765) -> None:
    import uvicorn

    uvicorn.run(create_app(), host=host, port=port, log_level="info")
