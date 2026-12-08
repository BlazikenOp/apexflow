import logging
import time
from typing import Any

import pandas as pd
import yfinance as yf

from app.db.database import get_connection
from app.models.stock_detail import (
    DeliveryHistoryPoint,
    OHLCVBar,
    StockDetailResponse,
    StockFOOverlay,
    StockFundamentals,
)
from app.services.analytics import SECTOR_MAP, get_oi_radar, is_valid_symbol

logger = logging.getLogger(__name__)

_CACHE_TTL_SEC = 900.0
_CACHE: dict[str, tuple[float, StockDetailResponse]] = {}


def clear_stock_detail_cache() -> int:
    """Clear cached stock detail payloads after an EOD sync or DB reload."""
    cleared = len(_CACHE)
    _CACHE.clear()
    return cleared


def _safe_float(val: Any) -> float | None:
    try:
        if val is None or pd.isna(val):
            return None
        num = float(val)
        return num if pd.notna(num) else None
    except (TypeError, ValueError):
        return None


def _fetch_yfinance_bundle(
    symbol: str,
) -> tuple[list[OHLCVBar], dict[str, Any]]:
    """Fetch 6-month OHLCV and metadata from Yahoo Finance for {symbol}.NS."""
    yf_sym = f"{symbol}.NS"
    ticker = yf.Ticker(yf_sym)
    hist = ticker.history(period="6mo", interval="1d", auto_adjust=False)
    if hist.empty:
        return [], {}

    df = hist[["Open", "High", "Low", "Close", "Volume"]].dropna(
        subset=["Close"]
    ).copy()
    df["ema20"] = df["Close"].ewm(span=20, adjust=False).mean()
    df["ema50"] = df["Close"].ewm(span=50, adjust=False).mean()

    bars: list[OHLCVBar] = []
    for idx, r in df.iterrows():
        dt_str = pd.Timestamp(idx).date().isoformat()
        bars.append(
            OHLCVBar(
                time=dt_str,
                open=round(float(r["Open"]), 2),
                high=round(float(r["High"]), 2),
                low=round(float(r["Low"]), 2),
                close=round(float(r["Close"]), 2),
                volume=int(r["Volume"]) if pd.notna(r["Volume"]) else 0,
                ema20=round(float(r["ema20"]), 2) if pd.notna(r["ema20"]) else None,
                ema50=round(float(r["ema50"]), 2) if pd.notna(r["ema50"]) else None,
            )
        )

    info: dict[str, Any] = {}
    try:
        raw_info = ticker.info or {}
        if isinstance(raw_info, dict):
            info = raw_info
    except Exception as exc:
        logger.debug("yfinance info skipped for %s: %s", yf_sym, exc)

    return bars, info


