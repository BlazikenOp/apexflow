from fastapi import APIRouter, Query

from app.models.smart_money import (
    DeliverySpikesResponse,
    FIIHistoryResponse,
    FOHeatmapResponse,
    ParticipantsResponse,
    SectorRRGResponse,
    SectorStocksResponse,
)
from app.services.analytics import (
    get_delivery_spikes_data,
    get_fii_history_data,
    get_fo_heatmap_data,
    get_participants_data,
    get_sector_rrg_data,
    get_sector_stocks_data,
)

router = APIRouter(prefix="/api/smart-money", tags=["smart-money"])


@router.get("/participants", response_model=ParticipantsResponse)
async def get_participants() -> ParticipantsResponse:
    """Return EOD derivatives positioning for FII/FPI, DII, PRO, and CLIENT."""
    return get_participants_data()


@router.get("/fii-history", response_model=FIIHistoryResponse)
async def get_fii_history(
    days: int = Query(default=20, ge=5, le=60, description="Number of trading sessions")
) -> FIIHistoryResponse:
    """Return chronological FII and Client net index futures alongside Nifty 50 close."""
    return get_fii_history_data(days=days)


@router.get("/fo-heatmap", response_model=FOHeatmapResponse)
async def get_fo_heatmap() -> FOHeatmapResponse:
    """Return all active NSE F&O stocks grouped by sector for the treemap heatmap."""
    return get_fo_heatmap_data()


@router.get("/delivery-spikes", response_model=DeliverySpikesResponse)
async def get_delivery_spikes() -> DeliverySpikesResponse:
    """Return NSE stocks exhibiting elevated delivery volume spikes."""
    return get_delivery_spikes_data()


@router.get("/sector-rrg", response_model=SectorRRGResponse)
async def get_sector_rrg() -> SectorRRGResponse:
    """Return 8 Nifty sectoral indices vs NIFTY 50 with 10-period RRG tails."""
    return get_sector_rrg_data()


@router.get("/sector-stocks", response_model=SectorStocksResponse)
async def get_sector_stocks(
    sector: str = Query(..., description="Sectoral index name e.g. NIFTY IT")
) -> SectorStocksResponse:
    """Return constituent stocks for a sectoral index from SQLite cash_delivery."""
    return get_sector_stocks_data(sector)
