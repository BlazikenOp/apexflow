from typing import Literal
from pydantic import BaseModel


class ParticipantPosition(BaseModel):
    """EOD derivatives positioning for a market participant category."""

    participant: str
    role: str
    index_fut_net: int
    index_fut_delta: int
    stock_fut_net: int
    stock_fut_delta: int
    opt_net_bias: Literal["Bullish", "Bearish", "Hedged", "Neutral"]
    index_call_net: int
    index_put_net: int
    cash_net_cr: float | None = None
    sentiment_tag: Literal["Bullish", "Bearish", "Covering", "Mixed"]


class FOMarketBreadth(BaseModel):
    """Advancers, decliners, unchanged, and total active F&O stocks for EOD breadth."""

    advancers: int
    decliners: int
    unchanged: int
    total: int


class ParticipantsResponse(BaseModel):
    """Response payload for participant EOD positioning."""

    market_date: str
    participants: list[ParticipantPosition]
    breadth: FOMarketBreadth | None = None


class DeliverySpikeItem(BaseModel):
    """Delivery volume spike and smart money score for an NSE stock."""

    symbol: str
    sector: str
    ltp: float
    chg_pct: float
    delivery_pct: float
    vol_ratio: float
    smart_money_score: int
    selling_score: int = 0
    is_spike: bool = False
    is_override: bool = False
    signal: Literal["Accumulation", "Breakout", "Distribution", "Breakdown", "Neutral"]


class DeliverySpikesResponse(BaseModel):
    """Response payload for delivery spike scanner."""

    market_date: str
    items: list[DeliverySpikeItem]


class RRGPoint(BaseModel):
    """Single historical point on a sector RRG tail."""

    date: str
    rs_ratio: float
    rs_momentum: float


class SectorRRGItem(BaseModel):
    """Relative Rotation Graph entry for a sectoral index vs NIFTY 50."""

    sector: str
    quadrant: Literal["Leading", "Weakening", "Lagging", "Improving"]
    rs_ratio: float
    rs_momentum: float
    nifty_weight_pct: float = 0.0
    tail: list[RRGPoint]


class SectorRRGResponse(BaseModel):
    """Response payload for sector RRG quadrant."""

    market_date: str
    benchmark: str
    nifty_coverage_pct: float = 0.0
    weights_basis: Literal["live", "indicative"] = "indicative"
    sectors: list[SectorRRGItem]


class SectorStockItem(BaseModel):
    """Constituent stock snapshot for a sectoral index."""

    symbol: str
    ltp: float
    chg_pct: float
    delivery_pct: float
    vol_ratio: float
    sector_weight_pct: float = 0.0
    nifty_weight_pct: float | None = None


class SectorStocksResponse(BaseModel):
    """Response payload for sector constituent stocks."""

    market_date: str
    sector: str
    stocks: list[SectorStockItem]


class FIIHistoryPoint(BaseModel):
    """Daily FII and Client net index futures alongside Nifty 50 close."""

    date: str
    fii_idx_fut_net: int
    fii_idx_fut_chg: int
    client_idx_fut_net: int
    client_idx_fut_chg: int = 0
    nifty_close: float
    nifty_chg_pct: float


class FIIHistoryResponse(BaseModel):
    """Chronological 20-day participant index futures vs Nifty 50 history."""

    market_date: str
    days: int
    points: list[FIIHistoryPoint]


HeatmapBuildupType = Literal[
    "Long Buildup",
    "Short Covering",
    "Short Buildup",
    "Long Unwinding",
    "Neutral",
]


class HeatmapStockItem(BaseModel):
    """Single F&O stock tile in the full-market treemap heatmap."""

    symbol: str
    sector: str
    ltp: float
    chg_pct: float
    turnover_cr: float
    futures_oi_chg_pct: float
    futures_buildup: HeatmapBuildupType
    delivery_pct: float
    regime_label: Literal["TRENDING", "CHOPPY", "PINNING"]
    atm_iv: float | None = None
    atm_iv_chg: float | None = None
    iv_percentile: float | None = None


class HeatmapThresholds(BaseModel):
    """Significance thresholds required before assigning an active OI Action."""

    min_price_chg_pct: float = 0.5
    min_oi_chg_pct: float = 2.0


class FOHeatmapSummary(BaseModel):
    """Market-wide advancer/decliner and buildup category counts."""

    total_stocks: int
    advancers: int
    decliners: int
    unchanged: int
    long_buildup: int
    short_covering: int
    short_buildup: int
    long_unwinding: int
    neutral: int


class FOHeatmapResponse(BaseModel):
    """Response payload for the F&O Market Heatmap treemap."""

    market_date: str
    sectors: list[str]
    thresholds: HeatmapThresholds = HeatmapThresholds()
    summary: FOHeatmapSummary
    items: list[HeatmapStockItem]
