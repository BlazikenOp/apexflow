from typing import Literal
from pydantic import BaseModel


class IntradayBreadth(BaseModel):
    """Nifty 50 intraday breadth counts."""

    advancers: int
    decliners: int
    unchanged: int
    total: int


class NiftyVixRegime(BaseModel):
    """Intraday Nifty vs. India VIX correlation regime."""

    nifty_chg_pct: float
    vix_chg_pct: float
    vix_value: float
    label: str
    tone: Literal["bullish", "bearish", "divergence", "neutral"]
    summary: str


class IntradayIndexCard(BaseModel):
    """Intraday index quote fused with 15m ORB, 1-sigma expected range, and settled EOD OI walls."""

    symbol: str
    ltp: float
    prev_close: float
    chg_pts: float
    chg_pct: float
    orb_high: float | None = None
    orb_low: float | None = None
    orb_status: Literal["ORB High", "ORB Low", "Inside ORB"]
    atm_iv: float | None = None
    daily_sigma_pct: float
    upper_1sigma: float
    lower_1sigma: float
    sigma_multiple: float
    call_wall: float | None = None
    put_wall: float | None = None
    max_pain: float | None = None
    call_wall_dist_pct: float | None = None
    put_wall_dist_pct: float | None = None
    wall_status: str


class NiftyContributorItem(BaseModel):
    """Point contribution of an individual Nifty 50 constituent."""

    symbol: str
    sector: str
    ltp: float
    chg_pct: float
    weight_pct: float
    points: float


class IntradaySectorItem(BaseModel):
    """Intraday performance for one of the 8 core NSE sectoral indices."""

    name: str
    ltp: float
    chg_pct: float


class IntradayScannerStock(BaseModel):
    """Nifty 50 stock row combining intraday liquidity, VWAP, ORB, RVOL, and settled EOD OI walls."""

    symbol: str
    sector: str
    ltp: float
    prev_close: float
    chg_pct: float
    day_high: float
    day_low: float
    cum_volume: int
    vwap: float
    vwap_dist_pct: float
    turnover_cr: float
    rvol: float | None = None
    orb_high: float | None = None
    orb_low: float | None = None
    orb_status: Literal[
        "ORB High Breakout",
        "ORB Low Breakdown",
        "Above ORB",
        "Below ORB",
        "Inside ORB",
    ]
    call_wall: float | None = None
    put_wall: float | None = None
    wall_status: str
    atm_iv: float | None = None
    sigma_multiple: float | None = None
    past_1sigma: bool = False


class IntradayPulseResponse(BaseModel):
    """Full intraday market pulse payload fused with settled EOD F&O levels."""

    market_status: Literal["OPEN", "CLOSED"]
    session_state: Literal["LIVE", "SETTLING", "LAST_SESSION"] = "LAST_SESSION"
    session_date: str
    last_updated_ist: str
    data_timestamp_ist: str = ""
    fetched_at_ist: str = ""
    price_basis: Literal["intraday_5m", "settled_close", "eod_fallback"] = "intraday_5m"
    session_elapsed_pct: float
    cache_ttl_sec: int = 180
    data_source: Literal["yfinance", "eod_fallback"] = "yfinance"
    india_vix_value: float
    india_vix_chg_pct: float
    breadth: IntradayBreadth
    nifty_vix_regime: NiftyVixRegime
    indices: list[IntradayIndexCard]
    top_drivers: list[NiftyContributorItem]
    top_drags: list[NiftyContributorItem]
    sectors: list[IntradaySectorItem]
    stocks: list[IntradayScannerStock]
