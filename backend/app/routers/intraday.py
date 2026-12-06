from fastapi import APIRouter, Query

from app.models.intraday import IntradayPulseResponse
from app.services.intraday import get_intraday_pulse

router = APIRouter(prefix="/api/intraday", tags=["intraday"])


@router.get("/pulse", response_model=IntradayPulseResponse)
async def get_pulse(
    force_refresh: bool = Query(
        default=False,
        description="Force bypass 3-minute cache (rate-limited to 30-second cooldown)",
    )
) -> IntradayPulseResponse:
    """Return cached or freshly fetched intraday market pulse fused with settled EOD F&O levels."""
    return await get_intraday_pulse(force_refresh=force_refresh)
