import logging
import os
from contextlib import asynccontextmanager
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.db.database import init_db, pull_release_db_if_needed
from app.routers import fo_radar, health, intraday, smart_money, stocks, sync
from app.services.analytics import get_expected_latest_eod_date
from app.services.eod_cache import trigger_eod_cache_warmup
from app.services.exchange_sync import (
    has_market_data,
    scheduled_sync_job,
    trigger_initial_sync_if_needed,
)

load_dotenv()

logger = logging.getLogger(__name__)


def _parse_allowed_origins(raw: str, frontend_url: str = "") -> list[str]:
    """Parse comma-separated CORS origins plus optional FRONTEND_URL."""
    origins: list[str] = []
    for origin in raw.split(","):
        cleaned = origin.strip().rstrip("/")
        if cleaned and cleaned not in origins:
            origins.append(cleaned)
    extra = frontend_url.strip().rstrip("/")
    if extra and extra not in origins:
        origins.append(extra)
    return origins


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite, pull latest release snapshot if stale before cache warmup, and start scheduler."""
    init_db()
    expected_eod = get_expected_latest_eod_date().isoformat()
    pull_release_db_if_needed(expected_market_date=expected_eod, timeout_sec=10.0)
    if has_market_data():
        trigger_eod_cache_warmup()
    else:
        trigger_initial_sync_if_needed()

    ist_tz = ZoneInfo("Asia/Kolkata")
    scheduler = BackgroundScheduler(timezone=ist_tz)
    scheduler.add_job(
        scheduled_sync_job,
        trigger=CronTrigger(
            day_of_week="mon-fri",
            hour=19,
            minute=0,
            timezone=ist_tz,
        ),
        id="nse_bse_eod_sync",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.start()
    logger.info("APScheduler started (weekdays 19:00 IST EOD sync)")
    try:
        yield
    finally:
        scheduler.shutdown(wait=False)


allowed_origins = _parse_allowed_origins(
    os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"),
    os.getenv("FRONTEND_URL", ""),
)
allowed_origin_regex = os.getenv(
    "ALLOWED_ORIGIN_REGEX", r"https://.*\.vercel\.app"
).strip() or None

app = FastAPI(
    title="ApexFlow API",
    version="0.2.0",
    description="Institutional-grade Indian equities & derivatives analytics API",
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=5)
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=allowed_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_api_no_cache_headers(request: Request, call_next):
    """Prevent stale proxy/browser caching on dynamic market data API routes."""
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return response

app.include_router(health.router)
app.include_router(smart_money.router)
app.include_router(fo_radar.router)
app.include_router(intraday.router)
app.include_router(stocks.router)
app.include_router(sync.router)
