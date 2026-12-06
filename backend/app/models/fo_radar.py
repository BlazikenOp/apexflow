from typing import Literal
from pydantic import BaseModel


class IndexSymbolItem(BaseModel):
    """Index derivatives symbol with exchange metadata."""

    symbol: str
    exchange: Literal["NSE", "BSE"]


class StockRegimeItem(BaseModel):
    """Compact regime classification for an F&O stock."""

    symbol: str
    regime_label: Literal["TRENDING", "CHOPPY", "PINNING"]
    regime_score: int
    spot_chg_pct: float


class FOSymbolsResponse(BaseModel):
    """Available F&O symbols grouped by indices and stocks with regime tags."""

    indices: list[IndexSymbolItem]
    stocks: list[str]
    stock_regimes: list[StockRegimeItem] = []


class RegimeFilterResponse(BaseModel):
    """Filtered F&O stocks by regime classification."""

    market_date: str
    regime: str
    total_count: int
    stocks: list[StockRegimeItem]


class StrikeWallLevel(BaseModel):
    """Strike price, total OI, 1D change, and % distance from spot."""

    strike: float
    oi: int
    oi_chg: int
    dist_pct: float


class KeyLevels(BaseModel):
    """Key derivatives levels derived from the option chain."""

    call_wall: StrikeWallLevel
    put_wall: StrikeWallLevel
    max_pain: float
    max_pain_dist_pct: float
    upside_pts: float = 0.0
    downside_pts: float = 0.0
    long_rr: float | None = None
    short_rr: float | None = None
    pcr_oi: float
    pcr_chg_oi: float
    pcr_meaning: str = "Neutral (Balanced)"
    pcr_chg_meaning: str = "Neutral (Balanced)"
    total_call_oi: int = 0
    total_put_oi: int = 0
    total_call_oi_chg: int = 0
    total_put_oi_chg: int = 0


class RegimeFactor(BaseModel):
    """Single factor contributing to the market regime score."""

    label: str
    value: str
    bias: Literal["bullish", "bearish", "neutral"]


class RegimeInfo(BaseModel):
    """Regime classification and futures OI buildup summary."""

    score: int
    label: Literal["TRENDING", "CHOPPY", "PINNING"]
    oi_buildup: Literal[
        "Long Buildup",
        "Short Buildup",
        "Short Covering",
        "Long Unwinding",
    ]
    factors: list[RegimeFactor]


class StrikeOIItem(BaseModel):
    """Strike-level Call and Put OI with 1-day change, option activity, and markers."""

    strike: float
    call_oi: int
    put_oi: int
    call_oi_chg: int
    put_oi_chg: int
    buildup: Literal[
        "Put Writing",
        "Call Writing",
        "Call Unwinding",
        "Put Unwinding",
        "Balanced",
    ]
    is_atm: bool
    is_call_wall: bool
    is_put_wall: bool
    is_max_pain: bool


class ExpiryOption(BaseModel):
    """Available option expiry date with human label and cycle type."""

    date: str
    label: str
    type: Literal["Weekly", "Monthly", "Quarterly", "Yearly"]


class OIRadarResponse(BaseModel):
    """Full option-chain OI radar and regime payload for a symbol & expiry."""

    symbol: str
    exchange: Literal["NSE", "BSE"]
    expiry: str
    expiry_date: str
    available_expiries: list[ExpiryOption] = []
    spot_price: float
    spot_chg_pct: float
    atm_strike: float
    strike_step: float = 50.0
    atm_iv: float | None = None
    hv_20: float | None = None
    iv_percentile: float | None = None
    iv_history_days: int = 0
    iv_status: str | None = None
    key_levels: KeyLevels
    regime: RegimeInfo
    strikes: list[StrikeOIItem]


class TopSetupItem(BaseModel):
    """Ranked F&O setup card for the Top Setups scanner strip."""

    symbol: str
    exchange: Literal["NSE", "BSE"]
    category: Literal["BULLISH", "BEARISH", "CHOPPY"]
    spot_price: float
    spot_chg_pct: float
    regime_score: int
    regime_label: Literal["TRENDING", "CHOPPY", "PINNING"]
    oi_buildup: Literal[
        "Long Buildup",
        "Short Buildup",
        "Short Covering",
        "Long Unwinding",
    ]
    put_wall: float
    call_wall: float


class TopSetupsResponse(BaseModel):
    """Response payload for the 4-card Top F&O Setups strip."""

    market_date: str
    setups: list[TopSetupItem]


class IndexPulseItem(BaseModel):
    """Summary card for each of the 6 F&O indices (unified with TopSetupItem)."""

    symbol: str
    exchange: Literal["NSE", "BSE"]
    category: Literal["BULLISH", "BEARISH", "CHOPPY"] = "CHOPPY"
    spot_price: float
    spot_chg_pct: float
    regime_score: int
    regime_label: Literal["TRENDING", "CHOPPY", "PINNING"]
    oi_buildup: Literal[
        "Long Buildup",
        "Short Buildup",
        "Short Covering",
        "Long Unwinding",
    ]
    put_wall: float
    call_wall: float


class IndicesPulseResponse(BaseModel):
    """Response payload for the 6-Index Pulse Strip."""

    market_date: str
    indices: list[IndexPulseItem]
