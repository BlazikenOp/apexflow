import io
import logging
import math
import os
import threading
import time
import zipfile
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from urllib.parse import quote
from zoneinfo import ZoneInfo

import httpx
import pandas as pd
import yfinance as yf

from app.db.database import get_connection, init_db
from app.services.eod_cache import clear_eod_cache, warm_eod_cache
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
}

NSE_REQUEST_PAUSE_SEC = 1.6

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

_SYNC_STATE_LOCK = threading.Lock()
_SYNC_LOCK = threading.Lock()
_SYNC_IN_PROGRESS = False
_LAST_SYNC_COMPLETED_MONO: float | None = None
_LAST_SYNC_SUCCEEDED: bool | None = None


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


def is_sync_running() -> bool:
    with _SYNC_STATE_LOCK:
        return _SYNC_IN_PROGRESS


def get_last_sync_succeeded() -> bool | None:
    with _SYNC_STATE_LOCK:
        return _LAST_SYNC_SUCCEEDED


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


def _fetch_sec_bhavdata_for_date(
    client: httpx.Client, target_date: date
) -> pd.DataFrame | None:
    ddmmyyyy = target_date.strftime("%d%m%Y")
    url = (
        f"https://nsearchives.nseindia.com/products/content/"
        f"sec_bhavdata_full_{ddmmyyyy}.csv"
    )
    try:
        resp = client.get(url)
        if resp.status_code != 200 or not resp.text:
            return None
        return _parse_sec_bhavdata(resp.text, target_date)
    except Exception as exc:
        logger.debug("sec_bhavdata fetch failed for %s: %s", target_date, exc)
        return None


def _find_latest_trading_day(
    client: httpx.Client, start_date: date
) -> tuple[date, pd.DataFrame]:
    for offset in range(0, 8):
        candidate = start_date - timedelta(days=offset)
        if candidate.weekday() >= 5:
            continue
        df = _fetch_sec_bhavdata_for_date(client, candidate)
        if df is not None and not df.empty:
            return candidate, df
        time.sleep(NSE_REQUEST_PAUSE_SEC)
    raise RuntimeError(
        "Could not locate a valid NSE trading day within the last 7 calendar days."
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
    client: httpx.Client, trading_dates: list[date]
) -> int:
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
            resp = client.get(url)
            if resp.status_code != 200 or not resp.text:
                continue
            df = pd.read_csv(io.StringIO(resp.text), skiprows=1)
            df = _clean_dataframe(df)
            if "Client Type" not in df.columns:
                continue
            df = df[df["Client Type"].isin(["Client", "DII", "FII", "Pro"])].copy()
            if len(df) < 4:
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
        except Exception as exc:
            logger.warning("Participant OI failed for %s: %s", td, exc)
    return synced_dates


