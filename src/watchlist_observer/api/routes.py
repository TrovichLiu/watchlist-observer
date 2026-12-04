from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..comein.fundamentals import resolve_symbol
from ..events import bus
from ..jobs.scan_technical import run_technical_scan
from ..jobs.sync_fundamentals import run_fundamentals_sync

router = APIRouter(prefix="/api/v1")


class WatchlistCreate(BaseModel):
    query: str = Field(..., description="股票名称或代码，如 联想集团 / hk00992")
    symbol: str | None = None
    market: str | None = None
    name: str | None = None


@router.get("/health")
def health(request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    comein_ok = False
    error = None
    try:
        request.app.state.comein.ping()
        comein_ok = True
    except Exception as exc:  # noqa: BLE001
        error = str(exc)
    return {
        "ok": True,
        "comein": comein_ok,
        "comein_error": error,
        "watchlist_count": len(request.app.state.db.list_watchlist()),
        "has_key": bool(settings.comein_mcp_key),
    }


@router.get("/watchlist")
def list_watchlist(request: Request) -> list[dict[str, Any]]:
    return request.app.state.db.list_watchlist()


@router.post("/watchlist")
def add_watchlist(body: WatchlistCreate, request: Request) -> dict[str, Any]:
    client = request.app.state.comein
    db = request.app.state.db
    try:
        resolved = resolve_symbol(client, body.query)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    item = db.add_watchlist(
        symbol=body.symbol or resolved["symbol"],
        market=body.market or resolved["market"],
        full_code=resolved["full_code"],
        name=body.name or resolved["name"],
        query=body.query,
    )
    return item


@router.delete("/watchlist/{item_id}")
def delete_watchlist(item_id: int, request: Request) -> dict[str, Any]:
    ok = request.app.state.db.delete_watchlist(item_id)
    if not ok:
        raise HTTPException(status_code=404, detail="not found")
    return {"deleted": True, "id": item_id}


def _resolve_full_code(request: Request, symbol: str) -> str:
    db = request.app.state.db
    if db.get_watchlist_item(symbol):
        return symbol
    # allow bare code match
    for item in db.list_watchlist():
        if item["symbol"] == symbol or item["full_code"] == symbol or item["name"] == symbol:
            return item["full_code"]
    raise HTTPException(status_code=404, detail=f"symbol not in watchlist: {symbol}")


@router.get("/fundamentals/{symbol}")
def get_fundamentals(symbol: str, request: Request) -> dict[str, Any]:
    full_code = _resolve_full_code(request, symbol)
    snap = request.app.state.db.get_fundamental_snapshot(full_code)
    if not snap:
        raise HTTPException(status_code=404, detail="no snapshot yet; call sync")
    return snap


@router.get("/fundamentals/{symbol}/feed")
def get_feed(symbol: str, request: Request, limit: int = Query(50, ge=1, le=200)) -> list[dict[str, Any]]:
    full_code = _resolve_full_code(request, symbol)
    return request.app.state.db.list_feed(full_code, limit=limit)


@router.post("/fundamentals/{symbol}/sync")
async def sync_fundamentals(symbol: str, request: Request) -> dict[str, Any]:
    full_code = _resolve_full_code(request, symbol)
    results = await run_fundamentals_sync(
        request.app.state.comein, request.app.state.db, full_code=full_code
    )
    return {"results": results}


@router.get("/fundamentals/stream")
async def fundamentals_stream(request: Request) -> StreamingResponse:
    return _sse_stream(request, "fundamentals")


@router.get("/technical/{symbol}")
def get_technical(symbol: str, request: Request) -> dict[str, Any]:
    full_code = _resolve_full_code(request, symbol)
    state = request.app.state.db.get_technical_state(full_code)
    if not state:
        raise HTTPException(status_code=404, detail="no technical state yet; call scan")
    return state


@router.post("/technical/{symbol}/scan")
async def scan_technical(symbol: str, request: Request) -> dict[str, Any]:
    full_code = _resolve_full_code(request, symbol)
    results = await run_technical_scan(
        request.app.state.comein,
        request.app.state.db,
        request.app.state.settings,
        full_code=full_code,
    )
    return {"results": results}


@router.get("/alerts")
def list_alerts(
    request: Request,
    symbol: str | None = None,
    unacked_only: bool = False,
    limit: int = Query(100, ge=1, le=500),
) -> list[dict[str, Any]]:
    full_code = None
    if symbol:
        full_code = _resolve_full_code(request, symbol)
    return request.app.state.db.list_alerts(
        full_code=full_code, unacked_only=unacked_only, limit=limit
    )


@router.post("/alerts/{alert_id}/ack")
def ack_alert(alert_id: int, request: Request) -> dict[str, Any]:
    ok = request.app.state.db.ack_alert(alert_id)
    if not ok:
        raise HTTPException(status_code=404, detail="alert not found")
    return {"acked": True, "id": alert_id}


@router.get("/alerts/stream")
async def alerts_stream(request: Request) -> StreamingResponse:
    return _sse_stream(request, "alerts")


def _sse_stream(request: Request, channel: str) -> StreamingResponse:
    async def gen():
        q = bus.subscribe(channel)
        try:
            yield f"data: {json.dumps({'type': 'hello', 'channel': channel}, ensure_ascii=False)}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(q.get(), timeout=20)
                    yield f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            bus.unsubscribe(channel, q)

    return StreamingResponse(gen(), media_type="text/event-stream")
