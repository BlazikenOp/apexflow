"""Intraday market pulse engine combining batched yfinance bars with settled EOD F&O levels."""

import asyncio
import logging
import math
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time as dt_time, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo

import httpx
import pandas as pd
import yfinance as yf

from app.db.database import get_connection
from app.models.intraday import (
    IntradayBreadth,
    IntradayIndexCard,
    IntradayPulseResponse,
    IntradayScannerStock,
    IntradaySectorItem,
    NiftyContributorItem,
    NiftyVixRegime,
)
from app.services.analytics import (
    HEATMAP_SECTOR_MAP,
    _compute_max_pain,
    get_ist_market_status,
    get_ist_session_state,
    get_nifty50_weights_map,
    is_nse_trading_day,
)
from app.services.exchange_sync import (
    CHROME_HEADERS,
    SECTOR_TICKERS,
    parse_nse_ind_close_all,
)
from app.services.iv_engine import compute_benchmark_atm_ivs_from_db
from app.services.weight_constants import STATIC_NIFTY50_WEIGHTS

logger = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")
CACHE_TTL_SEC = 180.0
FORCE_COOLDOWN_SEC = 30.0

INTRADAY_INDEX_TICKERS: dict[str, str] = {
    "NIFTY": "^NSEI",
    "BANKNIFTY": "^NSEBANK",
    "FINNIFTY": "NIFTY_FIN_SERVICE.NS",
    "SENSEX": "^BSESN",
}
INDIA_VIX_TICKER = "^INDIAVIX"

STOCK_YF_ALIASES: dict[str, list[str]] = {
    "TMPV": ["TMPV.NS", "TATAMOTORS.NS"],
}

_PULSE_LOCK = asyncio.Lock()
_PULSE_CACHE: tuple[float, IntradayPulseResponse] | None = None
_LAST_FORCE_REFRESH_TS: float = 0.0


def clear_intraday_cache() -> None:
    """Clear in-memory intraday cache (useful for tests)."""
    global _PULSE_CACHE, _LAST_FORCE_REFRESH_TS
    _PULSE_CACHE = None
    _LAST_FORCE_REFRESH_TS = 0.0


def _extract_ticker_df(batch_df: pd.DataFrame, ticker: str) -> pd.DataFrame:
    """Safely extract OHLCV DataFrame for one ticker from MultiIndex (Ticker, Field) or (Field, Ticker)."""
    if batch_df is None or batch_df.empty:
        return pd.DataFrame()
    if isinstance(batch_df.columns, pd.MultiIndex):
        lvl0 = set(batch_df.columns.get_level_values(0))
        if ticker in lvl0:
            sub = batch_df[ticker].copy()
        else:
            lvl1 = set(batch_df.columns.get_level_values(1))
            if ticker in lvl1:
                sub = batch_df.xs(ticker, axis=1, level=1).copy()
            else:
                return pd.DataFrame()
    else:
        sub = batch_df.copy()

    if "Close" not in sub.columns:
        return pd.DataFrame()
    sub = sub.dropna(subset=["Close"]).copy()
    if sub.empty:
        return sub
    if "High" not in sub.columns:
        sub["High"] = sub["Close"]
    else:
        sub["High"] = sub["High"].fillna(sub["Close"])
    if "Low" not in sub.columns:
        sub["Low"] = sub["Close"]
    else:
        sub["Low"] = sub["Low"].fillna(sub["Close"])
    if "Volume" not in sub.columns:
        sub["Volume"] = 0.0
    return sub


def _normalize_5m_index_ist(df: pd.DataFrame) -> pd.DataFrame:
    """Convert 5m DatetimeIndex to Asia/Kolkata (localizing naive timestamps to UTC first)."""
    if df.empty or "Close" not in df.columns:
        return pd.DataFrame()
    clean = df.dropna(subset=["Close"]).copy()
    if clean.empty:
        return clean
    idx = pd.DatetimeIndex(clean.index)
    if idx.tz is None:
        idx = idx.tz_localize("UTC").tz_convert(IST)
    else:
        idx = idx.tz_convert(IST)
    clean.index = idx
    return clean.sort_index()


def _normalize_1d_index_dates(df: pd.DataFrame) -> pd.DataFrame:
    """Ensure daily DataFrame index is sorted date objects."""
    if df.empty or "Close" not in df.columns:
        return pd.DataFrame()
    clean = df.dropna(subset=["Close"]).copy()
    if clean.empty:
        return clean
    idx = pd.DatetimeIndex(clean.index)
    if idx.tz is not None:
        idx = idx.tz_convert(IST)
    clean["_trade_date"] = idx.date
    return clean.sort_index()


def _compute_wall_status(
    ltp: float, call_wall: float | None, put_wall: float | None
) -> tuple[str, float | None, float | None]:
    """Classify Spot relative to settled Call/Put OI walls and compute % distances."""
    if ltp <= 0 or call_wall is None or put_wall is None:
        return "N/A", None, None

    cw_dist = round(((call_wall - ltp) / ltp) * 100.0, 2)
    pw_dist = round(((put_wall - ltp) / ltp) * 100.0, 2)

    if ltp > call_wall:
        return "Call Wall Breach", cw_dist, pw_dist
    if ltp < put_wall:
        return "Put Wall Breakdown", cw_dist, pw_dist
    if call_wall > 0 and ((call_wall - ltp) / call_wall) * 100.0 <= 0.5:
        return "Near Call Wall", cw_dist, pw_dist
    if put_wall > 0 and ((ltp - put_wall) / put_wall) * 100.0 <= 0.5:
        return "Near Put Wall", cw_dist, pw_dist
    return "Inside Range", cw_dist, pw_dist


def _classify_nifty_vix_regime(
    nifty_chg_pct: float, vix_chg_pct: float, vix_value: float
) -> NiftyVixRegime:
    """Classify intraday Nifty vs. India VIX correlation."""
    if nifty_chg_pct >= 0 and vix_chg_pct <= 0:
        label = "Healthy Rally"
        tone = "bullish"
        summary = "Index rising while volatility cools (normal risk-on move)."
    elif nifty_chg_pct < 0 and vix_chg_pct > 0:
        label = "Hedging Selloff"
        tone = "bearish"
        summary = "Index falling as options traders bid up protection."
    elif nifty_chg_pct >= 0 and vix_chg_pct > 0:
        label = "Call Buying / Event Hedge"
        tone = "divergence"
        summary = "Divergence: both Nifty and VIX rising together signals aggressive call demand or event hedging."
    else:
        label = "Controlled Drift"
        tone = "neutral"
        summary = "Divergence: index slipping without panic as option writers keep volatility suppressed."

    return NiftyVixRegime(
        nifty_chg_pct=round(nifty_chg_pct, 2),
        vix_chg_pct=round(vix_chg_pct, 2),
        vix_value=round(vix_value, 2),
        label=label,  # type: ignore[arg-type]
        tone=tone,  # type: ignore[arg-type]
        summary=summary,
    )


def _derive_walls_from_option_rows(
    opt_rows: list[Any], spot_hint: float
) -> tuple[float | None, float | None, float | None]:
    """Compute (call_wall, put_wall, max_pain) matching Tab 2's nearest-expiry rules."""
    if not opt_rows:
        return None, None, None

    strike_map: dict[float, list[int]] = {}
    spot = spot_hint
    for r in opt_rows:
        k = float(r["strike_price"])
        ot = str(r["option_type"]).upper()
        oi = int(r["open_interest"] or 0)
        up = float(r["underlying_price"] or 0.0)
        if up > 0 and spot <= 0:
            spot = up
        bucket = strike_map.setdefault(k, [0, 0])
        if ot == "CE":
            bucket[0] += oi
        elif ot == "PE":
            bucket[1] += oi

    sorted_k = sorted(strike_map.keys())
    if not sorted_k or spot <= 0:
        return None, None, None

    tuples = [(k, strike_map[k][0], strike_map[k][1]) for k in sorted_k]
    max_pain = _compute_max_pain(tuples)

    atm_idx = min(range(len(sorted_k)), key=lambda i: abs(sorted_k[i] - spot))
    w_start = max(0, atm_idx - 15)
    w_end = min(len(sorted_k), atm_idx + 16)
    wall_window = sorted_k[w_start:w_end]

    call_cands = [k for k in wall_window if k >= spot] or wall_window
    put_cands = [k for k in wall_window if k <= spot] or wall_window

    call_wall = max(call_cands, key=lambda k: strike_map[k][0])
    put_wall = max(put_cands, key=lambda k: strike_map[k][1])
    return call_wall, put_wall, max_pain


