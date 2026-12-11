import csv
import io
import logging
import math
import os
import threading
import time
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any
from urllib.parse import quote
from zoneinfo import ZoneInfo

import httpx
import pandas as pd
import yfinance as yf

from app.db.database import get_connection, init_db
from app.services.eod_cache import invalidate_all_caches, warm_eod_cache
from app.services.iv_engine import (
    extract_daily_benchmark_ivs,
    prune_and_export_iv_history,
)
from app.services.weight_constants import (
    STATIC_NIFTY50_WEIGHTS,
    STATIC_SECTOR_WEIGHTS,
)

logger = logging.getLogger(__name__)

IST = ZoneInfo("Asia/Kolkata")

CHROME_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate",
    "Connection": "keep-alive",
}

NSE_REQUEST_PAUSE_SEC = 1.2
RETRYABLE_STATUS_CODES = {403, 408, 425, 429, 500, 502, 503, 504}

SECTOR_TICKERS: dict[str, str] = {
    "NIFTY BANK": "^NSEBANK",
    "NIFTY IT": "^CNXIT",
    "NIFTY PHARMA": "^CNXPHARMA",
    "NIFTY AUTO": "^CNXAUTO",
    "NIFTY METAL": "^CNXMETAL",
    "NIFTY FMCG": "^CNXFMCG",
    "NIFTY ENERGY": "^CNXENERGY",
    "NIFTY REALTY": "^CNXREALTY",
}

NSE_INDICES = {"NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCAPNIFTY"}
BSE_INDICES = {"SENSEX", "BANKEX"}

INDEX_YF_TICKERS: dict[str, str] = {
    "NIFTY": "^NSEI",
    "SENSEX": "^BSESN",
    "BANKNIFTY": "^NSEBANK",
    "FINNIFTY": "NIFTY_FIN_SERVICE.NS",
    "BANKEX": "BSE-BANK.BO",
}

NSE_IND_CLOSE_INDEX_MAP: dict[str, str] = {
    "NIFTY 50": "NIFTY",
    "NIFTY BANK": "BANKNIFTY",
    "NIFTY FINANCIAL SERVICES": "FINNIFTY",
    "NIFTY MIDCAP SELECT": "MIDCAPNIFTY",
    "INDIA VIX": "INDIAVIX",
}

SECTOR_NAMES_UPPER: dict[str, str] = {k.upper(): k for k in SECTOR_TICKERS.keys()}

_SYNC_STATE_LOCK = threading.Lock()
_SYNC_LOCK = threading.Lock()
_SYNC_IN_PROGRESS = False
_LAST_SYNC_COMPLETED_MONO: float | None = None
_LAST_SYNC_SUCCEEDED: bool | None = None
_LAST_SYNC_ERROR: str | None = None
_LAST_SYNC_SUMMARY: dict[str, Any] | None = None


@dataclass
class SyncSummary:
    market_date: str
    cash_days_synced: int
    cash_rows_total: int
    participant_dates_synced: int
    fii_dii_cash_rows: int
    nse_fo_symbols: int
    nse_fo_contracts: int
    bse_fo_symbols: int
    bse_fo_contracts: int
    sector_rrg_rows: int
    warnings: list[str]
    previous_date: str | None = None
    sources_succeeded: list[str] = field(default_factory=list)
    sources_failed: list[str] = field(default_factory=list)
    error_summary: str | None = None
    last_sync_attempt_ist: str = ""
    fo_dates_synced: list[str] = field(default_factory=list)


def is_sync_running() -> bool:
    with _SYNC_STATE_LOCK:
        return _SYNC_IN_PROGRESS


def get_last_sync_succeeded() -> bool | None:
    with _SYNC_STATE_LOCK:
        return _LAST_SYNC_SUCCEEDED


def get_last_sync_error() -> str | None:
    with _SYNC_STATE_LOCK:
        return _LAST_SYNC_ERROR


def get_last_sync_summary() -> dict[str, Any] | None:
    with _SYNC_STATE_LOCK:
        return dict(_LAST_SYNC_SUMMARY) if _LAST_SYNC_SUMMARY else None


def has_market_data() -> bool:
    """Return True when SQLite already holds settled Cash and F&O rows."""
    try:
        with get_connection() as conn:
            has_cash = conn.execute("SELECT 1 FROM cash_delivery LIMIT 1").fetchone()
            has_fo = conn.execute("SELECT 1 FROM fo_contracts LIMIT 1").fetchone()
        return bool(has_cash and has_fo)
    except Exception:
        return False


def try_reserve_sync_slot(
    respect_cooldown: bool = True,
) -> tuple[bool, str, str, int]:
    """Atomically reserve an exchange sync slot respecting lock and cooldown."""
    global _SYNC_IN_PROGRESS
    cooldown_sec = max(0, int(os.getenv("SYNC_COOLDOWN_SECONDS", "300")))
    with _SYNC_STATE_LOCK:
        if _SYNC_IN_PROGRESS:
            return (
                False,
                "already_running",
                "Exchange sync is already in progress.",
                0,
            )
        if respect_cooldown and cooldown_sec > 0 and _LAST_SYNC_COMPLETED_MONO is not None:
            elapsed = time.monotonic() - _LAST_SYNC_COMPLETED_MONO
            if elapsed < cooldown_sec:
                remaining = max(1, int(math.ceil(cooldown_sec - elapsed)))
                return (
                    False,
                    "cooldown",
                    f"Sync cooldown active. Try again in {remaining}s.",
                    remaining,
                )
        _SYNC_IN_PROGRESS = True
        return (
            True,
            "started",
            "NSE/BSE EOD data sync started in background.",
            0,
        )


def _clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    df.columns = [str(c).strip() for c in df.columns]
    for col in df.select_dtypes(include=["object", "string"]).columns:
        df[col] = df[col].astype(str).str.strip()
    return df


def _parse_sec_bhavdata(
    csv_text: str, expected_date: date
) -> pd.DataFrame | None:
    df = pd.read_csv(io.StringIO(csv_text), low_memory=False)
    df = _clean_dataframe(df)
    if "SERIES" not in df.columns or "DATE1" not in df.columns:
        return None

    eq_df = df[df["SERIES"] == "EQ"].copy()
    if eq_df.empty:
        return None

    sample_date_str = str(eq_df["DATE1"].iloc[0]).strip()
    try:
        actual_date = datetime.strptime(sample_date_str, "%d-%b-%Y").date()
    except ValueError:
        return None

    if actual_date != expected_date:
        return None

    for col in ["PREV_CLOSE", "CLOSE_PRICE", "DELIV_PER"]:
        eq_df[col] = pd.to_numeric(eq_df[col], errors="coerce").fillna(0.0)
    for col in ["TTL_TRD_QNTY", "DELIV_QTY"]:
        eq_df[col] = (
            pd.to_numeric(eq_df[col], errors="coerce").fillna(0).astype(int)
        )

    eq_df["trade_date"] = expected_date.isoformat()
    eq_df = eq_df.drop_duplicates(subset=["trade_date", "SYMBOL"])
    return eq_df


def _warmup_nse_session(client: httpx.Client) -> None:
    """Warm up NSE session cookies before hitting NSE API or archive endpoints."""
    warmup_urls = (
        "https://www.nseindia.com",
        "https://www.nseindia.com/market-data/live-equity-market",
    )
    for url in warmup_urls:
        try:
            resp = client.get(url, timeout=10.0)
            logger.info(
                "NSE cookie warmup GET %s -> HTTP %s (cookies=%d)",
                url,
                resp.status_code,
                len(client.cookies),
            )
            if resp.status_code == 200:
                time.sleep(0.4)
        except Exception as exc:
            logger.warning("NSE cookie warmup GET %s failed: %s", url, exc)


def _http_get_with_retry(
    client: httpx.Client,
    url: str,
    label: str,
    max_retries: int = 3,
    extra_headers: dict[str, str] | None = None,
    warmup_on_403: bool = False,
) -> httpx.Response | None:
    """GET URL with structured logging and exponential backoff for transient / WAF responses."""
    last_exc: Exception | None = None
    last_status: int | None = None
    for attempt in range(1, max_retries + 1):
        try:
            resp = client.get(url, headers=extra_headers)
            last_status = resp.status_code
            if resp.status_code == 200:
                logger.info(
                    "Fetch OK [%s] url=%s status=200 bytes=%d attempt=%d",
                    label,
                    url,
                    len(resp.content),
                    attempt,
                )
                return resp
            if resp.status_code in (400, 404):
                logger.info(
                    "Fetch MISS [%s] url=%s status=%d attempt=%d",
                    label,
                    url,
                    resp.status_code,
                    attempt,
                )
                return resp
            logger.warning(
                "Fetch RETRYABLE [%s] url=%s status=%d attempt=%d/%d",
                label,
                url,
                resp.status_code,
                attempt,
                max_retries,
            )
            if resp.status_code == 403 and warmup_on_403 and attempt == 1:
                _warmup_nse_session(client)
        except Exception as exc:
            last_exc = exc
            logger.warning(
                "Fetch ERROR [%s] url=%s attempt=%d/%d exc=%s",
                label,
                url,
                attempt,
                max_retries,
                exc,
            )

        if attempt < max_retries:
            backoff = min(8.0, 1.5 * (2 ** (attempt - 1)))
            time.sleep(backoff)

    logger.error(
        "Fetch FAILED [%s] url=%s last_status=%s last_exc=%s",
        label,
        url,
        last_status,
        last_exc,
    )
    return None