def get_stock_detail(symbol: str) -> StockDetailResponse:
    """Return 6M OHLCV + EMAs, fundamentals, 20D delivery history, and F&O walls."""
    sym = symbol.strip().upper()
    now = time.monotonic()
    cached = _CACHE.get(sym)
    if cached and (now - cached[0]) < _CACHE_TTL_SEC:
        return cached[1]

    # 1) Pull 20-day delivery & volume history from SQLite cash_delivery
    with get_connection() as conn:
        cash_rows = conn.execute(
            """
            SELECT trade_date, prev_close, close_price, ttl_trd_qnty, deliv_per
            FROM cash_delivery
            WHERE symbol = ?
            ORDER BY trade_date DESC
            LIMIT 22
            """,
            (sym,),
        ).fetchall()

    cash_asc = list(reversed(cash_rows))
    delivery_history = [
        DeliveryHistoryPoint(
            date=str(r["trade_date"]),
            delivery_pct=round(float(r["deliv_per"]), 1),
            volume=int(r["ttl_trd_qnty"]),
            close_price=round(float(r["close_price"]), 2),
        )
        for r in cash_asc[-20:]
    ]

    avg_20d_vol = (
        int(
            sum(int(r["ttl_trd_qnty"]) for r in cash_asc[-20:])
            / max(len(cash_asc[-20:]), 1)
        )
        if cash_asc
        else 0
    )

    ltp = 0.0
    chg_pct = 0.0
    if cash_rows:
        latest = cash_rows[0]
        ltp = round(float(latest["close_price"]), 2)
        pc = float(latest["prev_close"])
        if pc > 0:
            chg_pct = round(((ltp - pc) / pc) * 100.0, 2)

    # 2) Fetch 6M OHLCV + fundamentals from yfinance (graceful offline fallback)
    bars: list[OHLCVBar] = []
    info: dict[str, Any] = {}
    try:
        bars, info = _fetch_yfinance_bundle(sym)
    except Exception as exc:
        logger.warning("yfinance bundle failed for %s: %s", sym, exc)

    if not bars and cash_asc:
        # Offline fallback from SQLite cash_delivery closes
        df_fb = pd.DataFrame(
            [
                {
                    "time": str(r["trade_date"]),
                    "open": float(r["prev_close"]) or float(r["close_price"]),
                    "close": float(r["close_price"]),
                    "volume": int(r["ttl_trd_qnty"]),
                }
                for r in cash_asc
            ]
        )
        df_fb["ema20"] = df_fb["close"].ewm(span=20, adjust=False).mean()
        df_fb["ema50"] = df_fb["close"].ewm(span=50, adjust=False).mean()
        for _, r in df_fb.iterrows():
            o = float(r["open"])
            c = float(r["close"])
            bars.append(
                OHLCVBar(
                    time=str(r["time"]),
                    open=round(o, 2),
                    high=round(max(o, c), 2),
                    low=round(min(o, c), 2),
                    close=round(c, 2),
                    volume=int(r["volume"]),
                    ema20=round(float(r["ema20"]), 2),
                    ema50=round(float(r["ema50"]), 2),
                )
            )

    if ltp <= 0 and bars:
        ltp = bars[-1].close
        if len(bars) >= 2 and bars[-2].close > 0:
            chg_pct = round(((ltp - bars[-2].close) / bars[-2].close) * 100.0, 2)

    sector = str(info.get("sector") or SECTOR_MAP.get(sym, "NSE Equities"))
    market_cap = _safe_float(info.get("marketCap"))
    pe_ratio = _safe_float(info.get("trailingPE") or info.get("forwardPE"))
    week_52_high = _safe_float(info.get("fiftyTwoWeekHigh")) or (
        max(b.high for b in bars) if bars else None
    )
    week_52_low = _safe_float(info.get("fiftyTwoWeekLow")) or (
        min(b.low for b in bars) if bars else None
    )
    day_high = _safe_float(info.get("dayHigh")) or (bars[-1].high if bars else None)
    day_low = _safe_float(info.get("dayLow")) or (bars[-1].low if bars else None)

    if avg_20d_vol == 0 and bars:
        recent_vols = [b.volume for b in bars[-20:] if b.volume > 0]
        if recent_vols:
            avg_20d_vol = int(sum(recent_vols) / len(recent_vols))

    # 3) Attach F&O OI walls if available
    fo_overlay: StockFOOverlay | None = None
    if is_valid_symbol(sym):
        try:
            radar = get_oi_radar(sym, "nearest")
            fo_overlay = StockFOOverlay(
                call_wall=radar.key_levels.call_wall.strike,
                put_wall=radar.key_levels.put_wall.strike,
                max_pain=radar.key_levels.max_pain,
                pcr_oi=radar.key_levels.pcr_oi,
                expiry_date=radar.expiry_date,
            )
        except Exception:
            fo_overlay = None

    response = StockDetailResponse(
        symbol=sym,
        sector=sector,
        ltp=ltp,
        chg_pct=chg_pct,
        fundamentals=StockFundamentals(
            sector=sector,
            market_cap=market_cap,
            pe_ratio=round(pe_ratio, 2) if pe_ratio is not None else None,
            week_52_high=round(week_52_high, 2) if week_52_high is not None else None,
            week_52_low=round(week_52_low, 2) if week_52_low is not None else None,
            day_high=round(day_high, 2) if day_high is not None else None,
            day_low=round(day_low, 2) if day_low is not None else None,
            avg_20d_vol=avg_20d_vol,
        ),
        ohlcv=bars,
        delivery_history=delivery_history,
        fo_overlay=fo_overlay,
    )

    if bars:
        _CACHE[sym] = (now, response)
    return response
