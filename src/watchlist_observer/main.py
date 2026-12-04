from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

import uvicorn
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api.routes import router
from .comein.client import ComeInMCPClient
from .comein.fundamentals import resolve_symbol
from .config import ROOT, get_settings
from .db import Database
from .jobs.scan_technical import run_technical_scan
from .jobs.sync_fundamentals import run_fundamentals_sync

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("watchlist_observer")

WEB_DIR = ROOT / "web"


def seed_lenovo(db: Database, client: ComeInMCPClient) -> None:
    if db.list_watchlist():
        return
    resolved = resolve_symbol(client, "联想集团")
    db.add_watchlist(
        symbol=resolved["symbol"],
        market=resolved["market"],
        full_code=resolved["full_code"],
        name=resolved["name"],
        query="联想集团",
    )
    logger.info("Seeded watchlist with 联想集团 (%s)", resolved["full_code"])


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    db = Database(settings.db_path)
    client = ComeInMCPClient(settings.comein_mcp_url, settings.comein_mcp_key)
    app.state.settings = settings
    app.state.db = db
    app.state.comein = client

    try:
        client.initialize()
        seed_lenovo(db, client)
    except Exception:
        logger.exception("ComeIn init/seed failed — check COMEIN_MCP_KEY")

    scheduler = AsyncIOScheduler()

    async def fundamentals_job():
        await run_fundamentals_sync(client, db)

    async def technical_job():
        await run_technical_scan(client, db, settings)

    scheduler.add_job(
        fundamentals_job,
        "interval",
        seconds=settings.fundamentals_sync_interval,
        id="fundamentals",
        max_instances=1,
    )
    scheduler.add_job(
        technical_job,
        "interval",
        seconds=settings.technical_scan_interval,
        id="technical",
        max_instances=1,
    )
    scheduler.start()
    app.state.scheduler = scheduler

    # Kick off initial sync in background
    async def bootstrap():
        await asyncio.sleep(1)
        if not settings.comein_mcp_key:
            logger.warning("COMEIN_MCP_KEY missing; skip bootstrap sync")
            return
        await run_fundamentals_sync(client, db)
        await run_technical_scan(client, db, settings)

    task = asyncio.create_task(bootstrap())
    yield
    task.cancel()
    scheduler.shutdown(wait=False)


def create_app() -> FastAPI:
    app = FastAPI(title="Watchlist Observer", version="0.1.0", lifespan=lifespan)
    app.include_router(router)

    if WEB_DIR.exists():
        app.mount("/assets", StaticFiles(directory=WEB_DIR / "assets"), name="assets")

        @app.get("/")
        def index():
            return FileResponse(WEB_DIR / "index.html")

    return app


app = create_app()


def run() -> None:
    settings = get_settings()
    uvicorn.run(
        "watchlist_observer.main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
    )


if __name__ == "__main__":
    run()