def _fetch_sec_bhavdata_for_date(
    client: httpx.Client, target_date: date
) -> pd.DataFrame | None:
    ddmmyyyy = target_date.strftime("%d%m%Y")
    url = (
        f"https://nsearchives.nseindia.com/products/content/"
        f"sec_bhavdata_full_{ddmmyyyy}.csv"
    )
    resp = _http_get_with_retry(
        client,
        url,
        label=f"cash_delivery:{target_date.isoformat()}",
        max_retries=3,
        warmup_on_403=True,
    )
    if resp is None or resp.status_code != 200 or not resp.text:
        return None
    parsed = _parse_sec_bhavdata(resp.text, target_date)
    if parsed is None or parsed.empty:
        logger.warning(
            "cash_delivery parse empty/date mismatch for %s (url=%s)",
            target_date.isoformat(),
            url,
        )
        return None
    logger.info(
        "Parsed cash_delivery [%s]: %d EQ rows",
        target_date.isoformat(),
        len(parsed),
    )
    return parsed


def _fetch_nse_fo_dataframe(
    client: httpx.Client, trade_date: date
) -> pd.DataFrame | None:
    yyyymmdd = trade_date.strftime("%Y%m%d")
    url = (
        f"https://nsearchives.nseindia.com/content/fo/"
        f"BhavCopy_NSE_FO_0_0_0_{yyyymmdd}_F_0000.csv.zip"
    )
    resp = _http_get_with_retry(
        client,
        url,
        label=f"nse_fo:{trade_date.isoformat()}",
        max_retries=3,
        warmup_on_403=True,
    )
    if resp is None or resp.status_code != 200 or not resp.content:
        return None
    try:
        with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
            csv_name = zf.namelist()[0]
            with zf.open(csv_name) as f:
                df = pd.read_csv(f, low_memory=False)
        return df
    except Exception as exc:
        logger.error(
            "Failed to unzip/parse NSE F&O Bhavcopy for %s (%s): %s",
            trade_date.isoformat(),
            url,
            exc,
        )
        return None


def _find_latest_trading_day(
    client: httpx.Client, start_date: date
) -> tuple[date, pd.DataFrame, pd.DataFrame]:
    """Locate the most recent trading day where BOTH cash delivery and NSE F&O Bhavcopy are published."""
    for offset in range(0, 11):
        candidate = start_date - timedelta(days=offset)
        if candidate.weekday() >= 5:
            continue
        cash_df = _fetch_sec_bhavdata_for_date(client, candidate)
        if cash_df is None or cash_df.empty:
            time.sleep(NSE_REQUEST_PAUSE_SEC)
            continue
        time.sleep(NSE_REQUEST_PAUSE_SEC)
        fo_df = _fetch_nse_fo_dataframe(client, candidate)
        if fo_df is not None and not fo_df.empty:
            logger.info(
                "Selected latest complete NSE trading session: %s (cash=%d rows, nse_fo=%d raw rows)",
                candidate.isoformat(),
                len(cash_df),
                len(fo_df),
            )
            return candidate, cash_df, fo_df
        logger.warning(
            "Cash Bhavcopy published for %s but NSE F&O Bhavcopy not available yet; checking prior session.",
            candidate.isoformat(),
        )
        time.sleep(NSE_REQUEST_PAUSE_SEC)
    raise RuntimeError(
        "Could not locate a complete NSE Cash + F&O trading session within the last 10 calendar days."
    )


