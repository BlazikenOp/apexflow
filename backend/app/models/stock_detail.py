from pydantic import BaseModel


class OHLCVBar(BaseModel):
    """Daily candlestick bar with 20 EMA and 50 EMA overlays."""

    time: str
    open: float
    high: float
    low: float
    close: float
    volume: int
    ema20: float | None = None
    ema50: float | None = None


class DeliveryHistoryPoint(BaseModel):
    """Single day delivery percentage and volume record from SQLite."""

    date: str
    delivery_pct: float
    volume: int
    close_price: float


class StockFundamentals(BaseModel):
    """Ticker metadata and key summary stats."""

    sector: str
    market_cap: float | None = None
    pe_ratio: float | None = None
    week_52_high: float | None = None
    week_52_low: float | None = None
    day_high: float | None = None
    day_low: float | None = None
    avg_20d_vol: int


class StockFOOverlay(BaseModel):
    """Nearest-expiry F&O levels when the stock has active derivatives."""

    call_wall: float
    put_wall: float
    max_pain: float
    pcr_oi: float
    expiry_date: str


class StockDetailResponse(BaseModel):
    """Full stock detail payload for the interactive Stock Detail Drawer."""

    symbol: str
    sector: str
    ltp: float
    chg_pct: float
    fundamentals: StockFundamentals
    ohlcv: list[OHLCVBar]
    delivery_history: list[DeliveryHistoryPoint]
    fo_overlay: StockFOOverlay | None = None