def _load_settled_eod_context(
    symbols: list[str],
) -> dict[str, dict[str, Any]]:
    """Load latest settled EOD OI walls, Max Pain, Black-76 ATM IV, and cash baselines from SQLite."""
    target_syms = sorted(set(symbols) | set(INTRADAY_INDEX_TICKERS.keys()))
    placeholders = ", ".join("?" for _ in target_syms)

    context: dict[str, dict[str, Any]] = {
        sym: {
            "call_wall": None,
            "put_wall": None,
            "max_pain": None,
            "atm_iv": None,
            "sql_prev_close": 0.0,
            "sql_close": 0.0,
            "sql_vol": 0,
            "sql_avg_vol": 0.0,
            "cash_closes": {},
            "cash_prev_closes": {},
            "index_closes": {},
            "fo_index_closes": {},
            "spot_index_closes": {},
        }
        for sym in target_syms
    }
    cash_dates: list[str] = []
    fo_dates: list[str] = []
    index_dates: list[str] = []
    sector_closes: dict[str, dict[str, float]] = {}

    with get_connection() as conn:
        fo_date_rows = conn.execute(
            "SELECT DISTINCT trade_date FROM fo_contracts ORDER BY trade_date DESC LIMIT 10"
        ).fetchall()
        fo_dates = [str(r["trade_date"]) for r in fo_date_rows if r["trade_date"]]
        fo_date = fo_dates[0] if fo_dates else None

        cash_date_rows = conn.execute(
            "SELECT DISTINCT trade_date FROM cash_delivery ORDER BY trade_date DESC LIMIT 10"
        ).fetchall()
        cash_dates = [str(r["trade_date"]) for r in cash_date_rows if r["trade_date"]]
        cash_date = cash_dates[0] if cash_dates else None

        # Recent 5D cash closes (authoritative T-1 prev_close source) & 20D avg volume from SQLite
        if cash_date:
            c_rows = conn.execute(
                f"""
                SELECT symbol, prev_close, close_price, ttl_trd_qnty
                FROM cash_delivery
                WHERE trade_date = ? AND symbol IN ({placeholders})
                """,
                (cash_date, *target_syms),
            ).fetchall()
            for cr in c_rows:
                sym = str(cr["symbol"]).upper()
                if sym in context:
                    context[sym]["sql_prev_close"] = float(cr["prev_close"] or 0.0)
                    context[sym]["sql_close"] = float(cr["close_price"] or 0.0)
                    context[sym]["sql_vol"] = int(cr["ttl_trd_qnty"] or 0)

            recent_cash_rows = conn.execute(
                f"""
                SELECT symbol, trade_date, prev_close, close_price
                FROM (
                    SELECT symbol, trade_date, prev_close, close_price,
                           ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY trade_date DESC) AS rn
                    FROM cash_delivery
                    WHERE symbol IN ({placeholders})
                )
                WHERE rn <= 5
                """,
                (*target_syms,),
            ).fetchall()
            for rcr in recent_cash_rows:
                sym = str(rcr["symbol"]).upper()
                dt_str = str(rcr["trade_date"])
                if sym in context and dt_str:
                    cp = float(rcr["close_price"] or 0.0)
                    pc = float(rcr["prev_close"] or 0.0)
                    if cp > 0:
                        context[sym]["cash_closes"][dt_str] = cp
                    if pc > 0:
                        context[sym]["cash_prev_closes"][dt_str] = pc

            avg_rows = conn.execute(
                f"""
                SELECT symbol, AVG(ttl_trd_qnty) AS avg_vol
                FROM cash_delivery
                WHERE trade_date < ? AND symbol IN ({placeholders})
                GROUP BY symbol
                """,
                (cash_date, *target_syms),
            ).fetchall()
            for ar in avg_rows:
                sym = str(ar["symbol"]).upper()
                if sym in context:
                    context[sym]["sql_avg_vol"] = float(ar["avg_vol"] or 0.0)

        # Recent index & India VIX closes from index_history, cross-checked against fo_contracts & index_spot_daily
        idx_hist_rows = conn.execute(
            """
            SELECT symbol, trade_date, close_price
            FROM (
                SELECT symbol, trade_date, close_price,
                       ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY trade_date DESC) AS rn
                FROM index_history
            )
            WHERE rn <= 5
            ORDER BY symbol ASC, rn ASC
            """
        ).fetchall()
        idx_dates_seen: set[str] = set()
        idx_and_vix = set(INTRADAY_INDEX_TICKERS.keys()) | {"INDIAVIX"}
        for ir in idx_hist_rows:
            sym = str(ir["symbol"]).upper()
            dt_str = str(ir["trade_date"])
            val = round(float(ir["close_price"] or 0.0), 2)
            if dt_str:
                idx_dates_seen.add(dt_str)
            if sym in idx_and_vix and dt_str and val > 0:
                entry = context.setdefault(sym, {"index_closes": {}, "fo_index_closes": {}, "spot_index_closes": {}})
                entry.setdefault("index_closes", {})[dt_str] = val

        bench_keys = tuple(INTRADAY_INDEX_TICKERS.keys())
        bench_ph = ", ".join("?" for _ in bench_keys)
        fo_spot_rows = conn.execute(
            f"""
            SELECT trade_date, symbol, MAX(underlying_price) AS spot_close
            FROM fo_contracts
            WHERE instrument IN ('IDO', 'IDF') AND underlying_price > 0
              AND symbol IN ({bench_ph})
            GROUP BY trade_date, symbol
            ORDER BY trade_date DESC
            """,
            bench_keys,
        ).fetchall()
        for fr in fo_spot_rows:
            sym = str(fr["symbol"]).upper()
            dt_str = str(fr["trade_date"])
            val = round(float(fr["spot_close"] or 0.0), 2)
            if sym in context and dt_str and val > 0:
                context[sym].setdefault("fo_index_closes", {})[dt_str] = val
                idx_dates_seen.add(dt_str)

        spot_daily_rows = conn.execute(
            f"""
            SELECT symbol, trade_date, close_price
            FROM (
                SELECT symbol, trade_date, close_price,
                       ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY trade_date DESC) AS rn
                FROM index_spot_daily
                WHERE symbol IN ({bench_ph})
            )
            WHERE rn <= 5
            """,
            bench_keys,
        ).fetchall()
        for sdr in spot_daily_rows:
            sym = str(sdr["symbol"]).upper()
            dt_str = str(sdr["trade_date"])
            val = round(float(sdr["close_price"] or 0.0), 2)
            if sym in context and dt_str and val > 0:
                context[sym].setdefault("spot_index_closes", {})[dt_str] = val
                idx_dates_seen.add(dt_str)

        index_dates = sorted(idx_dates_seen, reverse=True)
        for idx_sym in INTRADAY_INDEX_TICKERS.keys():
            merged_idx: dict[str, float] = {}
            merged_idx.update(context[idx_sym].get("index_closes") or {})
            merged_idx.update(context[idx_sym].get("spot_index_closes") or {})
            merged_idx.update(context[idx_sym].get("fo_index_closes") or {})
            ordered_closes = [
                merged_idx[dt] for dt in sorted(merged_idx.keys(), reverse=True)
            ]
            if ordered_closes:
                context[idx_sym]["sql_close"] = ordered_closes[0]
                context[idx_sym]["sql_prev_close"] = (
                    ordered_closes[1] if len(ordered_closes) > 1 else ordered_closes[0]
                )

        # Recent sector closes from sector_rrg
        sec_hist_rows = conn.execute(
            """
            SELECT sector, trade_date, close_price
            FROM (
                SELECT sector, trade_date, close_price,
                       ROW_NUMBER() OVER (PARTITION BY sector ORDER BY trade_date DESC) AS rn
                FROM sector_rrg
            )
            WHERE rn <= 5
            """
        ).fetchall()
        for sr in sec_hist_rows:
            sec_name = str(sr["sector"]).upper()
            dt_str = str(sr["trade_date"])
            val = float(sr["close_price"] or 0.0)
            if sec_name and dt_str and val > 0:
                sector_closes.setdefault(sec_name, {})[dt_str] = val

        # Latest Black-76 ATM IV per symbol: compute on settled monthly/futures DTE >= 5 chain
        # via shared iv_engine helper, with iv_history fallback
        for ivr in conn.execute(
            f"""
            SELECT symbol, atm_iv
            FROM (
                SELECT symbol, atm_iv,
                       ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY trade_date DESC) AS rn
                FROM iv_history
                WHERE symbol IN ({placeholders})
            )
            WHERE rn = 1
            """,
            (*target_syms,),
        ).fetchall():
            sym = str(ivr["symbol"]).upper()
            val = float(ivr["atm_iv"] or 0.0)
            if sym in context and val > 0:
                context[sym]["atm_iv"] = round(val, 2)

    bench_ivs = compute_benchmark_atm_ivs_from_db(target_syms, fo_date=fo_date)
    for sym, iv_val in bench_ivs.items():
        if sym in context and iv_val > 0:
            context[sym]["atm_iv"] = round(iv_val, 2)

    with get_connection() as conn:
        # Nearest-expiry OI walls & Max Pain per symbol from fo_contracts (rolls past same-day expired contracts)
        if fo_date:
            min_exp_rows = conn.execute(
                f"""
                SELECT symbol, MIN(expiry_date) AS min_exp
                FROM fo_contracts
                WHERE trade_date = ? AND instrument IN ('IDO', 'STO') AND expiry_date > ? AND symbol IN ({placeholders})
                GROUP BY symbol
                """,
                (fo_date, fo_date, *target_syms),
            ).fetchall()
            if not min_exp_rows:
                min_exp_rows = conn.execute(
                    f"""
                    SELECT symbol, MIN(expiry_date) AS min_exp
                    FROM fo_contracts
                    WHERE trade_date = ? AND instrument IN ('IDO', 'STO') AND expiry_date >= ? AND symbol IN ({placeholders})
                    GROUP BY symbol
                    """,
                    (fo_date, fo_date, *target_syms),
                ).fetchall()
            nearest_exp = {
                str(r["symbol"]).upper(): str(r["min_exp"]) for r in min_exp_rows
            }

            opt_rows = conn.execute(
                f"""
                SELECT symbol, expiry_date, strike_price, option_type, underlying_price, open_interest
                FROM fo_contracts
                WHERE trade_date = ? AND instrument IN ('IDO', 'STO') AND expiry_date > ? AND symbol IN ({placeholders})
                ORDER BY symbol ASC, strike_price ASC
                """,
                (fo_date, fo_date, *target_syms),
            ).fetchall()
            if not opt_rows:
                opt_rows = conn.execute(
                    f"""
                    SELECT symbol, expiry_date, strike_price, option_type, underlying_price, open_interest
                    FROM fo_contracts
                    WHERE trade_date = ? AND instrument IN ('IDO', 'STO') AND expiry_date >= ? AND symbol IN ({placeholders})
                    ORDER BY symbol ASC, strike_price ASC
                    """,
                    (fo_date, fo_date, *target_syms),
                ).fetchall()

            grouped: dict[str, list[Any]] = {}
            for orow in opt_rows:
                sym = str(orow["symbol"]).upper()
                if str(orow["expiry_date"]) == nearest_exp.get(sym):
                    grouped.setdefault(sym, []).append(orow)

            for sym, rows in grouped.items():
                spot_hint = float(context[sym]["sql_close"] or 0.0)
                cw, pw, mp = _derive_walls_from_option_rows(rows, spot_hint)
                context[sym]["call_wall"] = cw
                context[sym]["put_wall"] = pw
                context[sym]["max_pain"] = mp

        # Read India VIX stored metadata
        meta_rows = conn.execute(
            "SELECT key, value FROM sync_meta WHERE key IN ('india_vix_value', 'india_vix_chg_pct', 'latest_market_date')"
        ).fetchall()
        meta = {str(r["key"]): str(r["value"]) for r in meta_rows}
        context["_META"] = {
            "fo_date": fo_date or meta.get("latest_market_date") or "2026-12-04",
            "cash_date": cash_date or meta.get("latest_market_date") or "2026-12-04",
            "vix_val": float(meta.get("india_vix_value") or 15.06),
            "vix_chg": float(meta.get("india_vix_chg_pct") or 0.0),
            "cash_dates": cash_dates,
            "fo_dates": fo_dates,
            "index_dates": index_dates,
            "sector_closes": sector_closes,
        }

    return context


def _resolve_ticker_for_symbol(
    batch_5m: pd.DataFrame, sym: str, fallback_list: list[str]
) -> str:
    """Return the first ticker candidate present with valid rows in batch_5m."""
    for cand in fallback_list:
        df = _extract_ticker_df(batch_5m, cand)
        if not df.empty and "Close" in df.columns and not df["Close"].dropna().empty:
            return cand
    return fallback_list[0]


def _pick_session_date(
    batch_5m: pd.DataFrame, anchor_tickers: list[str]
) -> date | None:
    """Detect latest available trading date across anchor tickers in IST."""
    dates_found: list[date] = []
    for tk in anchor_tickers:
        df = _normalize_5m_index_ist(_extract_ticker_df(batch_5m, tk))
        if not df.empty:
            dates_found.append(df.index[-1].date())
    return max(dates_found) if dates_found else None