def _store_cash_delivery(df: pd.DataFrame) -> int:
    rows = [
        (
            str(r["trade_date"]),
            str(r["SYMBOL"]),
            str(r["SERIES"]),
            float(r["PREV_CLOSE"]),
            float(r["CLOSE_PRICE"]),
            int(r["TTL_TRD_QNTY"]),
            int(r["DELIV_QTY"]),
            float(r["DELIV_PER"]),
        )
        for _, r in df.iterrows()
    ]
    with get_connection() as conn:
        conn.executemany(
            """
            INSERT OR REPLACE INTO cash_delivery (
                trade_date, symbol, series, prev_close, close_price,
                ttl_trd_qnty, deliv_qty, deliv_per
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
    return len(rows)


def _backfill_cash_delivery(
    client: httpx.Client,
    latest_date: date,
    latest_df: pd.DataFrame,
    target_days: int = 22,
) -> tuple[int, int, list[date]]:
    with get_connection() as conn:
        existing_dates = {
            row["trade_date"]
            for row in conn.execute(
                "SELECT DISTINCT trade_date FROM cash_delivery"
            ).fetchall()
        }

    days_synced = 0
    total_rows = 0
    trading_dates: list[date] = [latest_date]

    if latest_date.isoformat() not in existing_dates:
        total_rows += _store_cash_delivery(latest_df)
        days_synced += 1
        existing_dates.add(latest_date.isoformat())

    # Backfill up to target_days trading days
    for offset in range(1, 42):
        if len(trading_dates) >= target_days:
            break
        candidate = latest_date - timedelta(days=offset)
        if candidate.weekday() >= 5:
            continue
        iso = candidate.isoformat()
        if iso in existing_dates:
            trading_dates.append(candidate)
            continue

        time.sleep(NSE_REQUEST_PAUSE_SEC)
        df = _fetch_sec_bhavdata_for_date(client, candidate)
        if df is not None and not df.empty:
            total_rows += _store_cash_delivery(df)
            days_synced += 1
            trading_dates.append(candidate)
            existing_dates.add(iso)

    return days_synced, total_rows, sorted(trading_dates, reverse=True)


def _sync_participant_oi(
    client: httpx.Client, trading_dates: list[date], latest_date: date
) -> tuple[int, bool]:
    with get_connection() as conn:
        existing_dates = {
            str(r["trade_date"])
            for r in conn.execute(
                """
                SELECT trade_date
                FROM participant_oi
                GROUP BY trade_date
                HAVING COUNT(*) >= 4
                """
            ).fetchall()
        }

    today_ist = datetime.now(IST).date()
    synced_dates = 0
    for td in trading_dates[:23]:
        if td.weekday() >= 5 or td > today_ist:
            continue
        iso = td.isoformat()
        if iso in existing_dates:
            continue
        ddmmyyyy = td.strftime("%d%m%Y")
        url = (
            f"https://nsearchives.nseindia.com/content/nsccl/"
            f"fao_participant_oi_{ddmmyyyy}.csv"
        )
        time.sleep(NSE_REQUEST_PAUSE_SEC)
        try:
            resp = _http_get_with_retry(
                client,
                url,
                label=f"participant_oi:{iso}",
                max_retries=3,
                warmup_on_403=True,
            )
            if resp is None or resp.status_code != 200 or not resp.text:
                continue
            df = pd.read_csv(io.StringIO(resp.text), skiprows=1)
            df = _clean_dataframe(df)
            if "Client Type" not in df.columns:
                logger.warning("Participant OI missing 'Client Type' column for %s", iso)
                continue
            df = df[df["Client Type"].isin(["Client", "DII", "FII", "Pro"])].copy()
            if len(df) < 4:
                logger.warning("Participant OI returned <4 rows (%d) for %s", len(df), iso)
                continue

            num_cols = [
                "Future Index Long",
                "Future Index Short",
                "Future Stock Long",
                "Future Stock Short",
                "Option Index Call Long",
                "Option Index Call Short",
                "Option Index Put Long",
                "Option Index Put Short",
            ]
            for col in num_cols:
                df[col] = (
                    pd.to_numeric(df[col], errors="coerce")
                    .fillna(0)
                    .astype(int)
                )

            rows = [
                (
                    iso,
                    str(r["Client Type"]),
                    int(r["Future Index Long"]),
                    int(r["Future Index Short"]),
                    int(r["Future Stock Long"]),
                    int(r["Future Stock Short"]),
                    int(r["Option Index Call Long"]),
                    int(r["Option Index Call Short"]),
                    int(r["Option Index Put Long"]),
                    int(r["Option Index Put Short"]),
                )
                for _, r in df.iterrows()
            ]
            with get_connection() as conn:
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO participant_oi (
                        trade_date, client_type,
                        fut_idx_long, fut_idx_short,
                        fut_stk_long, fut_stk_short,
                        opt_idx_call_long, opt_idx_call_short,
                        opt_idx_put_long, opt_idx_put_short
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    rows,
                )
            existing_dates.add(iso)
            synced_dates += 1
            logger.info("Stored participant_oi [%s]: %d rows", iso, len(rows))
        except Exception as exc:
            logger.warning("Participant OI failed for %s: %s", td, exc)
    has_latest = latest_date.isoformat() in existing_dates
    return synced_dates, has_latest


def _sync_fii_dii_cash(client: httpx.Client) -> int:
    try:
        _warmup_nse_session(client)
        time.sleep(0.5)
        resp = _http_get_with_retry(
            client,
            "https://www.nseindia.com/api/fiidiiTradeReact",
            label="fii_dii_cash",
            max_retries=3,
            extra_headers={
                "Accept": "application/json, text/plain, */*",
                "Referer": "https://www.nseindia.com/reports/fii-dii",
            },
            warmup_on_403=True,
        )
        if resp is None or resp.status_code != 200:
            logger.warning(
                "fiidiiTradeReact unavailable (status=%s); skipping cash flows.",
                resp.status_code if resp is not None else "error",
            )
            return 0
        payload = resp.json()
        if not isinstance(payload, list):
            return 0

        rows = []
        for entry in payload:
            cat = str(entry.get("category", "")).strip()
            raw_date = str(entry.get("date", "")).strip()
            if not cat or not raw_date:
                continue
            try:
                parsed_dt = datetime.strptime(raw_date, "%d-%b-%Y").date()
            except ValueError:
                continue
            buy_val = float(entry.get("buyValue", 0) or 0)
            sell_val = float(entry.get("sellValue", 0) or 0)
            net_val = float(entry.get("netValue", 0) or 0)
            rows.append((parsed_dt.isoformat(), cat, buy_val, sell_val, net_val))

        if rows:
            with get_connection() as conn:
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO fii_dii_cash (
                        trade_date, category, buy_val, sell_val, net_val
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    rows,
                )
            logger.info("Stored fii_dii_cash [%s]: %d rows", rows[0][0], len(rows))
        return len(rows)
    except Exception as exc:
        logger.warning("FII/DII cash sync failed gracefully: %s", exc)
        return 0


def _ingest_udiff_fo(
    df: pd.DataFrame, trade_date: date, exchange: str
) -> tuple[int, int]:
    df = _clean_dataframe(df)
    required = {
        "TckrSymb",
        "FinInstrmTp",
        "XpryDt",
        "StrkPric",
        "OptnTp",
        "ClsPric",
        "UndrlygPric",
        "OpnIntrst",
        "ChngInOpnIntrst",
        "TtlTradgVol",
    }
    if not required.issubset(set(df.columns)):
        return 0, 0

    df = df[df["FinInstrmTp"].isin(["IDF", "IDO", "STF", "STO"])].copy()
    df["TckrSymb"] = df["TckrSymb"].replace({"MIDCPNIFTY": "MIDCAPNIFTY"})

    if exchange == "NSE":
        keep_mask = df["FinInstrmTp"].isin(["STF", "STO"]) | (
            df["FinInstrmTp"].isin(["IDF", "IDO"])
            & df["TckrSymb"].isin(NSE_INDICES)
        )
        df = df[keep_mask].copy()
    elif exchange == "BSE":
        df = df[
            df["FinInstrmTp"].isin(["IDF", "IDO"])
            & df["TckrSymb"].isin(BSE_INDICES)
        ].copy()

    if df.empty:
        return 0, 0

    for col in ["StrkPric", "ClsPric", "UndrlygPric"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    if "PrvsClsgPric" in df.columns:
        df["PrvsClsgPric"] = pd.to_numeric(
            df["PrvsClsgPric"], errors="coerce"
        ).fillna(0.0)
    else:
        df["PrvsClsgPric"] = 0.0

    for col in ["OpnIntrst", "ChngInOpnIntrst", "TtlTradgVol"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)

    # Keep ALL active expiries (Weekly, Monthly, Quarterly, Yearly) where OI > 0
    # (and keep active futures contracts with OI > 0 or volume > 0)
    active_mask = (df["OpnIntrst"] > 0) | (
        df["FinInstrmTp"].isin(["IDF", "STF"]) & (df["TtlTradgVol"] > 0)
    )
    df = df[active_mask].copy()
    if df.empty:
        return 0, 0

    iso_date = trade_date.isoformat()
    rows = [
        (
            iso_date,
            exchange,
            str(r["TckrSymb"]),
            str(r["FinInstrmTp"]),
            str(r["XpryDt"]),
            float(r["StrkPric"]),
            "" if str(r["OptnTp"]) in ("nan", "None") else str(r["OptnTp"]),
            float(r["ClsPric"]),
            float(r["PrvsClsgPric"]),
            float(r["UndrlygPric"]),
            int(r["OpnIntrst"]),
            int(r["ChngInOpnIntrst"]),
            int(r["TtlTradgVol"]),
        )
        for _, r in df.iterrows()
    ]

    with get_connection() as conn:
        conn.execute(
            "DELETE FROM fo_contracts WHERE trade_date = ? AND exchange = ?",
            (iso_date, exchange),
        )
        conn.executemany(
            """
            INSERT INTO fo_contracts (
                trade_date, exchange, symbol, instrument, expiry_date,
                strike_price, option_type, close_price, prev_close,
                underlying_price, open_interest, chg_in_oi, volume
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        iv_rows = extract_daily_benchmark_ivs(df_fo=df, trade_date_str=iso_date, exchange=exchange)
        if iv_rows:
            conn.executemany(
                """
                INSERT OR REPLACE INTO iv_history (trade_date, symbol, atm_iv)
                VALUES (?, ?, ?)
                """,
                iv_rows,
            )

    num_symbols = int(df["TckrSymb"].nunique())
    return num_symbols, len(rows)


def _extract_index_spots_from_df(
    df: pd.DataFrame, trade_date: date, target_indices: set[str]
) -> list[tuple[str, str, float]]:
    df = _clean_dataframe(df)
    if "TckrSymb" not in df.columns or "UndrlygPric" not in df.columns:
        return []
    df["TckrSymb"] = df["TckrSymb"].replace({"MIDCPNIFTY": "MIDCAPNIFTY"})
    sub = df[df["TckrSymb"].isin(target_indices)].copy()
    sub["UndrlygPric"] = pd.to_numeric(sub["UndrlygPric"], errors="coerce")
    sub = sub[sub["UndrlygPric"] > 0]
    if sub.empty:
        return []
    iso = trade_date.isoformat()
    grouped = sub.groupby("TckrSymb")["UndrlygPric"].first()
    return [(iso, str(sym), float(val)) for sym, val in grouped.items()]


def _parse_nse_index_date(raw_dt: str) -> date | None:
    cleaned = raw_dt.strip()
    for fmt in ("%d-%m-%Y", "%d-%b-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


def parse_nse_ind_close_all(
    csv_text: str, expected_date: date
) -> tuple[dict[str, float], dict[str, float]]:
    """Parse NSE ind_close_all_DDMMYYYY.csv into (index_closes, sector_closes) validated for expected_date."""
    if not csv_text or not csv_text.strip():
        return {}, {}

    cleaned_text = csv_text.lstrip("\ufeff")
    reader = csv.DictReader(io.StringIO(cleaned_text))
    if not reader.fieldnames:
        return {}, {}

    col_lookup = {str(c).strip().lower(): str(c) for c in reader.fieldnames if c}
    name_col = col_lookup.get("index name")
    date_col = col_lookup.get("index date")
    close_col = col_lookup.get("closing index value")
    if not name_col or not date_col or not close_col:
        return {}, {}

    index_closes: dict[str, float] = {}
    sector_closes: dict[str, float] = {}
    saw_any_date = False

    for row in reader:
        raw_name = str(row.get(name_col) or "").strip().upper()
        if not raw_name:
            continue
        idx_sym = NSE_IND_CLOSE_INDEX_MAP.get(raw_name)
        sec_name = SECTOR_NAMES_UPPER.get(raw_name)
        if not idx_sym and not sec_name:
            continue

        parsed_dt = _parse_nse_index_date(str(row.get(date_col) or ""))
        if parsed_dt is None:
            continue
        saw_any_date = True
        if parsed_dt != expected_date:
            continue

        raw_close = str(row.get(close_col) or "").strip()
        try:
            val = float(raw_close)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(val) or val <= 0:
            continue
        rounded = round(val, 2)
        if idx_sym:
            index_closes[idx_sym] = rounded
        if sec_name:
            sector_closes[sec_name] = rounded

    if saw_any_date and not index_closes and not sector_closes:
        logger.warning(
            "ind_close_all date mismatch or empty target entries for %s",
            expected_date.isoformat(),
        )
    return index_closes, sector_closes


def _fetch_nse_ind_close_all(
    client: httpx.Client, target_date: date
) -> tuple[dict[str, float], dict[str, float]]:
    ddmmyyyy = target_date.strftime("%d%m%Y")
    url = f"https://nsearchives.nseindia.com/content/indices/ind_close_all_{ddmmyyyy}.csv"
    resp = _http_get_with_retry(
        client,
        url,
        label=f"ind_close_all:{target_date.isoformat()}",
        max_retries=3,
        extra_headers={
            "Accept": "text/csv,application/csv,text/plain,*/*",
            "Referer": "https://www.nseindia.com/",
        },
        warmup_on_403=True,
    )
    if resp is None or resp.status_code != 200 or not resp.text:
        return {}, {}
    return parse_nse_ind_close_all(resp.text, target_date)


def _find_dates_needing_official_indices(
    trading_dates: list[date], latest_date: date, backfill_days: int = 5
) -> list[date]:
    """Select recent trading dates needing NSE ind_close_all fetch (new, incomplete, or suspicious duplicate closes)."""
    candidates: list[date] = []
    seen_iso: set[str] = set()
    for td in [latest_date, *trading_dates[:15]]:
        iso = td.isoformat()
        if iso not in seen_iso:
            seen_iso.add(iso)
            candidates.append(td)

    must_fetch: set[str] = {latest_date.isoformat()}
    if len(trading_dates) >= 2:
        must_fetch.add(trading_dates[1].isoformat())

    with get_connection() as conn:
        sec_rows = conn.execute(
            """
            SELECT trade_date, sector, close_price
            FROM sector_rrg
            ORDER BY sector ASC, trade_date ASC
            """
        ).fetchall()
        idx_rows = conn.execute(
            """
            SELECT trade_date, symbol, close_price
            FROM index_history
            WHERE symbol IN ('NIFTY', 'BANKNIFTY', 'FINNIFTY', 'MIDCAPNIFTY', 'INDIAVIX')
            ORDER BY symbol ASC, trade_date ASC
            """
        ).fetchall()
        fo_rows = conn.execute(
            """
            SELECT DISTINCT trade_date, symbol, underlying_price
            FROM fo_contracts
            WHERE instrument IN ('IDO', 'IDF') AND underlying_price > 0
              AND symbol IN ('NIFTY', 'BANKNIFTY', 'FINNIFTY', 'MIDCAPNIFTY')
            """
        ).fetchall()

    sec_by_date: dict[str, dict[str, float]] = {}
    prev_sec_close: dict[str, float] = {}
    dup_sec_dates: set[str] = set()
    for r in sec_rows:
        dt_str = str(r["trade_date"])
        sec = str(r["sector"])
        val = round(float(r["close_price"] or 0.0), 2)
        sec_by_date.setdefault(dt_str, {})[sec] = val
        if val > 0 and prev_sec_close.get(sec) == val:
            dup_sec_dates.add(dt_str)
        if val > 0:
            prev_sec_close[sec] = val

    idx_by_date: dict[str, dict[str, float]] = {}
    prev_idx_close: dict[str, float] = {}
    dup_idx_dates: set[str] = set()
    for r in idx_rows:
        dt_str = str(r["trade_date"])
        sym = str(r["symbol"])
        val = round(float(r["close_price"] or 0.0), 2)
        idx_by_date.setdefault(dt_str, {})[sym] = val
        if val > 0 and prev_idx_close.get(sym) == val:
            dup_idx_dates.add(dt_str)
        if val > 0:
            prev_idx_close[sym] = val

    fo_by_date: dict[str, dict[str, float]] = {}
    for r in fo_rows:
        fo_by_date.setdefault(str(r["trade_date"]), {})[str(r["symbol"])] = round(
            float(r["underlying_price"]), 2
        )

    required_sectors = set(SECTOR_TICKERS.keys())
    required_indices = {"NIFTY", "BANKNIFTY", "FINNIFTY", "INDIAVIX"}

    selected: list[date] = []
    recent_window = {td.isoformat() for td in trading_dates[: max(1, backfill_days)]}
    for td in candidates:
        iso = td.isoformat()
        if iso in must_fetch or iso in dup_sec_dates or iso in dup_idx_dates:
            selected.append(td)
            continue
        have_secs = set(sec_by_date.get(iso, {}).keys())
        have_idxs = set(idx_by_date.get(iso, {}).keys())
        if not required_sectors.issubset(have_secs) or not required_indices.issubset(have_idxs):
            selected.append(td)
            continue
        # Detect any mismatch between index_history and fo_contracts (e.g., NIFTY overwritten by stale Yahoo)
        fo_map = fo_by_date.get(iso, {})
        idx_map = idx_by_date.get(iso, {})
        if any(abs(fo_map[s] - idx_map.get(s, 0.0)) > 0.05 for s in fo_map):
            selected.append(td)
            continue
        if iso in recent_window and len(have_secs) < len(required_sectors):
            selected.append(td)

    return selected[:15]


def _collect_official_nse_index_closes(
    client: httpx.Client,
    trading_dates: list[date],
    latest_date: date,
    backfill_days: int = 5,
) -> tuple[dict[tuple[str, str], float], dict[tuple[str, str], float]]:
    """Fetch official NSE ind_close_all closes and merge with fo_contracts underlying_price."""
    official_index_closes: dict[tuple[str, str], float] = {}
    official_sector_closes: dict[tuple[str, str], float] = {}

    dates_to_fetch = _find_dates_needing_official_indices(
        trading_dates, latest_date, backfill_days=backfill_days
    )
    for i, td in enumerate(dates_to_fetch):
        if i > 0:
            time.sleep(NSE_REQUEST_PAUSE_SEC)
        idx_map, sec_map = _fetch_nse_ind_close_all(client, td)
        iso = td.isoformat()
        for sym, val in idx_map.items():
            official_index_closes[(iso, sym)] = val
        for sec, val in sec_map.items():
            official_sector_closes[(iso, sec)] = val

    # Merge authoritative fo_contracts underlying_price for all benchmark F&O indices
    with get_connection() as conn:
        for r in conn.execute(
            """
            SELECT DISTINCT trade_date, symbol, underlying_price
            FROM fo_contracts
            WHERE instrument IN ('IDO', 'IDF') AND underlying_price > 0
            """
        ).fetchall():
            dt_str = str(r["trade_date"])
            sym = str(r["symbol"])
            val = round(float(r["underlying_price"]), 2)
            official_index_closes[(dt_str, sym)] = val
            if sym == "BANKNIFTY" and (dt_str, "NIFTY BANK") not in official_sector_closes:
                official_sector_closes[(dt_str, "NIFTY BANK")] = val

    return official_index_closes, official_sector_closes


def _filter_yahoo_series(
    series: pd.Series,
    latest_date: date | None = None,
    official_for_sym: dict[str, float] | None = None,
    blocked_dates: set[str] | None = None,
) -> dict[str, float]:
    """Convert Yahoo Close series to {iso_date: close} without forward-filling or leaking stale T-1 onto T."""
    raw_by_date: dict[str, float] = {}
    max_iso = latest_date.isoformat() if latest_date else None
    blocked = blocked_dates or set()
    official = official_for_sym or {}

    for idx, val in series.dropna().items():
        try:
            fval = float(val)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(fval) or fval <= 0:
            continue
        dt_str = pd.Timestamp(idx).date().isoformat()
        if max_iso and dt_str > max_iso:
            continue
        if dt_str in blocked and dt_str not in official:
            continue
        raw_by_date[dt_str] = round(fval, 2)

    filtered: dict[str, float] = {}
    prev_val: float | None = None
    for dt_str in sorted(raw_by_date.keys()):
        val = raw_by_date[dt_str]
        # Never accept an unconfirmed Yahoo close on latest_date if it duplicates T-1
        if (
            max_iso
            and dt_str == max_iso
            and dt_str not in official
            and prev_val is not None
            and round(val, 2) == round(prev_val, 2)
        ):
            logger.warning(
                "Skipping stale Yahoo close %.2f on %s (duplicates prior session).",
                val,
                dt_str,
            )
            continue
        filtered[dt_str] = val
        prev_val = val
    return filtered


def _sync_index_spot_history(
    client: httpx.Client,
    trading_dates: list[date],
    official_index_closes: dict[tuple[str, str], float] | None = None,
) -> int:
    """Store official exchange index spot closes for the latest 2+ trading days."""
    rows_by_key: dict[tuple[str, str], float] = {}
    latest_date = trading_dates[0] if trading_dates else None
    official_map = official_index_closes or {}
    official_by_sym: dict[str, dict[str, float]] = {}
    for (dt_str, sym), val in official_map.items():
        official_by_sym.setdefault(sym, {})[dt_str] = val

    # 1) Fetch recent daily closes from yfinance (45d so 20D HV has >=21 trading days; never ffill)
    try:
        yf_data = yf.download(
            list(INDEX_YF_TICKERS.values()),
            period="45d",
            progress=False,
            auto_adjust=False,
        )
        if not yf_data.empty and "Close" in yf_data:
            closes = yf_data["Close"]
            blocked_dates: set[str] = set()
            if latest_date is not None and "^NSEI" in closes.columns:
                latest_iso = latest_date.isoformat()
                official_nifty = official_by_sym.get("NIFTY", {}).get(latest_iso)
                if official_nifty and official_nifty > 0:
                    nsei_clean = {
                        pd.Timestamp(idx).date().isoformat(): round(float(val), 2)
                        for idx, val in closes["^NSEI"].dropna().items()
                        if math.isfinite(float(val)) and float(val) > 0
                    }
                    yf_nifty = nsei_clean.get(latest_iso)
                    if yf_nifty is None or abs(yf_nifty - official_nifty) > official_nifty * 0.0005:
                        blocked_dates.add(latest_iso)

            for sym, ticker in INDEX_YF_TICKERS.items():
                if ticker in closes.columns:
                    filtered = _filter_yahoo_series(
                        closes[ticker],
                        latest_date=latest_date,
                        official_for_sym=official_by_sym.get(sym),
                        blocked_dates=blocked_dates,
                    )
                    for dt_str, val in filtered.items():
                        rows_by_key[(dt_str, sym)] = val
    except Exception as exc:
        logger.warning("yfinance index spot download partial failure: %s", exc)

    # 2) Overlay authoritative NSE ind_close_all closes (excluding INDIAVIX from index_spot_daily)
    for (dt_str, sym), val in official_map.items():
        if sym != "INDIAVIX" and val > 0:
            rows_by_key[(dt_str, sym)] = round(float(val), 2)

    # 3) Extract exact UndrlygPric from latest fo_contracts already stored
    with get_connection() as conn:
        for r in conn.execute(
            """
            SELECT DISTINCT trade_date, symbol, underlying_price
            FROM fo_contracts
            WHERE instrument IN ('IDO', 'IDF') AND underlying_price > 0
            """
        ).fetchall():
            rows_by_key[(str(r["trade_date"]), str(r["symbol"]))] = round(
                float(r["underlying_price"]), 2
            )

    # 4) Ensure previous trading day (trading_dates[1]) has official UndrlygPric for all 6 indices
    if len(trading_dates) >= 2:
        prev_date = trading_dates[1]
        prev_iso = prev_date.isoformat()
        with get_connection() as conn:
            existing_prev = {
                str(r["symbol"])
                for r in conn.execute(
                    "SELECT symbol FROM index_spot_daily WHERE trade_date = ?",
                    (prev_iso,),
                ).fetchall()
            }
        all_six = NSE_INDICES | BSE_INDICES
        if not all_six.issubset(existing_prev):
            yyyymmdd = prev_date.strftime("%Y%m%d")
            time.sleep(NSE_REQUEST_PAUSE_SEC)
            try:
                r_nse = _http_get_with_retry(
                    client,
                    f"https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{yyyymmdd}_F_0000.csv.zip",
                    label=f"prev_nse_spot:{prev_iso}",
                    max_retries=2,
                    warmup_on_403=True,
                )
                if r_nse is not None and r_nse.status_code == 200 and r_nse.content:
                    with zipfile.ZipFile(io.BytesIO(r_nse.content)) as zf:
                        with zf.open(zf.namelist()[0]) as f:
                            df_prev_nse = pd.read_csv(f, low_memory=False)
                    for d_str, sym, val in _extract_index_spots_from_df(
                        df_prev_nse, prev_date, NSE_INDICES
                    ):
                        rows_by_key[(d_str, sym)] = val
            except Exception as exc:
                logger.warning("Prev day NSE spot fetch failed for %s: %s", prev_date, exc)

            time.sleep(0.8)
            try:
                r_bse = _http_get_with_retry(
                    client,
                    f"https://www.bseindia.com/download/BhavCopy/Derivative/BhavCopy_BSE_FO_0_0_0_{yyyymmdd}_F_0000.CSV",
                    label=f"prev_bse_spot:{prev_iso}",
                    max_retries=2,
                    extra_headers={"Referer": "https://www.bseindia.com/"},
                )
                if r_bse is not None and r_bse.status_code == 200 and r_bse.text:
                    df_prev_bse = pd.read_csv(
                        io.StringIO(r_bse.text), low_memory=False
                    )
                    for d_str, sym, val in _extract_index_spots_from_df(
                        df_prev_bse, prev_date, BSE_INDICES
                    ):
                        rows_by_key[(d_str, sym)] = val
            except Exception as exc:
                logger.warning("Prev day BSE spot fetch failed for %s: %s", prev_date, exc)

    rows = [
        (dt_str, sym, val) for (dt_str, sym), val in rows_by_key.items()
    ]
    if rows:
        with get_connection() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO index_spot_daily (
                    trade_date, symbol, close_price
                ) VALUES (?, ?, ?)
                """,
                rows,
            )
            conn.executemany(
                """
                INSERT OR REPLACE INTO index_history (
                    trade_date, symbol, close_price
                ) VALUES (?, ?, ?)
                """,
                rows,
            )
    return len(rows)


def _sync_nse_fo_bhavcopy(
    client: httpx.Client, trade_date: date, preloaded_df: pd.DataFrame | None = None
) -> tuple[int, int]:
    df = preloaded_df
    if df is None:
        df = _fetch_nse_fo_dataframe(client, trade_date)
    if df is None or df.empty:
        raise RuntimeError(f"NSE F&O Bhavcopy unavailable for {trade_date}")
    syms, contracts = _ingest_udiff_fo(df, trade_date, "NSE")
    logger.info(
        "Stored NSE F&O Bhavcopy [%s]: %d symbols, %d contracts",
        trade_date.isoformat(),
        syms,
        contracts,
    )
    return syms, contracts


def _sync_bse_fo_bhavcopy(
    client: httpx.Client, trade_date: date
) -> tuple[int, int]:
    yyyymmdd = trade_date.strftime("%Y%m%d")
    url = (
        f"https://www.bseindia.com/download/BhavCopy/Derivative/"
        f"BhavCopy_BSE_FO_0_0_0_{yyyymmdd}_F_0000.CSV"
    )
    time.sleep(0.8)
    try:
        resp = _http_get_with_retry(
            client,
            url,
            label=f"bse_fo:{trade_date.isoformat()}",
            max_retries=3,
            extra_headers={"Referer": "https://www.bseindia.com/"},
        )
        if resp is None or resp.status_code != 200 or not resp.text:
            logger.warning(
                "BSE F&O Bhavcopy unavailable (status=%s) for %s; skipping BSE.",
                resp.status_code if resp is not None else "error",
                trade_date,
            )
            return 0, 0
        df = pd.read_csv(io.StringIO(resp.text), low_memory=False)
        syms, contracts = _ingest_udiff_fo(df, trade_date, "BSE")
        logger.info(
            "Stored BSE F&O Bhavcopy [%s]: %d symbols, %d contracts",
            trade_date.isoformat(),
            syms,
            contracts,
        )
        return syms, contracts
    except Exception as exc:
        logger.warning("BSE F&O sync failed gracefully for %s: %s", trade_date, exc)
        return 0, 0


def _sync_fo_backfill(
    client: httpx.Client,
    trading_dates: list[date],
    latest_date: date,
    latest_nse_fo_df: pd.DataFrame | None,
    fo_days: int = 5,
) -> tuple[int, int, int, int, list[str]]:
    """Backfill missing recent F&O Bhavcopy dates chronologically and return latest day counts."""
    with get_connection() as conn:
        existing_pairs = {
            (str(r["trade_date"]), str(r["exchange"]))
            for r in conn.execute(
                "SELECT DISTINCT trade_date, exchange FROM fo_contracts"
            ).fetchall()
        }

    recent_desc = [td for td in trading_dates[: max(1, fo_days)]]
    if latest_date not in recent_desc:
        recent_desc.insert(0, latest_date)
    chronological = sorted(set(recent_desc))

    nse_syms = 0
    nse_contracts = 0
    bse_syms = 0
    bse_contracts = 0
    fo_dates_synced: list[str] = []

    for td in chronological:
        iso = td.isoformat()
        is_latest = td == latest_date
        need_nse = is_latest or (iso, "NSE") not in existing_pairs
        need_bse = is_latest or (iso, "BSE") not in existing_pairs

        if need_nse:
            s_cnt, c_cnt = _sync_nse_fo_bhavcopy(
                client,
                td,
                preloaded_df=latest_nse_fo_df if is_latest else None,
            )
            if c_cnt <= 0 and is_latest:
                raise RuntimeError(f"NSE F&O Bhavcopy yielded 0 contracts for {iso}")
            if c_cnt > 0:
                fo_dates_synced.append(iso)
            if is_latest:
                nse_syms, nse_contracts = s_cnt, c_cnt

        if need_bse:
            bs_cnt, bc_cnt = _sync_bse_fo_bhavcopy(client, td)
            if is_latest:
                bse_syms, bse_contracts = bs_cnt, bc_cnt

    return nse_syms, nse_contracts, bse_syms, bse_contracts, fo_dates_synced


def _prune_old_eod_rows(keep_fo_days: int = 5, keep_cash_days: int = 35) -> None:
    """Prune old fo_contracts and cash_delivery partitions so SQLite stays compact."""
    with get_connection() as conn:
        conn.execute(
            """
            DELETE FROM fo_contracts
            WHERE trade_date NOT IN (
                SELECT DISTINCT trade_date
                FROM fo_contracts
                ORDER BY trade_date DESC
                LIMIT ?
            )
            """,
            (keep_fo_days,),
        )
        conn.execute(
            """
            DELETE FROM cash_delivery
            WHERE trade_date NOT IN (
                SELECT DISTINCT trade_date
                FROM cash_delivery
                ORDER BY trade_date DESC
                LIMIT ?
            )
            """,
            (keep_cash_days,),
        )


def _classify_quadrant(rs_ratio: float, rs_momentum: float) -> str:
    if rs_ratio >= 100.0 and rs_momentum >= 100.0:
        return "Leading"
    if rs_ratio >= 100.0 and rs_momentum < 100.0:
        return "Weakening"
    if rs_ratio < 100.0 and rs_momentum < 100.0:
        return "Lagging"
    return "Improving"


def _sync_sector_rrg(
    official_index_closes: dict[tuple[str, str], float] | None = None,
    official_sector_closes: dict[tuple[str, str], float] | None = None,
    latest_date: date | None = None,
) -> int:
    """Compute 15-session sector RRG tails anchored to authoritative NSE ind_close_all / fo_contracts closes."""
    official_idx_map = official_index_closes or {}
    official_sec_map = official_sector_closes or {}
    official_nifty: dict[str, float] = {
        dt_str: val
        for (dt_str, sym), val in official_idx_map.items()
        if sym == "NIFTY" and val > 0
    }
    official_by_sec: dict[str, dict[str, float]] = {}
    for (dt_str, sec), val in official_sec_map.items():
        if val > 0:
            official_by_sec.setdefault(sec, {})[dt_str] = val

    tickers = ["^NSEI"] + list(SECTOR_TICKERS.values())
    yf_closes = pd.DataFrame()
    try:
        data = yf.download(tickers, period="3mo", progress=False, auto_adjust=False)
        if data is not None and not data.empty and "Close" in data:
            yf_closes = data["Close"]
    except Exception as exc:
        logger.warning("Sector RRG yfinance download failed (%s); using official/DB closes.", exc)

    latest_iso = latest_date.isoformat() if latest_date else None
    blocked_yahoo_dates: set[str] = set()
    if latest_iso and "^NSEI" in yf_closes.columns:
        official_latest_nifty = official_nifty.get(latest_iso)
        if official_latest_nifty and official_latest_nifty > 0:
            nsei_raw = {
                pd.Timestamp(idx).date().isoformat(): round(float(val), 2)
                for idx, val in yf_closes["^NSEI"].dropna().items()
                if math.isfinite(float(val)) and float(val) > 0
            }
            yf_latest_nifty = nsei_raw.get(latest_iso)
            if (
                yf_latest_nifty is None
                or abs(yf_latest_nifty - official_latest_nifty) > official_latest_nifty * 0.0005
            ):
                logger.warning(
                    "Yahoo ^NSEI lags official NIFTY on %s (yf=%s vs official=%.2f); ignoring Yahoo on %s.",
                    latest_iso,
                    yf_latest_nifty,
                    official_latest_nifty,
                    latest_iso,
                )
                blocked_yahoo_dates.add(latest_iso)

    # Build authoritative NIFTY benchmark series without forward-filling
    nifty_by_date: dict[str, float] = {}
    if "^NSEI" in yf_closes.columns:
        nifty_by_date.update(
            _filter_yahoo_series(
                yf_closes["^NSEI"],
                latest_date=latest_date,
                official_for_sym=official_nifty,
                blocked_dates=blocked_yahoo_dates,
            )
        )

    # Backfill older historical NIFTY rows ONLY via INSERT OR IGNORE (never overwrite official closes)
    if nifty_by_date:
        hist_insert = [
            (dt_str, "NIFTY", val)
            for dt_str, val in sorted(nifty_by_date.items())[-60:]
            if val > 0 and dt_str != latest_iso
        ]
        if hist_insert:
            with get_connection() as conn:
                conn.executemany(
                    """
                    INSERT OR IGNORE INTO index_history (
                        trade_date, symbol, close_price
                    ) VALUES (?, ?, ?)
                    """,
                    hist_insert,
                )

    with get_connection() as conn:
        for r in conn.execute(
            """
            SELECT trade_date, close_price
            FROM index_history
            WHERE symbol = 'NIFTY'
            ORDER BY trade_date DESC
            LIMIT 90
            """
        ).fetchall():
            dt_str = str(r["trade_date"])
            val = round(float(r["close_price"] or 0.0), 2)
            if val > 0 and dt_str not in nifty_by_date:
                nifty_by_date[dt_str] = val
        for r in conn.execute(
            """
            SELECT trade_date, close_price
            FROM index_spot_daily
            WHERE symbol = 'NIFTY'
            ORDER BY trade_date DESC
            LIMIT 90
            """
        ).fetchall():
            dt_str = str(r["trade_date"])
            val = round(float(r["close_price"] or 0.0), 2)
            if val > 0:
                nifty_by_date[dt_str] = val

        existing_sec_rows = conn.execute(
            """
            SELECT sector, trade_date, close_price
            FROM sector_rrg
            ORDER BY sector ASC, trade_date ASC
            """
        ).fetchall()

    nifty_by_date.update(official_nifty)
    if len(nifty_by_date) < 20:
        return 0
    nifty = pd.Series(nifty_by_date, dtype=float).sort_index()
    nifty.index = pd.to_datetime(nifty.index)

    db_sec_map: dict[str, dict[str, float]] = {}
    prev_db_sec_val: dict[str, float] = {}
    stale_dup_keys: list[tuple[str, str]] = []
    for sr in existing_sec_rows:
        sec_n = str(sr["sector"])
        dt_str = str(sr["trade_date"])
        val = round(float(sr["close_price"] or 0.0), 2)
        if val <= 0:
            continue
        if prev_db_sec_val.get(sec_n) == val:
            # Skip poisoned forward-filled duplicate unless confirmed by official NSE archive
            if dt_str not in official_by_sec.get(sec_n, {}):
                stale_dup_keys.append((dt_str, sec_n))
                continue
        db_sec_map.setdefault(sec_n, {})[dt_str] = val
        prev_db_sec_val[sec_n] = val

    rows = []
    for sector_name, ticker in SECTOR_TICKERS.items():
        sec_by_date: dict[str, float] = dict(db_sec_map.get(sector_name, {}))
        sec_official = official_by_sec.get(sector_name, {})
        if ticker in yf_closes.columns:
            yf_sec = _filter_yahoo_series(
                yf_closes[ticker],
                latest_date=latest_date,
                official_for_sym=sec_official,
                blocked_dates=blocked_yahoo_dates,
            )
            for dt_str, val in yf_sec.items():
                if dt_str not in sec_by_date:
                    sec_by_date[dt_str] = val
        sec_by_date.update(sec_official)
        if not sec_by_date:
            continue

        sec_close = pd.Series(sec_by_date, dtype=float).sort_index()
        sec_close.index = pd.to_datetime(sec_close.index)
        aligned = pd.concat([sec_close, nifty], axis=1, join="inner")
        aligned.columns = ["sector", "bench"]
        if len(aligned) < 20:
            continue

        rs_raw = aligned["sector"] / aligned["bench"]
        rs_norm = (rs_raw / rs_raw.rolling(10).mean()) * 100.0
        rs_ratio = rs_norm.ewm(span=3, adjust=False).mean()

        mom_raw = (rs_ratio / rs_ratio.rolling(10).mean()) * 100.0
        rs_momentum = mom_raw.ewm(span=3, adjust=False).mean()

        combined = pd.DataFrame(
            {
                "close": aligned["sector"],
                "rs_ratio": rs_ratio,
                "rs_momentum": rs_momentum,
            }
        ).dropna()

        tail = combined.tail(15)
        for idx, r in tail.iterrows():
            dt_str = pd.Timestamp(idx).date().isoformat()
            rr = round(float(r["rs_ratio"]), 2)
            rm = round(float(r["rs_momentum"]), 2)
            rows.append(
                (
                    dt_str,
                    sector_name,
                    round(float(r["close"]), 2),
                    rr,
                    rm,
                    _classify_quadrant(rr, rm),
                )
            )

    with get_connection() as conn:
        if stale_dup_keys:
            conn.executemany(
                "DELETE FROM sector_rrg WHERE trade_date = ? AND sector = ?",
                stale_dup_keys,
            )
        if rows:
            conn.executemany(
                """
                INSERT OR REPLACE INTO sector_rrg (
                    trade_date, sector, close_price, rs_ratio, rs_momentum, quadrant
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
    return len(rows)


def _fetch_nse_index_weights(
    client: httpx.Client, index_name: str
) -> dict[str, float]:
    """Fetch constituent free-float weights (%) for an NSE index via equity-stockIndices."""
    encoded = quote(index_name)
    url = f"https://www.nseindia.com/api/equity-stockIndices?index={encoded}"
    time.sleep(NSE_REQUEST_PAUSE_SEC)
    try:
        resp = client.get(
            url,
            headers={
                "Accept": "application/json, text/plain, */*",
                "Referer": "https://www.nseindia.com/market-data/live-equity-market",
            },
        )
        if resp.status_code != 200:
            return {}
        payload = resp.json()
        data = payload.get("data")
        if not isinstance(data, list):
            return {}

        raw_pairs: list[tuple[str, float]] = []
        target_upper = index_name.strip().upper()
        for entry in data:
            sym = str(entry.get("symbol", "")).strip().upper()
            if not sym or sym == target_upper:
                continue
            ffmc = float(entry.get("ffmc", 0) or 0)
            if ffmc > 0:
                raw_pairs.append((sym, ffmc))

        total_ffmc = sum(val for _, val in raw_pairs)
        if total_ffmc <= 0:
            return {}
        return {
            sym: round((ffmc / total_ffmc) * 100.0, 2) for sym, ffmc in raw_pairs
        }
    except Exception as exc:
        logger.warning("NSE equity-stockIndices failed for %s: %s", index_name, exc)
        return {}


def _sync_index_weights(client: httpx.Client) -> int:
    """Sync Nifty 50 and 8 sectoral index constituent weights into SQLite (with price-drifted fallback)."""
    now_iso = datetime.now(IST).isoformat()
    try:
        client.get("https://www.nseindia.com")
        time.sleep(0.5)
        client.get("https://www.nseindia.com/market-data/live-equity-market")
    except Exception:
        pass

    n50_weights = _fetch_nse_index_weights(client, "NIFTY 50")
    if len(n50_weights) >= 40:
        weights_basis = "live"
    else:
        weights_basis = "indicative"
        # Apply daily price-drift adjustment from latest EOD stock returns and normalize to 100.0%
        returns_map: dict[str, float] = {}
        with get_connection() as conn:
            latest_dt = conn.execute(
                "SELECT MAX(trade_date) AS d FROM cash_delivery"
            ).fetchone()
            if latest_dt and latest_dt["d"]:
                c_rows = conn.execute(
                    """
                    SELECT symbol, prev_close, close_price
                    FROM cash_delivery
                    WHERE trade_date = ?
                    """,
                    (str(latest_dt["d"]),),
                ).fetchall()
                for cr in c_rows:
                    pc = float(cr["prev_close"] or 0.0)
                    cp = float(cr["close_price"] or 0.0)
                    if pc > 0 and cp > 0:
                        returns_map[str(cr["symbol"]).upper()] = (cp - pc) / pc

        adj_n50 = {
            sym: base_w * max(0.2, 1.0 + returns_map.get(sym, 0.0))
            for sym, base_w in STATIC_NIFTY50_WEIGHTS.items()
        }
        tot_n50 = sum(adj_n50.values()) or 100.0
        n50_weights = {
            sym: round((w / tot_n50) * 100.0, 2) for sym, w in adj_n50.items()
        }

    rows: list[tuple[str, str, float, float | None, str]] = [
        ("NIFTY 50", sym, w, w, now_iso) for sym, w in n50_weights.items()
    ]

    for sector_name in SECTOR_TICKERS.keys():
        sec_weights = _fetch_nse_index_weights(client, sector_name)
        if len(sec_weights) < 5:
            sec_weights = dict(STATIC_SECTOR_WEIGHTS.get(sector_name, {}))
        for sym, sec_w in sec_weights.items():
            rows.append(
                (sector_name, sym, sec_w, n50_weights.get(sym), now_iso)
            )

    if rows:
        with get_connection() as conn:
            conn.execute("DELETE FROM index_weights")
            conn.executemany(
                """
                INSERT OR REPLACE INTO index_weights (
                    index_name, symbol, sector_weight_pct, nifty50_weight_pct, updated_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                rows,
            )
            conn.execute(
                """
                INSERT OR REPLACE INTO sync_meta (key, value, updated_at)
                VALUES (?, ?, ?)
                """,
                ("index_weights_basis", weights_basis, now_iso),
            )
    return len(rows)


def _sync_india_vix(
    client: httpx.Client,
    target_date: date | None = None,
    official_vix: dict[str, float] | None = None,
) -> tuple[float, float] | None:
    """Fetch India VIX 1Y history, latest close, 1D % change, and 1Y percentile."""
    now_iso = datetime.now(IST).isoformat()
    official_map = official_vix or {}
    vix_map: dict[str, float] = {}

    try:
        df = yf.download(
            "^INDIAVIX", period="1y", progress=False, auto_adjust=False
        )
        if not df.empty and "Close" in df:
            close_col = df["Close"]
            if isinstance(close_col, pd.DataFrame):
                series = close_col.iloc[:, 0]
            else:
                series = close_col
            vix_map.update(
                _filter_yahoo_series(
                    series,
                    latest_date=target_date,
                    official_for_sym=official_map,
                )
            )
    except Exception as exc:
        logger.warning("yfinance ^INDIAVIX 1Y download failed: %s", exc)

    for dt_str, val in official_map.items():
        if val > 0:
            vix_map[dt_str] = round(float(val), 2)

    target_iso = target_date.isoformat() if target_date else None
    if not vix_map or (target_iso and target_iso not in vix_map):
        try:
            resp = _http_get_with_retry(
                client,
                "https://www.nseindia.com/api/allIndices",
                label="india_vix_nse",
                max_retries=2,
                extra_headers={
                    "Accept": "application/json, text/plain, */*",
                    "Referer": "https://www.nseindia.com/",
                },
                warmup_on_403=True,
            )
            if resp is not None and resp.status_code == 200:
                payload = resp.json()
                ts_raw = str(payload.get("timestamp") or "").strip()
                parsed_dt: date | None = None
                for fmt in ("%d-%b-%Y %H:%M", "%d-%b-%Y %H:%M:%S"):
                    try:
                        parsed_dt = datetime.strptime(ts_raw, fmt).date()
                        break
                    except ValueError:
                        continue
                if parsed_dt is not None and (target_date is None or parsed_dt == target_date):
                    for entry in payload.get("data", []):
                        if str(entry.get("index", "")).strip().upper() == "INDIA VIX":
                            last_v = float(entry.get("last", 0) or 0)
                            if last_v > 0:
                                vix_map[parsed_dt.isoformat()] = round(last_v, 2)
                            break
        except Exception as exc:
            logger.warning("NSE allIndices India VIX fallback failed: %s", exc)

    vix_points = sorted(vix_map.items(), key=lambda x: x[0])

    latest_val: float | None = None
    chg_pct: float | None = None
    vix_percentile: float | None = None

    if len(vix_points) >= 2:
        prev_val = vix_points[-2][1]
        latest_val = vix_points[-1][1]
        chg_pct = (
            round(((latest_val - prev_val) / prev_val) * 100.0, 2)
            if prev_val > 0
            else 0.0
        )
    elif len(vix_points) == 1:
        latest_val = vix_points[0][1]
        chg_pct = 0.0

    if vix_points:
        with get_connection() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO index_history (
                    trade_date, symbol, close_price
                ) VALUES (?, ?, ?)
                """,
                [(dt, "INDIAVIX", val) for dt, val in vix_points],
            )
            hist_rows = conn.execute(
                """
                SELECT close_price
                FROM index_history
                WHERE symbol = 'INDIAVIX'
                ORDER BY trade_date DESC
                LIMIT 252
                """
            ).fetchall()
        hist_window = [float(r["close_price"]) for r in hist_rows if float(r["close_price"]) > 0]
        if hist_window:
            latest_val = round(hist_window[0], 2)
            prev_val = round(hist_window[1], 2) if len(hist_window) > 1 else latest_val
            chg_pct = (
                round(((latest_val - prev_val) / prev_val) * 100.0, 2)
                if prev_val > 0
                else 0.0
            )
            if len(hist_window) >= 20:
                below_cnt = sum(1 for val in hist_window if val < latest_val)
                vix_percentile = round((below_cnt / len(hist_window)) * 100.0, 1)

    if latest_val is not None and chg_pct is not None:
        meta_rows = [
            ("india_vix_value", str(latest_val), now_iso),
            ("india_vix_chg_pct", str(chg_pct), now_iso),
        ]
        if vix_percentile is not None:
            meta_rows.append(("india_vix_percentile", str(vix_percentile), now_iso))
        with get_connection() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO sync_meta (key, value, updated_at)
                VALUES (?, ?, ?)
                """,
                meta_rows,
            )
        return latest_val, chg_pct
    return None


def _persist_sync_attempt_meta(
    attempt_ist: str,
    ok: bool,
    error_summary: str | None,
    sources_succeeded: list[str],
    sources_failed: list[str],
    market_date: str | None = None,
    data_mode: str | None = None,
    status_msg: str | None = None,
) -> None:
    now_iso = datetime.now(IST).isoformat()
    entries: list[tuple[str, str, str]] = [
        ("last_sync_attempt_ist", attempt_ist, now_iso),
        ("last_sync_ok", "true" if ok else "false", now_iso),
        ("last_sync_error", error_summary or "", now_iso),
        ("last_sync_sources_ok", ", ".join(sources_succeeded), now_iso),
        ("last_sync_sources_failed", ", ".join(sources_failed), now_iso),
    ]
    if market_date is not None:
        entries.append(("latest_market_date", market_date, now_iso))
    if data_mode is not None:
        entries.append(("data_mode", data_mode, now_iso))
    if status_msg is not None:
        entries.append(("last_sync_status", status_msg, now_iso))
    with get_connection() as conn:
        conn.executemany(
            """
            INSERT OR REPLACE INTO sync_meta (key, value, updated_at)
            VALUES (?, ?, ?)
            """,
            entries,
        )


def _read_existing_market_date() -> str | None:
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT value FROM sync_meta WHERE key = 'latest_market_date'"
            ).fetchone()
            return str(row["value"]) if row and row["value"] else None
    except Exception:
        return None


def run_reserved_sync(backfill_days: int = 5) -> SyncSummary | None:
    """Execute full sync after caller has already reserved the sync slot."""
    try:
        summary = _run_full_sync_impl(backfill_days=backfill_days)
        if summary is not None:
            warm_eod_cache()
        return summary
    except Exception:
        logger.exception("Background exchange sync failed")
        return None


def scheduled_sync_job() -> None:
    """Run scheduled weekday sync in Asia/Kolkata if no sync is active."""
    reserved, _, msg, _ = try_reserve_sync_slot(respect_cooldown=False)
    if not reserved:
        logger.info("Skipping scheduled sync: %s", msg)
        return
    run_reserved_sync()


def trigger_initial_sync_if_needed() -> bool:
    """Spawn non-blocking background sync thread if SQLite lacks market rows."""
    if has_market_data():
        return False
    reserved, _, _, _ = try_reserve_sync_slot(respect_cooldown=False)
    if not reserved:
        return False
    thread = threading.Thread(
        target=run_reserved_sync,
        name="apexflow-initial-sync",
        daemon=True,
    )
    thread.start()
    logger.info("Triggered non-blocking background initial sync for empty database.")
    return True


def run_full_sync(
    backfill_days: int = 5, target_date: date | None = None
) -> SyncSummary:
    """Execute full NSE + BSE EOD sync into SQLite."""
    global _SYNC_IN_PROGRESS
    with _SYNC_STATE_LOCK:
        _SYNC_IN_PROGRESS = True
    return _run_full_sync_impl(backfill_days=backfill_days, target_date=target_date)


def _run_full_sync_impl(
    backfill_days: int = 5, target_date: date | None = None
) -> SyncSummary:
    """Locked worker implementation for full NSE + BSE EOD ingestion."""
    global _SYNC_IN_PROGRESS, _LAST_SYNC_COMPLETED_MONO, _LAST_SYNC_SUCCEEDED, _LAST_SYNC_ERROR, _LAST_SYNC_SUMMARY
    succeeded = False
    error_summary: str | None = None
    attempt_ist = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")
    sources_succeeded: list[str] = []
    sources_failed: list[str] = []
    previous_date: str | None = None

    with _SYNC_LOCK:
        try:
            init_db()
            previous_date = _read_existing_market_date()
            warnings: list[str] = []
            today_ist = datetime.now(IST).date()

            with httpx.Client(
                headers=CHROME_HEADERS, timeout=20.0, follow_redirects=True
            ) as client:
                _warmup_nse_session(client)
                if target_date is not None:
                    latest_cash_df = _fetch_sec_bhavdata_for_date(client, target_date)
                    if latest_cash_df is None or latest_cash_df.empty:
                        raise RuntimeError(
                            f"Cash delivery Bhavcopy unavailable for target_date={target_date.isoformat()}"
                        )
                    latest_nse_fo_df = _fetch_nse_fo_dataframe(client, target_date)
                    if latest_nse_fo_df is None or latest_nse_fo_df.empty:
                        raise RuntimeError(
                            f"NSE F&O Bhavcopy unavailable for target_date={target_date.isoformat()}"
                        )
                    latest_date = target_date
                else:
                    latest_date, latest_cash_df, latest_nse_fo_df = _find_latest_trading_day(
                        client, today_ist
                    )

                cash_days, cash_rows, trading_dates = _backfill_cash_delivery(
                    client, latest_date, latest_cash_df, target_days=23
                )
                sources_succeeded.append("cash_delivery")

                participant_dates, has_latest_part = _sync_participant_oi(
                    client, trading_dates, latest_date
                )
                if has_latest_part:
                    sources_succeeded.append("participant_oi")
                else:
                    sources_failed.append(
                        f"participant_oi: missing for {latest_date.isoformat()}"
                    )
                    warnings.append("Participant OI unavailable for latest date")

                fii_dii_rows = _sync_fii_dii_cash(client)
                if fii_dii_rows > 0:
                    sources_succeeded.append("fii_dii_cash")
                else:
                    sources_failed.append("fii_dii_cash: endpoint unavailable/empty")
                    warnings.append("FII/DII cash endpoint skipped")

                (
                    nse_syms,
                    nse_contracts,
                    bse_syms,
                    bse_contracts,
                    fo_dates_synced,
                ) = _sync_fo_backfill(
                    client=client,
                    trading_dates=trading_dates,
                    latest_date=latest_date,
                    latest_nse_fo_df=latest_nse_fo_df,
                    fo_days=backfill_days,
                )
                sources_succeeded.append("nse_fo_bhavcopy")
                if bse_contracts > 0:
                    sources_succeeded.append("bse_fo_bhavcopy")
                else:
                    sources_failed.append(
                        f"bse_fo_bhavcopy: unavailable for {latest_date.isoformat()}"
                    )
                    warnings.append("BSE F&O Bhavcopy unavailable")

                official_index_closes, official_sector_closes = (
                    _collect_official_nse_index_closes(
                        client, trading_dates, latest_date, backfill_days=backfill_days
                    )
                )

                spot_rows = _sync_index_spot_history(
                    client,
                    trading_dates,
                    official_index_closes=official_index_closes,
                )
                if spot_rows > 0:
                    sources_succeeded.append("index_spot_history")
                else:
                    sources_failed.append("index_spot_history: empty")

                wt_rows = _sync_index_weights(client)
                if wt_rows > 0:
                    sources_succeeded.append("index_weights")

                official_vix = {
                    dt_str: val
                    for (dt_str, sym), val in official_index_closes.items()
                    if sym == "INDIAVIX"
                }
                vix_res = _sync_india_vix(
                    client, target_date=latest_date, official_vix=official_vix
                )
                if vix_res is not None:
                    sources_succeeded.append("india_vix")
                    logger.info(
                        "Synced India VIX: value=%.2f chg=%+.2f%%",
                        vix_res[0],
                        vix_res[1],
                    )
                else:
                    sources_failed.append("india_vix: yfinance and NSE fallback failed")
                    warnings.append("India VIX update failed")

            _prune_old_eod_rows(keep_fo_days=max(5, backfill_days), keep_cash_days=35)
            prune_and_export_iv_history(keep_days=260)
            rrg_rows = _sync_sector_rrg(
                official_index_closes=official_index_closes,
                official_sector_closes=official_sector_closes,
                latest_date=latest_date,
            )
            if rrg_rows > 0:
                sources_succeeded.append("sector_rrg")
            else:
                sources_failed.append("sector_rrg: yfinance empty")
                warnings.append("Sector RRG yfinance download empty")

            market_date_str = latest_date.isoformat()
            status_msg = (
                f"ok | date={market_date_str} | nse_fo={nse_syms} ({nse_contracts} contracts) | "
                f"bse_fo={bse_syms} ({bse_contracts} contracts) | cash_days={cash_days} | "
                f"fo_dates={','.join(fo_dates_synced) or 'none'} | rrg={rrg_rows}"
            )
            if warnings:
                status_msg += f" | warnings={'; '.join(warnings)}"

            _persist_sync_attempt_meta(
                attempt_ist=attempt_ist,
                ok=True,
                error_summary=None if not warnings else "; ".join(warnings),
                sources_succeeded=sources_succeeded,
                sources_failed=sources_failed,
                market_date=market_date_str,
                data_mode="live",
                status_msg=status_msg,
            )
            invalidate_all_caches()
            succeeded = True
            error_summary = None

            summary = SyncSummary(
                market_date=market_date_str,
                cash_days_synced=cash_days,
                cash_rows_total=cash_rows,
                participant_dates_synced=participant_dates,
                fii_dii_cash_rows=fii_dii_rows,
                nse_fo_symbols=nse_syms,
                nse_fo_contracts=nse_contracts,
                bse_fo_symbols=bse_syms,
                bse_fo_contracts=bse_contracts,
                sector_rrg_rows=rrg_rows,
                warnings=warnings,
                previous_date=previous_date,
                sources_succeeded=sources_succeeded,
                sources_failed=sources_failed,
                error_summary=None,
                last_sync_attempt_ist=attempt_ist,
                fo_dates_synced=fo_dates_synced,
            )
            with _SYNC_STATE_LOCK:
                _LAST_SYNC_ERROR = None
                _LAST_SYNC_SUMMARY = {
                    "synced_date": market_date_str,
                    "previous_date": previous_date,
                    "sources_succeeded": list(sources_succeeded),
                    "sources_failed": list(sources_failed),
                    "error_summary": None,
                    "last_sync_attempt_ist": attempt_ist,
                }
            return summary
        except Exception as exc:
            error_summary = str(exc)
            if "core_sync" not in sources_failed:
                sources_failed.append(f"sync_abort: {error_summary}")
            logger.exception("EOD exchange sync failed: %s", error_summary)
            try:
                _persist_sync_attempt_meta(
                    attempt_ist=attempt_ist,
                    ok=False,
                    error_summary=error_summary,
                    sources_succeeded=sources_succeeded,
                    sources_failed=sources_failed,
                )
            except Exception:
                logger.exception("Failed to persist sync failure metadata")
            with _SYNC_STATE_LOCK:
                _LAST_SYNC_ERROR = error_summary
                _LAST_SYNC_SUMMARY = {
                    "synced_date": previous_date,
                    "previous_date": previous_date,
                    "sources_succeeded": list(sources_succeeded),
                    "sources_failed": list(sources_failed),
                    "error_summary": error_summary,
                    "last_sync_attempt_ist": attempt_ist,
                }
            raise
        finally:
            with _SYNC_STATE_LOCK:
                _SYNC_IN_PROGRESS = False
                _LAST_SYNC_SUCCEEDED = succeeded
                if succeeded:
                    _LAST_SYNC_COMPLETED_MONO = time.monotonic()
