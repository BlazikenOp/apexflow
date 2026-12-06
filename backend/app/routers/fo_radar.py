from fastapi import APIRouter, HTTPException, Query

from app.models.fo_radar import (
    FOSymbolsResponse,
    IndicesPulseResponse,
    OIRadarResponse,
    RegimeFilterResponse,
    TopSetupsResponse,
)
from app.services.analytics import (
    get_fo_symbols,
    get_indices_pulse,
    get_oi_radar,
    get_regime_filtered_stocks,
    get_top_setups,
    is_valid_symbol,
)

router = APIRouter(prefix="/api/fo", tags=["fo-radar"])


@router.get("/symbols", response_model=FOSymbolsResponse)
async def list_fo_symbols() -> FOSymbolsResponse:
    """Return grouped index and active F&O stock symbols with regime tags."""
    return get_fo_symbols()


@router.get("/regime-filter", response_model=RegimeFilterResponse)
async def filter_by_regime(
    regime: str = Query(default="ALL", description="ALL, TRENDING, CHOPPY, or PINNING")
) -> RegimeFilterResponse:
    """Return F&O stocks filtered by market regime classification."""
    return get_regime_filtered_stocks(regime)


@router.get("/indices-pulse", response_model=IndicesPulseResponse)
async def list_indices_pulse() -> IndicesPulseResponse:
    """Return compact summary metrics for all 6 F&O indices."""
    return get_indices_pulse()


@router.get("/top-setups", response_model=TopSetupsResponse)
async def list_top_setups() -> TopSetupsResponse:
    """Return top 4 ranked F&O stock setups across the universe."""
    return get_top_setups()


@router.get("/oi-radar", response_model=OIRadarResponse)
async def fetch_oi_radar(
    symbol: str = Query(default="NIFTY", description="Index or F&O stock symbol"),
    expiry: str = Query(
        default="nearest",
        description="Expiry cycle: nearest, next, or YYYY-MM-DD",
    ),
) -> OIRadarResponse:
    """Return diverging OI walls, key levels, and regime score for symbol & expiry."""
    if not is_valid_symbol(symbol):
        raise HTTPException(
            status_code=404, detail=f"Unsupported F&O symbol: {symbol}"
        )
    return get_oi_radar(symbol=symbol, expiry=expiry)