def _slice_latest_5m_day(
    df_5m: pd.DataFrame, target_dt: date | None = None
) -> tuple[pd.DataFrame, date | None]:
    """Normalize 5m bars to IST, slice to target_dt (or latest date), and restrict to regular hours."""
    norm = _normalize_5m_index_ist(df_5m)
    if norm.empty:
        return pd.DataFrame(), None
    chosen_dt = target_dt if target_dt is not None else norm.index[-1].date()
    day_df = norm[norm.index.date == chosen_dt]
    if day_df.empty:
        return pd.DataFrame(), None
    mkt_df = day_df.between_time("09:15", "15:35")
    return (mkt_df if not mkt_df.empty else day_df), chosen_dt


def _expected_prev_nse_trading_day(session_dt: date) -> date:
    """Walk back from session_dt - 1 day skipping weekends and fixed NSE holidays."""
    probe = session_dt - timedelta(days=1)
    for _ in range(14):
        if is_nse_trading_day(probe):
            return probe
        probe -= timedelta(days=1)
    return probe


def _latest_prior_date_in_frames(
    df_5m: pd.DataFrame, df_1d: pd.DataFrame, session_dt: date
) -> date | None:
    """Return the latest trading date strictly prior to session_dt across 1d and 5m bars."""
    cands: list[date] = []
    norm_1d = _normalize_1d_index_dates(df_1d)
    if not norm_1d.empty:
        prior_1d = norm_1d[norm_1d["_trade_date"] < session_dt]
        if not prior_1d.empty:
            cands.append(prior_1d["_trade_date"].max())

    norm_5m = _normalize_5m_index_ist(df_5m)
    if not norm_5m.empty:
        prior_5m = norm_5m[norm_5m.index.date < session_dt]
        if not prior_5m.empty:
            mkt_5m = prior_5m.between_time("09:15", "15:35")
            src_5m = mkt_5m if not mkt_5m.empty else prior_5m
            cands.append(src_5m.index[-1].date())

    return max(cands) if cands else None


