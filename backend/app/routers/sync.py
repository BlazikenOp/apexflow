from fastapi import APIRouter, BackgroundTasks
from pydantic import BaseModel

from app.services.exchange_sync import run_reserved_sync, try_reserve_sync_slot

router = APIRouter(prefix="/api", tags=["sync"])


class SyncTriggerResponse(BaseModel):
    """Response payload when triggering a manual exchange data sync."""

    status: str
    message: str
    retry_after_sec: int = 0


@router.post("/sync", response_model=SyncTriggerResponse)
async def trigger_sync(background_tasks: BackgroundTasks) -> SyncTriggerResponse:
    """Trigger NSE/BSE EOD data ingestion in the background with lock and cooldown."""
    reserved, status, message, retry_after_sec = try_reserve_sync_slot(
        respect_cooldown=True
    )
    if not reserved:
        return SyncTriggerResponse(
            status=status,
            message=message,
            retry_after_sec=retry_after_sec,
        )

    background_tasks.add_task(run_reserved_sync)
    return SyncTriggerResponse(
        status=status,
        message=message,
        retry_after_sec=retry_after_sec,
    )
