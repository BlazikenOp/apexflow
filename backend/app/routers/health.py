from fastapi import APIRouter

from app.models.health import HealthResponse
from app.services.analytics import get_health_status
from app.services.exchange_sync import (
    get_last_sync_error,
    get_last_sync_succeeded,
    get_last_sync_summary,
    is_sync_running,
)

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def get_health() -> HealthResponse:
    """Return service health, active market date, and live/mock data mode."""
    status = get_health_status()
    return status


@router.get("/sync/status")
async def get_sync_status() -> dict[str, object]:
    """Return whether a background sync is currently active plus structured status metadata."""
    health = get_health_status()
    summary = get_last_sync_summary() or {}
    return {
        "syncing": is_sync_running(),
        "last_sync_ok": get_last_sync_succeeded()
        if get_last_sync_succeeded() is not None
        else health.last_sync_ok,
        "market_date": health.market_date,
        "data_mode": health.data_mode,
        "eod_status": health.eod_status,
        "sessions_behind": health.sessions_behind,
        "synced_date": summary.get("synced_date") or health.market_date,
        "previous_date": summary.get("previous_date"),
        "sources_succeeded": summary.get("sources_succeeded", []),
        "sources_failed": summary.get("sources_failed", []),
        "error_summary": summary.get("error_summary")
        or get_last_sync_error()
        or health.last_sync_error,
        "last_sync_attempt_ist": summary.get("last_sync_attempt_ist")
        or health.last_sync_attempt_ist,
    }
