from fastapi import APIRouter

from app.models.health import HealthResponse
from app.services.analytics import get_health_status
from app.services.exchange_sync import get_last_sync_succeeded, is_sync_running

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def get_health() -> HealthResponse:
    """Return service health, active market date, and live/mock data mode."""
    status = get_health_status()
    return status


@router.get("/sync/status")
async def get_sync_status() -> dict[str, object]:
    """Return whether a background sync is currently active plus latest metadata."""
    health = get_health_status()
    return {
        "syncing": is_sync_running(),
        "last_sync_ok": get_last_sync_succeeded(),
        "market_date": health.market_date,
        "data_mode": health.data_mode,
    }