def _sync_fii_dii_cash(client: httpx.Client) -> int:
    try:
        client.get("https://www.nseindia.com")
        time.sleep(NSE_REQUEST_PAUSE_SEC)
        resp = client.get(
            "https://www.nseindia.com/api/fiidiiTradeReact",
            headers={
                "Accept": "application/json, text/plain, */*",
                "Referer": "https://www.nseindia.com/reports/fii-dii",
            },
        )
        if resp.status_code != 200:
            logger.warning(
                "fiidiiTradeReact returned HTTP %s; skipping cash flows.",
                resp.status_code,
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


def _sync_index_spot_history(
    client: httpx.Client, trading_dates: list[date]
) -> int:
    """Store official exchange index spot closes for the latest 2+ trading days."""
    rows_by_key: dict[tuple[str, str], float] = {}

    # 1) Fetch recent daily closes from yfinance (45d so 20D HV has >=21 trading days)
    try:
        yf_data = yf.download(
            list(INDEX_YF_TICKERS.values()),
            period="45d",
            progress=False,
            auto_adjust=False,
        )
        if not yf_data.empty and "Close" in yf_data:
            closes = yf_data["Close"]
            for sym, ticker in INDEX_YF_TICKERS.items():
                if ticker in closes.columns:
                    series = closes[ticker].dropna()
                    for idx, val in series.items():
                        dt_str = pd.Timestamp(idx).date().isoformat()
                        if float(val) > 0:
                            rows_by_key[(dt_str, sym)] = round(float(val), 2)
    except Exception as exc:
        logger.warning("yfinance index spot download partial failure: %s", exc)

    # 2) Extract exact UndrlygPric from latest fo_contracts already stored
    with get_connection() as conn:
        for r in conn.execute(
            """
            SELECT DISTINCT trade_date, symbol, underlying_price
            FROM fo_contracts
            WHERE instrument IN ('IDO', 'IDF') AND underlying_price > 0
            """
        ).fetchall():
            rows_by_key[(str(r["trade_date"]), str(r["symbol"]))] = float(
                r["underlying_price"]
            )

    # 3) Ensure previous trading day (trading_dates[1]) has official UndrlygPric for all 6 indices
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
                r_nse = client.get(
                    f"https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{yyyymmdd}_F_0000.csv.zip"
                )
                if r_nse.status_code == 200 and r_nse.content:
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
                r_bse = client.get(
                    f"https://www.bseindia.com/download/BhavCopy/Derivative/BhavCopy_BSE_FO_0_0_0_{yyyymmdd}_F_0000.CSV"
                )
                if r_bse.status_code == 200 and r_bse.text:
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
    client: httpx.Client, trade_date: date
) -> tuple[int, int]:
    yyyymmdd = trade_date.strftime("%Y%m%d")
    url = (
        f"https://nsearchives.nseindia.com/content/fo/"
        f"BhavCopy_NSE_FO_0_0_0_{yyyymmdd}_F_0000.csv.zip"
    )
    time.sleep(NSE_REQUEST_PAUSE_SEC)
    resp = client.get(url)
    if resp.status_code != 200 or not resp.content:
        raise RuntimeError(
            f"NSE F&O Bhavcopy HTTP {resp.status_code} for {trade_date}"
        )
    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        csv_name = zf.namelist()[0]
        with zf.open(csv_name) as f:
            df = pd.read_csv(f, low_memory=False)
    return _ingest_udiff_fo(df, trade_date, "NSE")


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
        resp = client.get(url)
        if resp.status_code != 200 or not resp.text:
            logger.warning(
                "BSE F&O Bhavcopy HTTP %s for %s; skipping BSE.",
                resp.status_code,
                trade_date,
            )
            return 0, 0
        df = pd.read_csv(io.StringIO(resp.text), low_memory=False)
        return _ingest_udiff_fo(df, trade_date, "BSE")
    except Exception as exc:
        logger.warning("BSE F&O sync failed gracefully: %s", exc)
        return 0, 0


def _classify_quadrant(rs_ratio: float, rs_momentum: float) -> str:
    if rs_ratio >= 100.0 and rs_momentum >= 100.0:
        return "Leading"
    if rs_ratio >= 100.0 and rs_momentum < 100.0:
        return "Weakening"
    if rs_ratio < 100.0 and rs_momentum < 100.0:
        return "Lagging"
    return "Improving"


