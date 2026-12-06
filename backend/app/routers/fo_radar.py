from fastapi import APIRouter, HTTPException, Query

from app.models.fo_radar import (
    FOSymbolsResponse,
    IndicesPulseResponse,
    OIRadarResponse,
    RegimeFilterResponse,
    TopSetupsResponse,
)
from app.services.analytics import is_valid_symbol
from app.services.eod_cache import (
    cached_fo_symbols,
    cached_indices_pulse,
    cached_oi_radar,
    cached_regime_filter,
    cached_top_setups,
)

router = APIRouter(prefix="/api/fo", tags=["fo-radar"])


@router.get("/symbols", response_model=FOSymbolsResponse)
def list_fo_symbols() -> FOSymbolsResponse:
    """Return grouped index and active F&O stock symbols with regime tags."""
    return cached_fo_symbols()


@router.get("/regime-filter", response_model=RegimeFilterResponse)
def filter_by_regime(
    regime: str = Query(default="ALL", description="ALL, TRENDING, CHOPPY, or PINNING")
) -> RegimeFilterResponse:
    """Return F&O stocks filtered by market regime classification."""
    return cached_regime_filter(regime)


@router.get("/indices-pulse", response_model=IndicesPulseResponse)
def list_indices_pulse() -> IndicesPulseResponse:
    """Return compact summary metrics for all 6 F&O indices."""
    return cached_indices_pulse()


@router.get("/top-setups", response_model=TopSetupsResponse)
def list_top_setups() -> TopSetupsResponse:
    """Return top 4 ranked F&O stock setups across the universe."""
    return cached_top_setups()


@router.get("/oi-radar", response_model=OIRadarResponse)
def fetch_oi_radar(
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
    return cached_oi_radar(symbol=symbol, expiry=expiry)
