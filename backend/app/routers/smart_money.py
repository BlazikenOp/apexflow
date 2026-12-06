from fastapi import APIRouter, Query

from app.models.smart_money import (
    DeliverySpikesResponse,
    FIIHistoryResponse,
    FOHeatmapResponse,
    ParticipantsResponse,
    SectorRRGResponse,
    SectorStocksResponse,
)
from app.services.eod_cache import (
    cached_delivery_spikes,
    cached_fii_history,
    cached_fo_heatmap,
    cached_participants,
    cached_sector_rrg,
    cached_sector_stocks,
)

router = APIRouter(prefix="/api/smart-money", tags=["smart-money"])


@router.get("/participants", response_model=ParticipantsResponse)
def get_participants() -> ParticipantsResponse:
    """Return EOD derivatives positioning for FII/FPI, DII, PRO, and CLIENT."""
    return cached_participants()


@router.get("/fii-history", response_model=FIIHistoryResponse)
def get_fii_history(
    days: int = Query(default=20, ge=5, le=60, description="Number of trading sessions")
) -> FIIHistoryResponse:
    """Return chronological FII and Client net index futures alongside Nifty 50 close."""
    return cached_fii_history(days=days)


@router.get("/fo-heatmap", response_model=FOHeatmapResponse)
def get_fo_heatmap() -> FOHeatmapResponse:
    """Return all active NSE F&O stocks grouped by sector for the treemap heatmap."""
    return cached_fo_heatmap()


@router.get("/delivery-spikes", response_model=DeliverySpikesResponse)
def get_delivery_spikes() -> DeliverySpikesResponse:
    """Return NSE stocks exhibiting elevated delivery volume spikes."""
    return cached_delivery_spikes()


@router.get("/sector-rrg", response_model=SectorRRGResponse)
def get_sector_rrg() -> SectorRRGResponse:
    """Return 8 Nifty sectoral indices vs NIFTY 50 with 10-period RRG tails."""
    return cached_sector_rrg()


@router.get("/sector-stocks", response_model=SectorStocksResponse)
def get_sector_stocks(
    sector: str = Query(..., description="Sectoral index name e.g. NIFTY IT")
) -> SectorStocksResponse:
    """Return constituent stocks for a sectoral index from SQLite cash_delivery."""
    return cached_sector_stocks(sector)
