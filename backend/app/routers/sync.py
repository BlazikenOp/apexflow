import hmac
import json
import os
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.db.database import (
    atomic_swap_database_from_bytes,
    get_local_latest_market_date,
    init_db,
    pull_release_db_if_needed,
)
from app.services.eod_cache import invalidate_all_caches, warm_eod_cache
from app.services.exchange_sync import (
    get_last_sync_error,
    get_last_sync_summary,
    run_reserved_sync,
    try_reserve_sync_slot,
)

router = APIRouter(prefix="/api", tags=["sync"])


class SyncTriggerResponse(BaseModel):
    """Response payload when triggering a manual exchange data sync."""

    status: str
    message: str
    retry_after_sec: int = 0
    synced_date: str | None = None
    previous_date: str | None = None
    sources_succeeded: list[str] = Field(default_factory=list)
    sources_failed: list[str] = Field(default_factory=list)
    error_summary: str | None = None


class ReloadResponse(BaseModel):
    """Response payload when reloading EOD DB and invalidating all server caches."""

    status: str
    previous_date: str | None = None
    market_date: str | None = None
    swapped_db: bool = False
    caches_cleared: dict[str, int] = Field(default_factory=dict)
    endpoints_warmed: int = 0


def _verify_reload_token(authorization: str | None, x_sync_token: str | None) -> None:
    expected = os.getenv("SYNC_RELOAD_TOKEN", "").strip()
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="SYNC_RELOAD_TOKEN is not configured on the server.",
        )

    provided = ""
    if authorization and authorization.lower().startswith("bearer "):
        provided = authorization[7:].strip()
    elif x_sync_token:
        provided = x_sync_token.strip()

    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing reload token.")


@router.post("/sync", response_model=SyncTriggerResponse)
async def trigger_sync(background_tasks: BackgroundTasks) -> SyncTriggerResponse:
    """Trigger NSE/BSE EOD data ingestion in the background with lock and cooldown."""
    prev_date = get_last_sync_summary() or {}
    current_db_date = get_local_latest_market_date()
    reserved, status, message, retry_after_sec = try_reserve_sync_slot(
        respect_cooldown=True
    )
    if not reserved:
        return SyncTriggerResponse(
            status=status,
            message=message,
            retry_after_sec=retry_after_sec,
            synced_date=prev_date.get("synced_date") or current_db_date,
            previous_date=prev_date.get("previous_date") or current_db_date,
            sources_succeeded=list(prev_date.get("sources_succeeded") or []),
            sources_failed=list(prev_date.get("sources_failed") or []),
            error_summary=prev_date.get("error_summary") or get_last_sync_error(),
        )

    background_tasks.add_task(run_reserved_sync)
    return SyncTriggerResponse(
        status=status,
        message=message,
        retry_after_sec=retry_after_sec,
        synced_date=None,
        previous_date=current_db_date,
        sources_succeeded=[],
        sources_failed=[],
        error_summary=None,
    )


@router.post("/sync/reload", response_model=ReloadResponse)
async def reload_eod_store(
    request: Request,
    pull_release: bool = Query(
        default=False,
        description="When true and no binary payload is sent, pull snapshot from APEXFLOW_DB_URL.",
    ),
    authorization: str | None = Header(default=None),
    x_sync_token: str | None = Header(default=None),
) -> ReloadResponse:
    """Atomically swap uploaded/remote SQLite snapshot, clear all caches, and re-warm EOD cache."""
    _verify_reload_token(authorization, x_sync_token)

    previous_date = get_local_latest_market_date()
    swapped = False
    raw_body = await request.body()
    content_type = (request.headers.get("content-type") or "").lower()

    if raw_body and (
        raw_body[:2] == b"\x1f\x8b"
        or raw_body.startswith(b"SQLite format 3\x00")
        or "octet-stream" in content_type
        or "gzip" in content_type
    ):
        try:
            atomic_swap_database_from_bytes(raw_body)
            swapped = True
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid DB snapshot: {exc}") from exc
    elif raw_body and "json" in content_type:
        try:
            payload: dict[str, Any] = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON payload: {exc}") from exc
        if payload.get("pull_release") or payload.get("db_url"):
            info = pull_release_db_if_needed(
                db_url=str(payload.get("db_url") or "") or None,
                timeout_sec=30.0,
                force=True,
            )
            swapped = info is not None
    elif pull_release:
        info = pull_release_db_if_needed(timeout_sec=30.0, force=True)
        swapped = info is not None

    if not swapped:
        init_db()

    cleared = invalidate_all_caches()
    warmed = warm_eod_cache()
    market_date = get_local_latest_market_date()

    return ReloadResponse(
        status="ok",
        previous_date=previous_date,
        market_date=market_date,
        swapped_db=swapped,
        caches_cleared=cleared,
        endpoints_warmed=warmed,
    )