def _sync_sector_rrg() -> int:
    tickers = ["^NSEI"] + list(SECTOR_TICKERS.values())
    data = yf.download(tickers, period="3mo", progress=False, auto_adjust=False)
    if data.empty or "Close" not in data:
        return 0

    closes = data["Close"].ffill().dropna(subset=["^NSEI"])
    if "^NSEI" not in closes.columns or len(closes) < 20:
        return 0

    nifty = closes["^NSEI"]
    nifty_hist_rows = [
        (pd.Timestamp(idx).date().isoformat(), "NIFTY", round(float(val), 2))
        for idx, val in nifty.dropna().tail(60).items()
        if float(val) > 0
    ]
    if nifty_hist_rows:
        with get_connection() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO index_history (
                    trade_date, symbol, close_price
                ) VALUES (?, ?, ?)
                """,
                nifty_hist_rows,
            )

    rows = []

    for sector_name, ticker in SECTOR_TICKERS.items():
        if ticker not in closes.columns:
            continue
        sec_close = closes[ticker].dropna()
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

    if rows:
        with get_connection() as conn:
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


def _sync_india_vix(client: httpx.Client) -> tuple[float, float] | None:
    """Fetch India VIX 1Y history, latest close, 1D % change, and 1Y percentile."""
    now_iso = datetime.now(IST).isoformat()
    vix_points: list[tuple[str, float]] = []

    try:
        df = yf.download(
            "^INDIAVIX", period="1y", progress=False, auto_adjust=False
        )
        if not df.empty and "Close" in df:
            close_col = df["Close"]
            if isinstance(close_col, pd.DataFrame):
                series = close_col.iloc[:, 0].dropna()
            else:
                series = close_col.dropna()
            for idx, val in series.items():
                v = float(val)
                if v > 0:
                    vix_points.append(
                        (pd.Timestamp(idx).date().isoformat(), round(v, 2))
                    )
    except Exception as exc:
        logger.warning("yfinance ^INDIAVIX 1Y download failed: %s", exc)

    vix_points.sort(key=lambda x: x[0])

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

    # Fallback via NSE allIndices JSON if yfinance failed
    if latest_val is None:
        try:
            resp = client.get(
                "https://www.nseindia.com/api/allIndices",
                headers={
                    "Accept": "application/json, text/plain, */*",
                    "Referer": "https://www.nseindia.com/",
                },
            )
            if resp.status_code == 200:
                for entry in resp.json().get("data", []):
                    if str(entry.get("index", "")).strip().upper() == "INDIA VIX":
                        last_v = float(entry.get("last", 0) or 0)
                        pct_v = float(entry.get("percentChange", 0) or 0)
                        if last_v > 0:
                            latest_val = round(last_v, 2)
                            chg_pct = round(pct_v, 2)
                            break
        except Exception as exc:
            logger.warning("NSE allIndices India VIX fallback failed: %s", exc)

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
        hist_window = [val for _, val in vix_points[-252:]]
        if len(hist_window) >= 20 and latest_val is not None:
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


def _update_sync_meta(market_date: str, data_mode: str, status_msg: str) -> None:
    now_iso = datetime.now(IST).isoformat()
    with get_connection() as conn:
        conn.executemany(
            """
            INSERT OR REPLACE INTO sync_meta (key, value, updated_at)
            VALUES (?, ?, ?)
            """,
            [
                ("latest_market_date", market_date, now_iso),
                ("data_mode", data_mode, now_iso),
                ("last_sync_status", status_msg, now_iso),
            ],
        )


def run_reserved_sync() -> SyncSummary | None:
    """Execute full sync after caller has already reserved the sync slot."""
    try:
        summary = _run_full_sync_impl()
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


def run_full_sync() -> SyncSummary:
    """Execute full NSE + BSE EOD sync into SQLite."""
    global _SYNC_IN_PROGRESS
    with _SYNC_STATE_LOCK:
        _SYNC_IN_PROGRESS = True
    return _run_full_sync_impl()


def _run_full_sync_impl() -> SyncSummary:
    """Locked worker implementation for full NSE + BSE EOD ingestion."""
    global _SYNC_IN_PROGRESS, _LAST_SYNC_COMPLETED_MONO, _LAST_SYNC_SUCCEEDED
    succeeded = False
    with _SYNC_LOCK:
        try:
            init_db()
            warnings: list[str] = []
            today_ist = datetime.now(IST).date()

            with httpx.Client(
                headers=CHROME_HEADERS, timeout=20.0, follow_redirects=True
            ) as client:
                latest_date, latest_cash_df = _find_latest_trading_day(
                    client, today_ist
                )
                cash_days, cash_rows, trading_dates = _backfill_cash_delivery(
                    client, latest_date, latest_cash_df, target_days=23
                )
                participant_dates = _sync_participant_oi(client, trading_dates)
                if participant_dates == 0:
                    warnings.append("Participant OI unavailable")

                fii_dii_rows = _sync_fii_dii_cash(client)
                if fii_dii_rows == 0:
                    warnings.append("FII/DII cash endpoint skipped")

                nse_syms, nse_contracts = _sync_nse_fo_bhavcopy(
                    client, latest_date
                )
                bse_syms, bse_contracts = _sync_bse_fo_bhavcopy(
                    client, latest_date
                )
                if bse_contracts == 0:
                    warnings.append("BSE F&O Bhavcopy unavailable")

                _sync_index_spot_history(client, trading_dates)
                _sync_index_weights(client)
                _sync_india_vix(client)

            prune_and_export_iv_history(keep_days=260)
            rrg_rows = _sync_sector_rrg()
            if rrg_rows == 0:
                warnings.append("Sector RRG yfinance download empty")

            market_date_str = latest_date.isoformat()
            status_msg = (
                f"ok | date={market_date_str} | nse_fo={nse_syms} ({nse_contracts} contracts) | "
                f"bse_fo={bse_syms} ({bse_contracts} contracts) | cash_days={cash_days} | rrg={rrg_rows}"
            )
            if warnings:
                status_msg += f" | warnings={'; '.join(warnings)}"

            _update_sync_meta(market_date_str, "live", status_msg)
            clear_eod_cache()
            succeeded = True

            return SyncSummary(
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
            )
        finally:
            with _SYNC_STATE_LOCK:
                _SYNC_IN_PROGRESS = False
                _LAST_SYNC_SUCCEEDED = succeeded
                if succeeded:
                    _LAST_SYNC_COMPLETED_MONO = time.monotonic()
