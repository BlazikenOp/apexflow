"""Resumable 1-Year (252 trading day) NSE & BSE Benchmark ATM IV Backfill Script.

Run from `/backend`:
    python -m scripts.backfill_iv
"""

import io
import time
import zipfile
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pandas as pd

from app.db.database import get_connection, init_db
from app.services.iv_engine import (
    extract_daily_benchmark_ivs,
    prune_and_export_iv_history,
)

IST = ZoneInfo("Asia/Kolkata")
TARGET_TRADING_DAYS = 252
MAX_CALENDAR_LOOKBACK = 380
REQUEST_PAUSE_SEC = 0.4

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
}


def _fetch_with_retry(
    client: httpx.Client, url: str, max_retries: int = 2
) -> httpx.Response | None:
    for attempt in range(max_retries + 1):
        try:
            resp = client.get(url)
            if resp.status_code == 200:
                return resp
            if resp.status_code in (404, 400):
                return None
            if attempt < max_retries:
                time.sleep(1.0)
        except httpx.TimeoutException:
            if attempt < max_retries:
                time.sleep(1.5)
        except Exception:
            return None
    return None


def main() -> int:
    init_db()
    today_ist = datetime.now(IST).date()

    with get_connection() as conn:
        existing_dates = {
            str(r["trade_date"])
            for r in conn.execute(
                """
                SELECT trade_date
                FROM iv_history
                GROUP BY trade_date
                HAVING COUNT(*) >= 10
                """
            ).fetchall()
        }

    collected_days = 0
    total_saved = 0
    print(f"Starting resumable 1-year ATM IV backfill (target {TARGET_TRADING_DAYS} trading days)...")

    with httpx.Client(headers=HEADERS, timeout=20.0, follow_redirects=True) as client:
        for offset in range(0, MAX_CALENDAR_LOOKBACK + 1):
            if collected_days >= TARGET_TRADING_DAYS:
                break

            candidate = today_ist - timedelta(days=offset)
            if candidate.weekday() >= 5:
                continue

            iso_date = candidate.isoformat()
            if iso_date in existing_dates:
                collected_days += 1
                print(f"[{collected_days}/{TARGET_TRADING_DAYS}] {iso_date}: already cached, skipping")
                continue

            yyyymmdd = candidate.strftime("%Y%m%d")
            nse_url = (
                f"https://nsearchives.nseindia.com/content/fo/"
                f"BhavCopy_NSE_FO_0_0_0_{yyyymmdd}_F_0000.csv.zip"
            )
            time.sleep(REQUEST_PAUSE_SEC)
            r_nse = _fetch_with_retry(client, nse_url)
            if r_nse is None or not r_nse.content:
                continue

            try:
                with zipfile.ZipFile(io.BytesIO(r_nse.content)) as zf:
                    csv_name = zf.namelist()[0]
                    with zf.open(csv_name) as f:
                        df_nse = pd.read_csv(f, low_memory=False)
            except Exception as exc:
                print(f"  {iso_date}: NSE zip parse failed ({exc}), skipping")
                continue

            iv_rows = extract_daily_benchmark_ivs(df_nse, iso_date, exchange="NSE")
            del df_nse
            if not iv_rows:
                continue

            # Optional BSE F&O Bhavcopy for SENSEX & BANKEX
            time.sleep(REQUEST_PAUSE_SEC)
            bse_url = (
                f"https://www.bseindia.com/download/BhavCopy/Derivative/"
                f"BhavCopy_BSE_FO_0_0_0_{yyyymmdd}_F_0000.CSV"
            )
            r_bse = _fetch_with_retry(client, bse_url, max_retries=1)
            if r_bse is not None and r_bse.text:
                try:
                    df_bse = pd.read_csv(io.StringIO(r_bse.text), low_memory=False)
                    iv_rows.extend(
                        extract_daily_benchmark_ivs(df_bse, iso_date, exchange="BSE")
                    )
                    del df_bse
                except Exception:
                    pass

            with get_connection() as conn:
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO iv_history (trade_date, symbol, atm_iv)
                    VALUES (?, ?, ?)
                    """,
                    iv_rows,
                )

            existing_dates.add(iso_date)
            collected_days += 1
            total_saved += len(iv_rows)
            print(
                f"[{collected_days}/{TARGET_TRADING_DAYS}] {iso_date}: saved {len(iv_rows)} symbols"
            )

    exported = prune_and_export_iv_history(keep_days=260)
    print(
        f"Backfill complete: {collected_days} trading days covered ({total_saved} new symbol-day IVs), "
        f"exported {exported} total rows to seed CSV."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