def _resolve_consensus_t1_date(
    session_dt: date,
    batch_5m: pd.DataFrame,
    batch_1d: pd.DataFrame,
    stock_tickers: list[str],
    eod_ctx: dict[str, Any],
) -> date:
    """Determine consensus prior trading date (T-1) strictly before session_dt across universe and SQLite."""
    prior_dates: list[date] = []
    for tk in stock_tickers:
        d = _latest_prior_date_in_frames(
            _extract_ticker_df(batch_5m, tk),
            _extract_ticker_df(batch_1d, tk),
            session_dt,
        )
        if d is not None:
            prior_dates.append(d)

    if not prior_dates:
        for tk in INTRADAY_INDEX_TICKERS.values():
            d = _latest_prior_date_in_frames(
                _extract_ticker_df(batch_5m, tk),
                _extract_ticker_df(batch_1d, tk),
                session_dt,
            )
            if d is not None:
                prior_dates.append(d)

    yf_t1: date | None = None
    if prior_dates:
        counts = Counter(prior_dates)
        modal_date = max(counts.keys(), key=lambda d: (counts[d], d))
        support_threshold = max(3, len(prior_dates) // 4) if len(prior_dates) >= 4 else 1
        supported = [d for d, cnt in counts.items() if cnt >= support_threshold]
        yf_t1 = max(supported) if supported else modal_date

    meta = eod_ctx.get("_META", {})
    db_prior_dates: list[date] = []
    for raw_dt in [*(meta.get("cash_dates") or []), *(meta.get("fo_dates") or [])]:
        try:
            parsed = date.fromisoformat(str(raw_dt)[:10])
            if parsed < session_dt:
                db_prior_dates.append(parsed)
        except ValueError:
            continue
    if not db_prior_dates:
        for fallback_key in ("cash_date", "fo_date"):
            if meta.get(fallback_key):
                try:
                    parsed = date.fromisoformat(str(meta[fallback_key])[:10])
                    if parsed < session_dt:
                        db_prior_dates.append(parsed)
                except ValueError:
                    pass
    db_t1 = max(db_prior_dates) if db_prior_dates else None

    if yf_t1 is not None and db_t1 is not None:
        return max(yf_t1, db_t1)
    if yf_t1 is not None:
        return yf_t1
    expected_prev = _expected_prev_nse_trading_day(session_dt)
    if db_t1 is not None and db_t1 == expected_prev:
        return db_t1
    return expected_prev


def _extract_15m_orb(day_df: pd.DataFrame) -> tuple[float, float]:
    """Extract true 15-minute Opening Range High/Low from 09:15, 09:20, 09:25 IST bars."""
    orb_df = day_df.between_time("09:15", "09:29")
    if orb_df.empty:
        orb_df = day_df.iloc[:3]
    return round(float(orb_df["High"].max()), 2), round(float(orb_df["Low"].min()), 2)


def _extract_1d_baseline(
    df_1d: pd.DataFrame,
    session_dt: date,
    expected_prev_dt: date | None = None,
) -> tuple[float, float]:
    """Extract (prev_close, avg_20d_volume) strictly prior to session_dt (validated against expected_prev_dt)."""
    norm = _normalize_1d_index_dates(df_1d)
    if norm.empty:
        return 0.0, 0.0
    prior = norm[norm["_trade_date"] < session_dt]
    if prior.empty:
        return 0.0, 0.0

    if expected_prev_dt is not None:
        exact = prior[prior["_trade_date"] == expected_prev_dt]
        prev_close = float(exact["Close"].iloc[-1]) if not exact.empty else 0.0
    else:
        prev_close = float(prior["Close"].iloc[-1])
    if not math.isfinite(prev_close) or prev_close <= 0:
        prev_close = 0.0

    avg_vol = 0.0
    if "Volume" in prior.columns:
        vols = pd.to_numeric(prior["Volume"], errors="coerce").dropna()
        vols = vols[vols > 0]
        if len(vols) > 0:
            avg_vol = float(vols.tail(20).mean())
    return prev_close, avg_vol


def _extract_1d_session_volume(df_1d: pd.DataFrame, session_dt: date) -> int:
    """Return full daily volume when the latest 1d bar date matches session_dt, else 0."""
    norm = _normalize_1d_index_dates(df_1d)
    if norm.empty or "Volume" not in norm.columns or norm["_trade_date"].iloc[-1] != session_dt:
        return 0
    raw = pd.to_numeric(norm["Volume"].iloc[-1], errors="coerce")
    return int(round(float(raw))) if pd.notna(raw) and math.isfinite(float(raw)) and float(raw) > 0 else 0


def _extract_1d_session_bar(
    df_1d: pd.DataFrame, session_dt: date
) -> tuple[float, float, float, int]:
    """Return (high, low, close, volume) from 1d bar matching session_dt, or zeroes."""
    norm = _normalize_1d_index_dates(df_1d)
    if norm.empty:
        return 0.0, 0.0, 0.0, 0
    exact = norm[norm["_trade_date"] == session_dt]
    if exact.empty:
        return 0.0, 0.0, 0.0, 0
    row = exact.iloc[-1]
    c = float(row["Close"])
    if not math.isfinite(c) or c <= 0:
        return 0.0, 0.0, 0.0, 0
    h = float(row["High"]) if math.isfinite(float(row["High"])) and float(row["High"]) > 0 else c
    l = float(row["Low"]) if math.isfinite(float(row["Low"])) and float(row["Low"]) > 0 else c
    raw_v = pd.to_numeric(row.get("Volume", 0.0), errors="coerce")
    v = int(round(float(raw_v))) if pd.notna(raw_v) and math.isfinite(float(raw_v)) and float(raw_v) > 0 else 0
    return round(h, 2), round(l, 2), round(c, 2), v


def _extract_1d_settled_close(
    df_1d: pd.DataFrame,
    session_dt: date,
    expected_prev_dt: date | None = None,
) -> tuple[float, float]:
    """Return (settled_close, prior_day_close) from daily 1d bars strictly validated against session_dt and T-1."""
    norm = _normalize_1d_index_dates(df_1d)
    if norm.empty:
        return 0.0, 0.0
    exact = norm[norm["_trade_date"] == session_dt]
    if exact.empty:
        return 0.0, 0.0
    settled = float(exact["Close"].iloc[-1])
    if not math.isfinite(settled) or settled <= 0:
        return 0.0, 0.0
    prior = norm[norm["_trade_date"] < session_dt]
    prev_target = expected_prev_dt or _expected_prev_nse_trading_day(session_dt)
    prior_exact = prior[prior["_trade_date"] == prev_target]
    prev_close = float(prior_exact["Close"].iloc[-1]) if not prior_exact.empty else 0.0
    if not math.isfinite(prev_close) or prev_close <= 0:
        return round(settled, 2), 0.0
    return round(settled, 2), round(prev_close, 2)


def _extract_5m_day_close(df_5m: pd.DataFrame, target_dt: date) -> float:
    """Return regular-hours closing 5m bar price for target_dt as a last-resort T-1 proxy."""
    day_df, _ = _slice_latest_5m_day(df_5m, target_dt=target_dt)
    if day_df.empty:
        return 0.0
    val = float(day_df["Close"].iloc[-1])
    return round(val, 2) if math.isfinite(val) and val > 0 else 0.0


def _pick_latest_5m_timestamp(
    batch_5m: pd.DataFrame, anchor_tickers: list[str]
) -> pd.Timestamp | None:
    """Return the latest 5m candle timestamp in IST across anchor tickers."""
    latest_ts: pd.Timestamp | None = None
    for tk in anchor_tickers:
        norm = _normalize_5m_index_ist(_extract_ticker_df(batch_5m, tk))
        if not norm.empty:
            ts = pd.Timestamp(norm.index[-1])
            if latest_ts is None or ts > latest_ts:
                latest_ts = ts
    return latest_ts


_NSE_ALL_INDICES_KEY_MAP: dict[str, tuple[str, ...]] = {
    "NIFTY 50": ("NIFTY",),
    "NIFTY BANK": ("BANKNIFTY", "NIFTY BANK"),
    "NIFTY FINANCIAL SERVICES": ("FINNIFTY",),
    "INDIA VIX": ("INDIAVIX",),
}
for _sec_name in SECTOR_TICKERS.keys():
    _existing_keys = _NSE_ALL_INDICES_KEY_MAP.get(_sec_name, ())
    if _sec_name not in _existing_keys:
        _NSE_ALL_INDICES_KEY_MAP[_sec_name] = (*_existing_keys, _sec_name)


def _parse_nse_timestamp(raw_ts: str) -> datetime | None:
    cleaned = raw_ts.strip()
    for fmt in ("%d-%b-%Y %H:%M", "%d-%b-%Y %H:%M:%S", "%d-%B-%Y %H:%M"):
        try:
            return datetime.strptime(cleaned, fmt).replace(tzinfo=IST)
        except ValueError:
            continue
    return None


def _fetch_nse_all_indices_quotes(
    session_dt: date,
    require_settled_close: bool = True,
) -> dict[str, tuple[float, float]]:
    """Fetch NSE allIndices quotes validated for session_dt (and >= 15:30 IST when require_settled_close)."""
    url = "https://www.nseindia.com/api/allIndices"
    req_headers = {
        **CHROME_HEADERS,
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://www.nseindia.com/",
    }
    try:
        with httpx.Client(
            headers=req_headers, timeout=4.5, follow_redirects=True
        ) as client:
            resp = client.get(url)
            if resp.status_code in (401, 403):
                try:
                    client.get("https://www.nseindia.com", timeout=3.5)
                except Exception:
                    pass
                resp = client.get(url)
            if resp.status_code != 200:
                logger.warning(
                    "NSE allIndices returned HTTP %s; falling back to yfinance.",
                    resp.status_code,
                )
                return {}
            payload = resp.json()
    except Exception as exc:
        logger.warning(
            "NSE allIndices lookup failed (%s); falling back to yfinance.",
            exc,
        )
        return {}

    ts_raw = str(payload.get("timestamp") or "")
    parsed_ts = _parse_nse_timestamp(ts_raw)
    if parsed_ts is None:
        logger.warning("NSE allIndices missing/unparseable timestamp %r; skipping.", ts_raw)
        return {}
    if parsed_ts.date() != session_dt:
        logger.info(
            "NSE allIndices date %s does not match session %s; skipping.",
            parsed_ts.date(),
            session_dt,
        )
        return {}
    if require_settled_close and parsed_ts.time() < dt_time(15, 30):
        logger.info(
            "NSE allIndices timestamp %s does not represent settled close for %s; skipping.",
            parsed_ts.isoformat(),
            session_dt,
        )
        return {}

    quotes: dict[str, tuple[float, float]] = {}
    for entry in payload.get("data", []):
        raw_name = str(entry.get("index") or "").strip().upper()
        mapped_keys = _NSE_ALL_INDICES_KEY_MAP.get(raw_name, ())
        if not mapped_keys:
            continue
        try:
            last_v = float(entry.get("last") or 0.0)
            prev_v = float(entry.get("previousClose") or 0.0)
        except (TypeError, ValueError):
            continue
        if last_v > 0:
            pair = (
                round(last_v, 2),
                round(prev_v, 2) if prev_v > 0 else 0.0,
            )
            for mapped in mapped_keys:
                quotes[mapped] = pair
    return quotes


def _fetch_nse_ind_close_all_t1(target_t1: date) -> dict[str, float]:
    """Fetch official NSE daily index & sector closes for target_t1 from ind_close_all CSV."""
    ddmmyyyy = target_t1.strftime("%d%m%Y")
    url = f"https://nsearchives.nseindia.com/content/indices/ind_close_all_{ddmmyyyy}.csv"
    req_headers = {
        **CHROME_HEADERS,
        "Accept": "text/csv,application/csv,text/plain,*/*",
        "Referer": "https://www.nseindia.com/",
    }
    try:
        with httpx.Client(
            headers=req_headers, timeout=4.5, follow_redirects=True
        ) as client:
            resp = client.get(url)
            if resp.status_code in (401, 403):
                try:
                    client.get("https://www.nseindia.com", timeout=3.0)
                except Exception:
                    pass
                resp = client.get(url)
            if resp.status_code != 200 or not resp.text:
                logger.info(
                    "NSE ind_close_all for %s returned HTTP %s.",
                    target_t1.isoformat(),
                    resp.status_code if resp is not None else "error",
                )
                return {}
            idx_map, sec_map = parse_nse_ind_close_all(resp.text, target_t1)
            merged: dict[str, float] = {}
            merged.update(idx_map)
            merged.update(sec_map)
            return merged
    except Exception as exc:
        logger.info("NSE ind_close_all fetch failed for %s: %s", target_t1.isoformat(), exc)
        return {}


def _fetch_nse_settled_all_indices(
    session_dt: date,
) -> dict[str, tuple[float, float]]:
    """Fetch official post-close NSE allIndices quotes validated for session_dt (>= 15:30 IST)."""
    return _fetch_nse_all_indices_quotes(session_dt, require_settled_close=True)


def _fetch_nse_equity_prev_closes(
    session_dt: date, symbols: set[str]
) -> dict[str, float]:
    """Fetch official previousClose for Nifty 50 stocks from NSE equity-stockIndices validated for session_dt."""
    if not symbols:
        return {}
    url = "https://www.nseindia.com/api/equity-stockIndices?index=NIFTY%2050"
    req_headers = {
        **CHROME_HEADERS,
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://www.nseindia.com/market-data/live-equity-market",
    }
    try:
        with httpx.Client(
            headers=req_headers, timeout=3.5, follow_redirects=True
        ) as client:
            resp = client.get(url)
            if resp.status_code in (401, 403):
                try:
                    client.get("https://www.nseindia.com", timeout=3.0)
                except Exception:
                    pass
                resp = client.get(url)
            if resp.status_code != 200:
                return {}
            payload = resp.json()
    except Exception:
        return {}

    ts_raw = str(payload.get("timestamp") or "")
    parsed_ts = _parse_nse_timestamp(ts_raw)
    if parsed_ts is None or parsed_ts.date() != session_dt:
        return {}

    prev_map: dict[str, float] = {}
    for entry in payload.get("data", []):
        sym = str(entry.get("symbol") or "").strip().upper()
        if sym not in symbols:
            continue
        try:
            prev_v = float(entry.get("previousClose") or 0.0)
        except (TypeError, ValueError):
            continue
        if math.isfinite(prev_v) and prev_v > 0:
            prev_map[sym] = round(prev_v, 2)
    return prev_map


def _fetch_single_ticker_t1_close(
    yf_tk: str,
    target_t1: date,
    session_dt: date,
    allow_fast_info: bool = False,
) -> float:
    """Single-ticker yfinance lookup for target_t1 close when batch_1d omitted T-1."""
    try:
        tk = yf.Ticker(yf_tk)
        hist = tk.history(period="5d", interval="1d", auto_adjust=False)
        norm = _normalize_1d_index_dates(hist)
        if not norm.empty:
            exact = norm[norm["_trade_date"] == target_t1]
            if not exact.empty:
                val = float(exact["Close"].iloc[-1])
                if math.isfinite(val) and val > 0:
                    return round(val, 2)
            # Never trust undated fast_info.regular_market_previous_close in LAST_SESSION / SETTLING
            # or when Yahoo already returned prior daily bars that skipped target_t1 (prevents T-2 leak).
            if (
                allow_fast_info
                and not norm[norm["_trade_date"] == session_dt].empty
                and norm[norm["_trade_date"] < session_dt].empty
            ):
                reg_prev = getattr(tk.fast_info, "regular_market_previous_close", None)
                if reg_prev is not None:
                    val = float(reg_prev)
                    if math.isfinite(val) and val > 0:
                        return round(val, 2)
    except Exception as exc:
        logger.debug("Single-ticker T-1 lookup failed for %s: %s", yf_tk, exc)
    return 0.0


def _is_duplicate_prior_close(
    closes_map: dict[str, Any], target_dt_str: str, val: float
) -> bool:
    """Return True when target_dt_str matches the immediately preceding stored date's close (ffill artifact)."""
    if not isinstance(closes_map, dict) or val <= 0:
        return False
    prior_dates = [str(d) for d in closes_map.keys() if str(d) < target_dt_str]
    if not prior_dates:
        return False
    prev_dt = max(prior_dates)
    prev_val = float(closes_map.get(prev_dt) or 0.0)
    return prev_val > 0 and round(prev_val, 2) == round(val, 2)


def _resolve_sql_t1_with_suspicion(
    eod_ctx: dict[str, Any],
    key: str,
    target_t1: date,
    kind: Literal["cash", "index", "sector"],
) -> tuple[float, float]:
    """Return (authoritative_t1_close, suspect_duplicate_t1_close) from SQLite EOD context."""
    t1_str = target_t1.isoformat()
    meta = eod_ctx.get("_META", {})

    if kind == "sector":
        sec_map = (meta.get("sector_closes") or {}).get(key) or {}
        val = round(float(sec_map.get(t1_str) or 0.0), 2)
        if val <= 0:
            return 0.0, 0.0
        if _is_duplicate_prior_close(sec_map, t1_str, val):
            logger.warning(
                "Suspicious duplicate T-1 close in sector_rrg for %s on %s (%.2f == T-2); cross-checking.",
                key,
                t1_str,
                val,
            )
            return 0.0, val
        return val, 0.0

    ctx = eod_ctx.get(key, {})
    if kind == "cash":
        closes_map = ctx.get("cash_closes")
        if isinstance(closes_map, dict):
            val = float(closes_map.get(t1_str) or 0.0)
            return (round(val, 2), 0.0) if val > 0 else (0.0, 0.0)
        if str(meta.get("cash_date") or "") == t1_str:
            val = float(ctx.get("sql_close") or 0.0)
            return (round(val, 2), 0.0) if val > 0 else (0.0, 0.0)
        return 0.0, 0.0

    fo_map = ctx.get("fo_index_closes") if isinstance(ctx.get("fo_index_closes"), dict) else {}
    spot_map = ctx.get("spot_index_closes") if isinstance(ctx.get("spot_index_closes"), dict) else {}
    idx_map = ctx.get("index_closes") if isinstance(ctx.get("index_closes"), dict) else {}

    fo_val = round(float(fo_map.get(t1_str) or 0.0), 2)
    spot_val = round(float(spot_map.get(t1_str) or 0.0), 2)
    idx_val = round(float(idx_map.get(t1_str) or 0.0), 2)

    if fo_val > 0:
        if idx_val > 0 and abs(idx_val - fo_val) > 0.05:
            logger.warning(
                "T-1 index_history mismatch for %s on %s (index_history=%.2f vs fo_bhavcopy=%.2f); using fo_bhavcopy.",
                key,
                t1_str,
                idx_val,
                fo_val,
            )
        return fo_val, 0.0

    if spot_val > 0:
        if idx_val > 0 and abs(idx_val - spot_val) > 0.05:
            logger.warning(
                "T-1 index_history mismatch for %s on %s (index_history=%.2f vs index_spot_daily=%.2f); using index_spot_daily.",
                key,
                t1_str,
                idx_val,
                spot_val,
            )
        return spot_val, 0.0

    if idx_val > 0:
        if _is_duplicate_prior_close(idx_map, t1_str, idx_val):
            logger.warning(
                "Suspicious duplicate T-1 close in index_history for %s on %s (%.2f == T-2); cross-checking.",
                key,
                t1_str,
                idx_val,
            )
            return 0.0, idx_val
        return idx_val, 0.0

    return 0.0, 0.0


def _get_sql_t1_close(
    eod_ctx: dict[str, Any],
    key: str,
    target_t1: date,
    kind: Literal["cash", "index", "sector"],
) -> float:
    """Return authoritative SQLite EOD close for target_t1 if synced, else 0.0."""
    val, _ = _resolve_sql_t1_with_suspicion(eod_ctx, key, target_t1, kind)
    return val


def _build_eod_fallback_pulse(
    n50_weights: dict[str, float],
    eod_ctx: dict[str, dict[str, Any]],
    market_status: Any,
    session_state: Literal["LIVE", "SETTLING", "LAST_SESSION"],
    session_elapsed_pct: float,
    fetched_at_ist: str,
) -> IntradayPulseResponse:
    """Graceful EOD SQLite fallback when upstream Yahoo Finance network calls fail."""
    meta = eod_ctx.get("_META", {})
    session_date = str(meta.get("cash_date") or meta.get("fo_date") or "2026-12-04")
    vix_val = round(float(meta.get("vix_val") or 15.0), 2)
    vix_chg = round(float(meta.get("vix_chg") or 0.0), 2)
    data_ts = f"{session_date} · Settled EOD Fallback"

    indices_cards: list[IntradayIndexCard] = []
    nifty_prev = 25600.0
    nifty_chg = 0.0

    for idx_sym in ("NIFTY", "BANKNIFTY", "FINNIFTY", "SENSEX"):
        c = eod_ctx.get(idx_sym, {})
        ltp = round(float(c.get("sql_close") or 0.0), 2)
        prev = round(float(c.get("sql_prev_close") or ltp), 2)
        if ltp <= 0:
            continue
        chg_pts = round(ltp - prev, 2)
        chg_pct = round(((ltp - prev) / prev) * 100.0, 2) if prev > 0 else 0.0
        if idx_sym == "NIFTY":
            nifty_prev = prev if prev > 0 else ltp
            nifty_chg = chg_pct
        iv = float(c.get("atm_iv") or vix_val)
        daily_sigma_pct = round(iv / math.sqrt(252.0), 2)
        sigma_pts = prev * (daily_sigma_pct / 100.0)
        sigma_mult = round((ltp - prev) / sigma_pts, 2) if sigma_pts > 0 else 0.0
        cw = c.get("call_wall")
        pw = c.get("put_wall")
        mp = c.get("max_pain")
        w_status, cw_d, pw_d = _compute_wall_status(ltp, cw, pw)
        indices_cards.append(
            IntradayIndexCard(
                symbol=idx_sym,
                ltp=ltp,
                prev_close=prev,
                chg_pts=chg_pts,
                chg_pct=chg_pct,
                orb_high=round(ltp * 1.002, 2),
                orb_low=round(ltp * 0.998, 2),
                orb_status="Inside ORB",
                atm_iv=round(iv, 2),
                daily_sigma_pct=daily_sigma_pct,
                upper_1sigma=round(prev * (1.0 + daily_sigma_pct / 100.0), 2),
                lower_1sigma=round(prev * (1.0 - daily_sigma_pct / 100.0), 2),
                sigma_multiple=sigma_mult,
                call_wall=cw,
                put_wall=pw,
                max_pain=mp,
                call_wall_dist_pct=cw_d,
                put_wall_dist_pct=pw_d,
                wall_status=w_status,
            )
        )

    sector_items: list[IntradaySectorItem] = []
    with get_connection() as conn:
        sec_rows = conn.execute(
            """
            SELECT sector, close_price
            FROM (
                SELECT sector, close_price,
                       ROW_NUMBER() OVER (PARTITION BY sector ORDER BY trade_date DESC) AS rn
                FROM sector_rrg
            )
            WHERE rn <= 2
            ORDER BY sector ASC, rn ASC
            """
        ).fetchall()
    sec_pair: dict[str, list[float]] = {}
    for sr in sec_rows:
        sec_pair.setdefault(str(sr["sector"]), []).append(float(sr["close_price"] or 0.0))
    for sec_name in SECTOR_TICKERS.keys():
        vals = sec_pair.get(sec_name, [])
        if sec_name == "NIFTY BANK":
            bn_card = next((c for c in indices_cards if c.symbol == "BANKNIFTY"), None)
            if bn_card is not None and (not vals or len(vals) < 2 or round(vals[0], 2) == round(vals[1], 2)):
                sector_items.append(
                    IntradaySectorItem(
                        name=sec_name,
                        ltp=bn_card.ltp,
                        chg_pct=bn_card.chg_pct,
                    )
                )
                continue
        if vals:
            cur_v = round(vals[0], 2)
            prv_v = vals[1] if len(vals) > 1 and vals[1] > 0 else cur_v
            pct = round(((cur_v - prv_v) / prv_v) * 100.0, 2) if prv_v > 0 else 0.0
            sector_items.append(IntradaySectorItem(name=sec_name, ltp=cur_v, chg_pct=pct))
    sector_items.sort(key=lambda x: x.chg_pct, reverse=True)

    stocks: list[IntradayScannerStock] = []
    contribs: list[NiftyContributorItem] = []
    for sym, weight_pct in n50_weights.items():
        c = eod_ctx.get(sym, {})
        ltp = round(float(c.get("sql_close") or 0.0), 2)
        prev = round(float(c.get("sql_prev_close") or ltp), 2)
        vol = int(c.get("sql_vol") or 0)
        avg_vol = float(c.get("sql_avg_vol") or 0.0)
        if ltp <= 0 or prev <= 0:
            continue
        chg_pct = round(((ltp - prev) / prev) * 100.0, 2)
        sector = HEATMAP_SECTOR_MAP.get(sym, "Others")
        turnover_cr = round((vol * ltp) / 1e7, 2)
        rvol = round(vol / max(avg_vol, 1.0), 2) if avg_vol > 0 else None
        cw = c.get("call_wall")
        pw = c.get("put_wall")
        w_status, _, _ = _compute_wall_status(ltp, cw, pw)
        atm_iv = c.get("atm_iv") or vix_val
        daily_sig = atm_iv / math.sqrt(252.0)
        sig_pts = prev * (daily_sig / 100.0)
        sig_mult = round((ltp - prev) / sig_pts, 2) if sig_pts > 0 else None
        past_1s = sig_mult is not None and abs(sig_mult) >= 1.0
        orb_h = round(max(ltp, prev) * 1.002, 2)
        orb_l = round(min(ltp, prev) * 0.998, 2)

        stocks.append(
            IntradayScannerStock(
                symbol=sym,
                sector=sector,
                ltp=ltp,
                prev_close=prev,
                chg_pct=chg_pct,
                day_high=round(max(ltp, prev), 2),
                day_low=round(min(ltp, prev), 2),
                cum_volume=vol,
                vwap=ltp,
                vwap_dist_pct=0.0,
                turnover_cr=turnover_cr,
                rvol=rvol,
                orb_high=orb_h,
                orb_low=orb_l,
                orb_status="Inside ORB",
                call_wall=cw,
                put_wall=pw,
                wall_status=w_status,
                atm_iv=round(float(atm_iv), 2),
                sigma_multiple=sig_mult,
                past_1sigma=past_1s,
            )
        )
        pts = round((nifty_prev * (weight_pct / 100.0)) * (chg_pct / 100.0), 2)
        contribs.append(
            NiftyContributorItem(
                symbol=sym,
                sector=sector,
                ltp=ltp,
                chg_pct=chg_pct,
                weight_pct=round(weight_pct, 2),
                points=pts,
            )
        )

    stocks.sort(key=lambda s: s.turnover_cr, reverse=True)
    top_drivers = sorted(
        [c for c in contribs if c.points > 0], key=lambda c: c.points, reverse=True
    )[:6]
    top_drags = sorted(
        [c for c in contribs if c.points < 0], key=lambda c: c.points
    )[:6]

    breadth = IntradayBreadth(
        advancers=sum(1 for s in stocks if s.chg_pct > 0),
        decliners=sum(1 for s in stocks if s.chg_pct < 0),
        unchanged=sum(1 for s in stocks if s.chg_pct == 0),
        total=len(stocks),
    )

    return IntradayPulseResponse(
        market_status=market_status,
        session_state=session_state,
        session_date=session_date,
        last_updated_ist=data_ts,
        data_timestamp_ist=data_ts,
        fetched_at_ist=fetched_at_ist,
        price_basis="eod_fallback",
        session_elapsed_pct=round(session_elapsed_pct, 4),
        cache_ttl_sec=int(CACHE_TTL_SEC),
        data_source="eod_fallback",
        india_vix_value=vix_val,
        india_vix_chg_pct=vix_chg,
        breadth=breadth,
        nifty_vix_regime=_classify_nifty_vix_regime(nifty_chg, vix_chg, vix_val),
        indices=indices_cards,
        top_drivers=top_drivers,
        top_drags=top_drags,
        sectors=sector_items,
        stocks=stocks,
    )


def _resolve_missing_t1_fallbacks(
    missing_indices: list[tuple[str, str]],
    missing_stocks: list[tuple[str, str]],
    batch_5m: pd.DataFrame,
    batch_1d: pd.DataFrame,
    session_dt: date,
    target_t1: date,
    nse_settled: dict[str, tuple[float, float]],
    use_nse_quote: bool,
    allow_single_ticker_fallback: bool,
    allow_fast_info: bool = False,
    fetch_live_all_indices: bool = True,
) -> tuple[dict[str, float], dict[str, float]]:
    """Resolve missing T-1 prev_close values via NSE ind_close_all, NSE quotes, target_t1 batch_1d, single-ticker, or 5m close."""
    resolved_idx: dict[str, float] = {}
    resolved_stk: dict[str, float] = {}

    if missing_indices:
        ind_all_t1: dict[str, float] = {}
        if use_nse_quote and any(k != "SENSEX" for k, _ in missing_indices):
            ind_all_t1 = _fetch_nse_ind_close_all_t1(target_t1)

        after_ind_all: list[tuple[str, str]] = []
        for key, yf_tk in missing_indices:
            val = ind_all_t1.get(key, 0.0)
            if val > 0:
                resolved_idx[key] = val
            else:
                after_ind_all.append((key, yf_tk))

        nse_quotes = dict(nse_settled)
        if (
            after_ind_all
            and use_nse_quote
            and fetch_live_all_indices
            and any(k not in nse_quotes or nse_quotes[k][1] <= 0 for k, _ in after_ind_all)
        ):
            live_quotes = _fetch_nse_all_indices_quotes(session_dt, require_settled_close=False)
            for k, pair in live_quotes.items():
                if pair[1] > 0:
                    nse_quotes[k] = pair

        after_nse_quote: list[tuple[str, str]] = []
        for key, yf_tk in after_ind_all:
            pair = nse_quotes.get(key)
            if pair and pair[1] > 0:
                resolved_idx[key] = pair[1]
            else:
                after_nse_quote.append((key, yf_tk))

        still_missing_idx: list[tuple[str, str]] = []
        for key, yf_tk in after_nse_quote:
            df_1d = _extract_ticker_df(batch_1d, yf_tk)
            yf_pc, _ = _extract_1d_baseline(df_1d, session_dt, expected_prev_dt=target_t1)
            if yf_pc > 0:
                resolved_idx[key] = round(yf_pc, 2)
            else:
                still_missing_idx.append((key, yf_tk))

        if still_missing_idx and allow_single_ticker_fallback:
            with ThreadPoolExecutor(max_workers=min(6, len(still_missing_idx))) as pool:
                futs = {
                    pool.submit(
                        _fetch_single_ticker_t1_close,
                        tk,
                        target_t1,
                        session_dt,
                        allow_fast_info,
                    ): (key, tk)
                    for key, tk in still_missing_idx
                }
                for fut, (key, tk) in futs.items():
                    val = fut.result()
                    if val > 0:
                        resolved_idx[key] = val

        for key, yf_tk in still_missing_idx:
            if key not in resolved_idx:
                val = _extract_5m_day_close(_extract_ticker_df(batch_5m, yf_tk), target_t1)
                if val > 0:
                    resolved_idx[key] = val

    if missing_stocks:
        nse_eq = (
            _fetch_nse_equity_prev_closes(session_dt, {sym for sym, _ in missing_stocks})
            if use_nse_quote
            else {}
        )
        still_missing_stk: list[tuple[str, str]] = []
        for sym, yf_tk in missing_stocks:
            if nse_eq.get(sym, 0.0) > 0:
                resolved_stk[sym] = nse_eq[sym]
            else:
                still_missing_stk.append((sym, yf_tk))

        if still_missing_stk and allow_single_ticker_fallback:
            with ThreadPoolExecutor(max_workers=min(6, len(still_missing_stk))) as pool:
                futs = {
                    pool.submit(
                        _fetch_single_ticker_t1_close,
                        tk,
                        target_t1,
                        session_dt,
                        allow_fast_info,
                    ): (sym, tk)
                    for sym, tk in still_missing_stk
                }
                for fut, (sym, tk) in futs.items():
                    val = fut.result()
                    if val > 0:
                        resolved_stk[sym] = val

        for sym, yf_tk in still_missing_stk:
            if sym not in resolved_stk:
                val = _extract_5m_day_close(_extract_ticker_df(batch_5m, yf_tk), target_t1)
                if val > 0:
                    resolved_stk[sym] = val

    return resolved_idx, resolved_stk


def _assemble_intraday_pulse_from_frames(
    batch_5m: pd.DataFrame,
    batch_1d: pd.DataFrame,
    n50_weights: dict[str, float],
    eod_ctx: dict[str, dict[str, Any]],
    market_status: Any,
    session_state: Literal["LIVE", "SETTLING", "LAST_SESSION"],
    session_elapsed_pct: float,
    fetched_at_ist: str,
    now_ist_date: date | None = None,
    use_nse_settled_quote: bool = True,
    allow_single_ticker_fallback: bool = True,
) -> IntradayPulseResponse | None:
    """Compute full IntradayPulseResponse from batched 5m + 1d DataFrames and SQLite EOD context."""
    anchor_list = ["^NSEI", "^BSESN", "HDFCBANK.NS", "RELIANCE.NS", "INFY.NS"]
    session_dt = _pick_session_date(batch_5m, anchor_list)
    if session_dt is None:
        return None
    session_date_str = session_dt.isoformat()

    effective_state = session_state
    effective_market_status = market_status
    effective_elapsed_pct = session_elapsed_pct
    if now_ist_date is not None and session_dt < now_ist_date:
        # Handles unlisted exchange holidays: feed points to prior trading session
        effective_state = "LAST_SESSION"
        effective_market_status = "CLOSED"
        effective_elapsed_pct = 1.0

    latest_5m_ts = _pick_latest_5m_timestamp(batch_5m, anchor_list)
    if effective_state == "LAST_SESSION":
        data_timestamp_ist = "Settled Close (15:30 IST)"
        price_basis: Literal["intraday_5m", "settled_close", "eod_fallback"] = "settled_close"
    elif effective_state == "SETTLING":
        ts_lbl = latest_5m_ts.strftime("%H:%M:%S IST") if latest_5m_ts is not None else "15:30:00 IST"
        data_timestamp_ist = f"Provisional {ts_lbl} (Settling)"
        price_basis = "intraday_5m"
    else:
        ts_lbl = latest_5m_ts.strftime("%H:%M:%S IST") if latest_5m_ts is not None else fetched_at_ist
        data_timestamp_ist = f"Feed {ts_lbl}"
        price_basis = "intraday_5m"

    nse_settled: dict[str, tuple[float, float]] = {}
    if effective_state == "LAST_SESSION" and use_nse_settled_quote:
        nse_settled = _fetch_nse_settled_all_indices(session_dt)

    # Resolve active Yahoo tickers and consensus T-1 trading date across Nifty 50 + SQLite
    stock_yf_tickers: dict[str, str] = {
        sym: _resolve_ticker_for_symbol(
            batch_5m, sym, STOCK_YF_ALIASES.get(sym, [f"{sym}.NS"])
        )
        for sym in n50_weights.keys()
    }
    target_t1 = _resolve_consensus_t1_date(
        session_dt=session_dt,
        batch_5m=batch_5m,
        batch_1d=batch_1d,
        stock_tickers=list(stock_yf_tickers.values()),
        eod_ctx=eod_ctx,
    )
    t1_str = target_t1.isoformat()

    # Pass 1: Resolve T-1 prev_close authoritatively from SQLite EOD
    # (cash_delivery; fo_bhavcopy + index_spot_daily + index_history; sector_rrg with duplicate guard).
    # Unresolved or suspect entries fall back to NSE ind_close_all CSV -> target_t1-validated batch_1d/5m.
    meta = eod_ctx.get("_META", {})
    idx_specs: list[tuple[str, str]] = [
        ("INDIAVIX", INDIA_VIX_TICKER),
        *[(sym, tk) for sym, tk in INTRADAY_INDEX_TICKERS.items()],
    ]
    idx_sec_prev: dict[str, float] = {}
    suspect_idx_sec: dict[str, float] = {}
    missing_idx_sec: list[tuple[str, str]] = []

    for key, yf_tk in idx_specs:
        sql_pc, suspect_pc = _resolve_sql_t1_with_suspicion(eod_ctx, key, target_t1, "index")
        if sql_pc > 0:
            idx_sec_prev[key] = sql_pc
        else:
            if suspect_pc > 0:
                suspect_idx_sec[key] = suspect_pc
            missing_idx_sec.append((key, yf_tk))

    if idx_sec_prev.get("BANKNIFTY", 0.0) > 0:
        idx_sec_prev["NIFTY BANK"] = idx_sec_prev["BANKNIFTY"]

    for sec, yf_tk in SECTOR_TICKERS.items():
        if sec in idx_sec_prev and idx_sec_prev[sec] > 0:
            continue
        sql_pc, suspect_pc = _resolve_sql_t1_with_suspicion(eod_ctx, sec, target_t1, "sector")
        if sql_pc > 0:
            idx_sec_prev[sec] = sql_pc
        else:
            if suspect_pc > 0:
                suspect_idx_sec[sec] = suspect_pc
            missing_idx_sec.append((sec, yf_tk))

    stock_prev: dict[str, float] = {}
    stock_avg_vol: dict[str, float] = {}
    stock_prev_sources: dict[str, str] = {}
    missing_stocks: list[tuple[str, str]] = []
    for sym, yf_tk in stock_yf_tickers.items():
        df_1d_stk = _extract_ticker_df(batch_1d, yf_tk)
        yf_pc, avg_20d_vol = _extract_1d_baseline(
            df_1d_stk, session_dt, expected_prev_dt=target_t1
        )
        stock_avg_vol[sym] = avg_20d_vol

        sql_pc = _get_sql_t1_close(eod_ctx, sym, target_t1, "cash")
        if sql_pc > 0:
            stock_prev[sym] = sql_pc
            stock_prev_sources[sym] = "cash_delivery"
        elif yf_pc > 0:
            stock_prev[sym] = round(yf_pc, 2)
            stock_prev_sources[sym] = "yfinance_1d"
        else:
            missing_stocks.append((sym, yf_tk))

    if missing_idx_sec or missing_stocks:
        allow_fast_info = (
            effective_state == "LIVE"
            and now_ist_date is not None
            and session_dt == now_ist_date
        )
        fb_idx, fb_stk = _resolve_missing_t1_fallbacks(
            missing_indices=missing_idx_sec,
            missing_stocks=missing_stocks,
            batch_5m=batch_5m,
            batch_1d=batch_1d,
            session_dt=session_dt,
            target_t1=target_t1,
            nse_settled=nse_settled,
            use_nse_quote=use_nse_settled_quote,
            allow_single_ticker_fallback=allow_single_ticker_fallback,
            allow_fast_info=allow_fast_info,
            fetch_live_all_indices=(effective_state != "LAST_SESSION"),
        )
        idx_sec_prev.update(fb_idx)
        for sym, val in fb_stk.items():
            stock_prev[sym] = val
            stock_prev_sources[sym] = "fallback_t1"

    for key, suspect_val in suspect_idx_sec.items():
        if idx_sec_prev.get(key, 0.0) <= 0 and suspect_val > 0:
            idx_sec_prev[key] = suspect_val

    if idx_sec_prev.get("BANKNIFTY", 0.0) > 0:
        idx_sec_prev["NIFTY BANK"] = idx_sec_prev["BANKNIFTY"]
    elif idx_sec_prev.get("NIFTY BANK", 0.0) > 0:
        idx_sec_prev["BANKNIFTY"] = idx_sec_prev["NIFTY BANK"]

    logger.info(
        "Intraday T-1 baseline resolved for session=%s (T-1=%s): stocks[cash_delivery=%d, yf_1d=%d, fallback=%d, unresolved=%d]",
        session_date_str,
        t1_str,
        sum(1 for v in stock_prev_sources.values() if v == "cash_delivery"),
        sum(1 for v in stock_prev_sources.values() if v == "yfinance_1d"),
        sum(1 for v in stock_prev_sources.values() if v == "fallback_t1"),
        len(stock_yf_tickers) - len(stock_prev),
    )

    # India VIX snapshot:
    # - LIVE / SETTLING: track intraday 5m VIX anchored to authoritative T-1 index_history close
    # - LAST_SESSION: match settled EOD VIX when SQLite is caught up; otherwise use official settled VIX (NSE/1d), NOT 5m candle
    vix_val = float(meta.get("vix_val") or 15.0)
    vix_chg_pct = float(meta.get("vix_chg") or 0.0)
    settled_ref_dt = str(meta.get("cash_date") or meta.get("fo_date") or "")
    vix_df_5m = _extract_ticker_df(batch_5m, INDIA_VIX_TICKER)
    vix_5m, _ = _slice_latest_5m_day(vix_df_5m, target_dt=session_dt)
    vix_df_1d = _extract_ticker_df(batch_1d, INDIA_VIX_TICKER)
    vix_prev = idx_sec_prev.get("INDIAVIX", 0.0)

    if effective_state in ("LIVE", "SETTLING"):
        live_vix = 0.0
        if not vix_5m.empty:
            cand_v = float(vix_5m["Close"].iloc[-1])
            if math.isfinite(cand_v) and cand_v > 0:
                live_vix = cand_v
        if live_vix <= 0:
            _, _, vix_1d_c, _ = _extract_1d_session_bar(vix_df_1d, session_dt)
            if vix_1d_c > 0:
                live_vix = vix_1d_c
        if live_vix > 0:
            vix_val = round(live_vix, 2)
            if vix_prev > 0:
                vix_chg_pct = round(((vix_val - vix_prev) / vix_prev) * 100.0, 2)
    else:
        if settled_ref_dt and session_date_str <= settled_ref_dt:
            # SQLite EOD already settled for this session -> exact Navbar/EOD parity
            pass
        else:
            nse_vix = nse_settled.get("INDIAVIX")
            vix_1d_close, vix_1d_prev = _extract_1d_settled_close(
                vix_df_1d, session_dt, expected_prev_dt=target_t1
            )
            if nse_vix and nse_vix[0] > 0:
                vix_val = nse_vix[0]
                prev_ref = vix_prev if vix_prev > 0 else nse_vix[1]
                if prev_ref > 0:
                    vix_chg_pct = round(((vix_val - prev_ref) / prev_ref) * 100.0, 2)
            elif vix_1d_close > 0:
                vix_val = vix_1d_close
                prev_ref = vix_prev if vix_prev > 0 else vix_1d_prev
                if prev_ref > 0:
                    vix_chg_pct = round(((vix_val - prev_ref) / prev_ref) * 100.0, 2)
            elif not vix_5m.empty:
                live_vix = float(vix_5m["Close"].iloc[-1])
                if math.isfinite(live_vix) and live_vix > 0:
                    vix_val = round(live_vix, 2)
                    if vix_prev > 0:
                        vix_chg_pct = round(((vix_val - vix_prev) / vix_prev) * 100.0, 2)

    # 4 Indices (NIFTY, BANKNIFTY, FINNIFTY, SENSEX)
    indices_cards: list[IntradayIndexCard] = []
    nifty_prev_close = 0.0
    nifty_chg_pct = 0.0
    banknifty_ltp = 0.0
    index_quote_sources: dict[str, str] = {}

    for idx_sym, yf_tk in INTRADAY_INDEX_TICKERS.items():
        day_df, idx_dt = _slice_latest_5m_day(
            _extract_ticker_df(batch_5m, yf_tk), target_dt=session_dt
        )
        df_1d_idx = _extract_ticker_df(batch_1d, yf_tk)
        prev_c = idx_sec_prev.get(idx_sym, 0.0)
        ctx = eod_ctx.get(idx_sym, {})
        idx_closes_map = ctx.get("index_closes") if isinstance(ctx.get("index_closes"), dict) else {}
        fo_closes_map = ctx.get("fo_index_closes") if isinstance(ctx.get("fo_index_closes"), dict) else {}
        spot_closes_map = ctx.get("spot_index_closes") if isinstance(ctx.get("spot_index_closes"), dict) else {}

        if day_df.empty:
            orb_high = None
            orb_low = None
        else:
            orb_high, orb_low = _extract_15m_orb(day_df)

        ltp = 0.0
        if effective_state == "LAST_SESSION":
            nse_pair = nse_settled.get(idx_sym)
            raw_idx_sess = float(idx_closes_map.get(session_date_str) or 0.0)
            if raw_idx_sess > 0 and _is_duplicate_prior_close(idx_closes_map, session_date_str, raw_idx_sess):
                raw_idx_sess = 0.0
            sql_sess_close = float(
                fo_closes_map.get(session_date_str)
                or spot_closes_map.get(session_date_str)
                or raw_idx_sess
                or 0.0
            )
            yf_1d_close, yf_1d_prev = _extract_1d_settled_close(
                df_1d_idx, session_dt, expected_prev_dt=target_t1
            )
            if nse_pair and nse_pair[0] > 0:
                ltp, nse_prev = nse_pair
                if prev_c <= 0 and nse_prev > 0:
                    prev_c = nse_prev
                index_quote_sources[idx_sym] = "nse_allIndices"
            elif sql_sess_close > 0:
                ltp = sql_sess_close
                index_quote_sources[idx_sym] = "sqlite_eod"
            elif yf_1d_close > 0:
                ltp = yf_1d_close
                if prev_c <= 0 and yf_1d_prev > 0:
                    prev_c = yf_1d_prev
                index_quote_sources[idx_sym] = "yfinance_1d"
            elif not day_df.empty:
                ltp = round(float(day_df["Close"].iloc[-1]), 2)
                index_quote_sources[idx_sym] = "yfinance_5m_fallback"
        else:
            if not day_df.empty:
                ltp = round(float(day_df["Close"].iloc[-1]), 2)
                index_quote_sources[idx_sym] = "yfinance_5m"
            else:
                _, _, bar_c, _ = _extract_1d_session_bar(df_1d_idx, session_dt)
                if bar_c > 0:
                    ltp = bar_c
                    index_quote_sources[idx_sym] = "yfinance_1d"
                elif prev_c > 0:
                    ltp = prev_c
                    index_quote_sources[idx_sym] = "t1_baseline"

        if prev_c <= 0:
            prev_c = ltp

        if ltp <= 0:
            continue
        ltp = round(ltp, 2)
        prev_c = round(prev_c if prev_c > 0 else ltp, 2)
        chg_pts = round(ltp - prev_c, 2)
        chg_pct = round(((ltp - prev_c) / prev_c) * 100.0, 2) if prev_c > 0 else 0.0

        if idx_sym == "NIFTY":
            nifty_prev_close = prev_c
            nifty_chg_pct = chg_pct
        elif idx_sym == "BANKNIFTY":
            banknifty_ltp = ltp
            idx_sec_prev["BANKNIFTY"] = prev_c
            idx_sec_prev["NIFTY BANK"] = prev_c

        if orb_high is not None and ltp > orb_high:
            orb_status = "ORB High"
        elif orb_low is not None and ltp < orb_low:
            orb_status = "ORB Low"
        else:
            orb_status = "Inside ORB"

        if yf_tk == "^NSEI":
            logger.info(
                "Intraday index %s (%s) [%s/%s]: %d 5m bars on %s | LTP=%.2f (prev=%.2f, %+.2f%%) | ORB=[%s, %s] (%s)",
                idx_sym,
                yf_tk,
                effective_state,
                index_quote_sources.get(idx_sym, "unknown"),
                len(day_df),
                idx_dt or session_dt,
                ltp,
                prev_c,
                chg_pct,
                orb_high,
                orb_low,
                orb_status,
            )

        iv = float(ctx.get("atm_iv") or vix_val)
        daily_sigma_pct = round(iv / math.sqrt(252.0), 2)
        sigma_pts = prev_c * (daily_sigma_pct / 100.0)
        upper_1sigma = round(prev_c * (1.0 + daily_sigma_pct / 100.0), 2)
        lower_1sigma = round(prev_c * (1.0 - daily_sigma_pct / 100.0), 2)
        sigma_mult = round((ltp - prev_c) / sigma_pts, 2) if sigma_pts > 0 else 0.0

        cw = ctx.get("call_wall")
        pw = ctx.get("put_wall")
        mp = ctx.get("max_pain")
        w_status, cw_dist, pw_dist = _compute_wall_status(ltp, cw, pw)

        indices_cards.append(
            IntradayIndexCard(
                symbol=idx_sym,
                ltp=ltp,
                prev_close=prev_c,
                chg_pts=chg_pts,
                chg_pct=chg_pct,
                orb_high=orb_high,
                orb_low=orb_low,
                orb_status=orb_status,  # type: ignore[arg-type]
                atm_iv=round(iv, 2),
                daily_sigma_pct=daily_sigma_pct,
                upper_1sigma=upper_1sigma,
                lower_1sigma=lower_1sigma,
                sigma_multiple=sigma_mult,
                call_wall=cw,
                put_wall=pw,
                max_pain=mp,
                call_wall_dist_pct=cw_dist,
                put_wall_dist_pct=pw_dist,
                wall_status=w_status,
            )
        )

    # 8 Core Sectoral Indices
    sector_items: list[IntradaySectorItem] = []
    sector_closes_meta = meta.get("sector_closes") or {}
    for sec_name, yf_tk in SECTOR_TICKERS.items():
        day_df, _ = _slice_latest_5m_day(
            _extract_ticker_df(batch_5m, yf_tk), target_dt=session_dt
        )
        df_1d_sec = _extract_ticker_df(batch_1d, yf_tk)
        prev_c = idx_sec_prev.get(sec_name, 0.0)
        ltp = 0.0
        if effective_state == "LAST_SESSION":
            nse_sec = nse_settled.get(sec_name)
            sec_map = sector_closes_meta.get(sec_name, {})
            sql_sec_close = float(sec_map.get(session_date_str) or 0.0)
            if sql_sec_close > 0 and _is_duplicate_prior_close(sec_map, session_date_str, sql_sec_close):
                sql_sec_close = 0.0
            yf_1d_close, yf_1d_prev = _extract_1d_settled_close(
                df_1d_sec, session_dt, expected_prev_dt=target_t1
            )
            if nse_sec and nse_sec[0] > 0:
                ltp, nse_prev = nse_sec
                if prev_c <= 0 and nse_prev > 0:
                    prev_c = nse_prev
            elif sql_sec_close > 0:
                ltp = sql_sec_close
            elif yf_1d_close > 0:
                ltp = yf_1d_close
                if prev_c <= 0 and yf_1d_prev > 0:
                    prev_c = yf_1d_prev
            elif not day_df.empty:
                ltp = round(float(day_df["Close"].iloc[-1]), 2)
        elif not day_df.empty:
            ltp = round(float(day_df["Close"].iloc[-1]), 2)
        else:
            _, _, bar_c, _ = _extract_1d_session_bar(df_1d_sec, session_dt)
            if bar_c > 0:
                ltp = bar_c

        if sec_name == "NIFTY BANK" and banknifty_ltp > 0:
            ltp = banknifty_ltp

        if ltp <= 0 or prev_c <= 0:
            continue
        ltp = round(ltp, 2)
        chg_pct = round(((ltp - prev_c) / prev_c) * 100.0, 2)
        sector_items.append(IntradaySectorItem(name=sec_name, ltp=ltp, chg_pct=chg_pct))
    sector_items.sort(key=lambda s: s.chg_pct, reverse=True)

    # Nifty 50 Constituents (Liquidity, ORB, VWAP, RVOL, Contributors, EOD Wall Fusion)
    if nifty_prev_close <= 0:
        nifty_prev_close = 25600.0

    stocks: list[IntradayScannerStock] = []
    contribs: list[NiftyContributorItem] = []

    for sym, weight_pct in n50_weights.items():
        yf_tk = stock_yf_tickers[sym]
        day_df, stk_dt = _slice_latest_5m_day(
            _extract_ticker_df(batch_5m, yf_tk), target_dt=session_dt
        )
        df_1d_stk = _extract_ticker_df(batch_1d, yf_tk)
        prev_c = stock_prev.get(sym, 0.0)
        avg_20d_vol = stock_avg_vol.get(sym, 0.0)
        latest_1d_vol = _extract_1d_session_volume(df_1d_stk, session_dt)
        ctx = eod_ctx.get(sym, {})
        if avg_20d_vol <= 0:
            avg_20d_vol = float(ctx.get("sql_avg_vol") or 0.0)

        if day_df.empty:
            bar_h, bar_l, bar_c, bar_v = _extract_1d_session_bar(df_1d_stk, session_dt)
            if bar_c <= 0:
                continue
            day_high, day_low = bar_h, bar_l
            cum_5m_vol = bar_v
            vwap = bar_c
            ltp_5m = bar_c
            orb_high = None
            orb_low = None
            orb_status: Literal[
                "ORB High Breakout",
                "ORB Low Breakdown",
                "Above ORB",
                "Below ORB",
                "Inside ORB",
            ] = "Inside ORB"
        else:
            day_high = round(float(day_df["High"].max()), 2)
            day_low = round(float(day_df["Low"].min()), 2)
            vols = pd.to_numeric(day_df["Volume"], errors="coerce").fillna(0.0).clip(lower=0.0)
            cum_5m_vol = int(round(float(vols.sum())))
            ltp_5m = round(float(day_df["Close"].iloc[-1]), 2)
            if cum_5m_vol > 0:
                close_s = pd.to_numeric(day_df["Close"], errors="coerce")
                high_s = pd.to_numeric(day_df["High"], errors="coerce").fillna(close_s)
                low_s = pd.to_numeric(day_df["Low"], errors="coerce").fillna(close_s)
                typical_px = (high_s + low_s + close_s) / 3.0
                vwap_val = float((typical_px * vols).sum() / vols.sum())
                vwap = round(vwap_val, 2) if math.isfinite(vwap_val) and vwap_val > 0 else ltp_5m
            else:
                vwap = ltp_5m
            orb_high, orb_low = _extract_15m_orb(day_df)
            orb_status = "Inside ORB"

        cash_closes_map = ctx.get("cash_closes") if isinstance(ctx.get("cash_closes"), dict) else {}
        if effective_state == "LAST_SESSION":
            sql_sess_stk = float(cash_closes_map.get(session_date_str) or 0.0)
            settled_stk_close, settled_stk_prev = _extract_1d_settled_close(
                df_1d_stk, session_dt, expected_prev_dt=target_t1
            )
            if sql_sess_stk > 0:
                ltp = round(sql_sess_stk, 2)
            elif settled_stk_close > 0:
                ltp = settled_stk_close
                if prev_c <= 0 and settled_stk_prev > 0:
                    prev_c = settled_stk_prev
            else:
                ltp = ltp_5m
        else:
            ltp = ltp_5m

        if ltp <= 0 or prev_c <= 0:
            continue
        prev_c = round(prev_c, 2)
        chg_pct = round(((ltp - prev_c) / prev_c) * 100.0, 2)
        vwap_dist_pct = round(((ltp - vwap) / vwap) * 100.0, 2) if vwap > 0 else 0.0
        effective_vol = max(cum_5m_vol, latest_1d_vol)
        turnover_cr = round((effective_vol * vwap) / 1e7, 2)

        rvol: float | None = None
        if avg_20d_vol > 0 and effective_elapsed_pct > 0:
            rvol = round(effective_vol / (avg_20d_vol * effective_elapsed_pct), 2)

        if orb_high is not None and orb_low is not None:
            if ltp > orb_high and ltp >= vwap:
                orb_status = "ORB High Breakout"
            elif ltp < orb_low and ltp <= vwap:
                orb_status = "ORB Low Breakdown"
            elif ltp > orb_high:
                orb_status = "Above ORB"
            elif ltp < orb_low:
                orb_status = "Below ORB"
            else:
                orb_status = "Inside ORB"

        if yf_tk == "HDFCBANK.NS":
            logger.info(
                "Intraday 5m parsed %s (%s): %d bars on %s | LTP=%.2f | VWAP=%.2f (%.2f%%) | ORB=[%s, %s] (%s)",
                sym,
                yf_tk,
                len(day_df),
                stk_dt or session_dt,
                ltp,
                vwap,
                vwap_dist_pct,
                orb_high,
                orb_low,
                orb_status,
            )

        cw = ctx.get("call_wall")
        pw = ctx.get("put_wall")
        w_status, _, _ = _compute_wall_status(ltp, cw, pw)

        raw_iv = ctx.get("atm_iv")
        eff_iv = float(raw_iv) if raw_iv and float(raw_iv) > 0 else vix_val
        daily_sigma = eff_iv / math.sqrt(252.0)
        sigma_pts = prev_c * (daily_sigma / 100.0)
        sigma_mult = round((ltp - prev_c) / sigma_pts, 2) if sigma_pts > 0 else None
        past_1sigma = sigma_mult is not None and abs(sigma_mult) >= 1.0

        sector = HEATMAP_SECTOR_MAP.get(sym, "Others")

        stocks.append(
            IntradayScannerStock(
                symbol=sym,
                sector=sector,
                ltp=ltp,
                prev_close=prev_c,
                chg_pct=chg_pct,
                day_high=day_high,
                day_low=day_low,
                cum_volume=effective_vol,
                vwap=vwap,
                vwap_dist_pct=vwap_dist_pct,
                turnover_cr=turnover_cr,
                rvol=rvol,
                orb_high=orb_high,
                orb_low=orb_low,
                orb_status=orb_status,  # type: ignore[arg-type]
                call_wall=cw,
                put_wall=pw,
                wall_status=w_status,
                atm_iv=round(float(raw_iv), 2) if raw_iv else None,
                sigma_multiple=sigma_mult,
                past_1sigma=past_1sigma,
            )
        )

        pts = round((nifty_prev_close * (weight_pct / 100.0)) * (chg_pct / 100.0), 2)
        contribs.append(
            NiftyContributorItem(
                symbol=sym,
                sector=sector,
                ltp=ltp,
                chg_pct=chg_pct,
                weight_pct=round(weight_pct, 2),
                points=pts,
            )
        )

    if len(stocks) < 5:
        return None

    stocks.sort(key=lambda s: s.turnover_cr, reverse=True)
    top_drivers = sorted(
        [c for c in contribs if c.points > 0], key=lambda c: c.points, reverse=True
    )[:6]
    top_drags = sorted(
        [c for c in contribs if c.points < 0], key=lambda c: c.points
    )[:6]

    breadth = IntradayBreadth(
        advancers=sum(1 for s in stocks if s.chg_pct > 0),
        decliners=sum(1 for s in stocks if s.chg_pct < 0),
        unchanged=sum(1 for s in stocks if s.chg_pct == 0),
        total=len(stocks),
    )

    return IntradayPulseResponse(
        market_status=effective_market_status,
        session_state=effective_state,
        session_date=session_date_str,
        last_updated_ist=data_timestamp_ist,
        data_timestamp_ist=data_timestamp_ist,
        fetched_at_ist=fetched_at_ist,
        price_basis=price_basis,
        session_elapsed_pct=round(effective_elapsed_pct, 4),
        cache_ttl_sec=int(CACHE_TTL_SEC),
        data_source="yfinance",
        india_vix_value=round(vix_val, 2),
        india_vix_chg_pct=round(vix_chg_pct, 2),
        breadth=breadth,
        nifty_vix_regime=_classify_nifty_vix_regime(nifty_chg_pct, vix_chg_pct, vix_val),
        indices=indices_cards,
        top_drivers=top_drivers,
        top_drags=top_drags,
        sectors=sector_items,
        stocks=stocks,
    )


def _build_intraday_pulse_sync(
    now_ist_override: datetime | None = None,
    use_nse_settled_quote: bool = True,
) -> IntradayPulseResponse:
    """Execute the 2 batched yfinance downloads, fuse with settled EOD SQLite context, or fall back cleanly."""
    now_ist = now_ist_override or datetime.now(IST)
    session_state = get_ist_session_state(now_ist)
    market_status, session_elapsed_pct = get_ist_market_status(now_ist)
    fetched_at_ist = now_ist.strftime("%H:%M:%S IST")

    n50_weights, _ = get_nifty50_weights_map()
    if not n50_weights:
        n50_weights = dict(STATIC_NIFTY50_WEIGHTS)

    stock_syms = sorted(n50_weights.keys())
    eod_ctx = _load_settled_eod_context(stock_syms)

    # Deduplicated ticker list: 4 indices + VIX + 8 sectors + 50 Nifty stocks (+ aliases)
    raw_tickers: list[str] = [
        *INTRADAY_INDEX_TICKERS.values(),
        INDIA_VIX_TICKER,
        *SECTOR_TICKERS.values(),
    ]
    for sym in stock_syms:
        for tk in STOCK_YF_ALIASES.get(sym, [f"{sym}.NS"]):
            raw_tickers.append(tk)

    all_tickers = list(dict.fromkeys(raw_tickers))

    try:
        batch_5m = yf.download(
            all_tickers,
            period="5d",
            interval="5m",
            group_by="ticker",
            progress=False,
            threads=True,
            auto_adjust=False,
        )
        if batch_5m is not None and not batch_5m.empty:
            batch_1d = yf.download(
                all_tickers,
                period="1mo",
                interval="1d",
                group_by="ticker",
                progress=False,
                threads=True,
                auto_adjust=False,
            )
            payload = _assemble_intraday_pulse_from_frames(
                batch_5m=batch_5m,
                batch_1d=batch_1d,
                n50_weights=n50_weights,
                eod_ctx=eod_ctx,
                market_status=market_status,
                session_state=session_state,
                session_elapsed_pct=session_elapsed_pct,
                fetched_at_ist=fetched_at_ist,
                now_ist_date=now_ist.date(),
                use_nse_settled_quote=use_nse_settled_quote,
            )
            if payload is not None:
                return payload
    except Exception as exc:
        logger.warning("Intraday yfinance batch failed (%s); using settled EOD fallback.", exc)

    return _build_eod_fallback_pulse(
        n50_weights=n50_weights,
        eod_ctx=eod_ctx,
        market_status=market_status,
        session_state="LAST_SESSION",
        session_elapsed_pct=session_elapsed_pct,
        fetched_at_ist=fetched_at_ist,
    )


async def get_intraday_pulse(force_refresh: bool = False) -> IntradayPulseResponse:
    """Return cached intraday pulse (180s TTL, 30s force-refresh cooldown, single-flight lock)."""
    global _PULSE_CACHE, _LAST_FORCE_REFRESH_TS

    now = time.monotonic()
    if _PULSE_CACHE is not None:
        cached_at, cached_payload = _PULSE_CACHE
        if force_refresh:
            if (now - _LAST_FORCE_REFRESH_TS) < FORCE_COOLDOWN_SEC:
                return cached_payload
        elif (now - cached_at) < CACHE_TTL_SEC:
            return cached_payload

    async with _PULSE_LOCK:
        now_locked = time.monotonic()
        if _PULSE_CACHE is not None:
            cached_at, cached_payload = _PULSE_CACHE
            if force_refresh:
                if (now_locked - _LAST_FORCE_REFRESH_TS) < FORCE_COOLDOWN_SEC:
                    return cached_payload
            elif (now_locked - cached_at) < CACHE_TTL_SEC:
                return cached_payload

        payload = await asyncio.to_thread(_build_intraday_pulse_sync)
        finished_at = time.monotonic()
        _PULSE_CACHE = (finished_at, payload)
        if force_refresh:
            _LAST_FORCE_REFRESH_TS = finished_at
        return payload
