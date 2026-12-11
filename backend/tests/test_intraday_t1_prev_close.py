"""Regression tests for T-1 prev_close parity across EOD sync and Intraday LAST_SESSION."""

from __future__ import annotations

import os
import sqlite3
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pandas as pd

from app.db import database as db_mod
from app.services import exchange_sync, intraday

IST = ZoneInfo("Asia/Kolkata")


def _make_multiindex_frames(
    bars_5m: dict[str, list[tuple[str, float, float, float, float]]],
    bars_1d: dict[str, list[tuple[str, float]]],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build yfinance-shaped (Ticker, Field) MultiIndex 5m and 1d DataFrames."""
    cols_5m: dict[tuple[str, str], pd.Series] = {}
    for tk, rows in bars_5m.items():
        idx = pd.DatetimeIndex([pd.Timestamp(r[0]) for r in rows])
        cols_5m[(tk, "Open")] = pd.Series([r[1] for r in rows], index=idx, dtype=float)
        cols_5m[(tk, "High")] = pd.Series([r[2] for r in rows], index=idx, dtype=float)
        cols_5m[(tk, "Low")] = pd.Series([r[3] for r in rows], index=idx, dtype=float)
        cols_5m[(tk, "Close")] = pd.Series([r[4] for r in rows], index=idx, dtype=float)
        cols_5m[(tk, "Volume")] = pd.Series([10000.0 for _ in rows], index=idx, dtype=float)
    df_5m = pd.DataFrame(cols_5m)
    df_5m.columns = pd.MultiIndex.from_tuples(df_5m.columns)

    cols_1d: dict[tuple[str, str], pd.Series] = {}
    for tk, rows in bars_1d.items():
        idx = pd.DatetimeIndex([pd.Timestamp(r[0]) for r in rows])
        cols_1d[(tk, "Open")] = pd.Series([r[1] for r in rows], index=idx, dtype=float)
        cols_1d[(tk, "High")] = pd.Series([r[1] * 1.005 for r in rows], index=idx, dtype=float)
        cols_1d[(tk, "Low")] = pd.Series([r[1] * 0.995 for r in rows], index=idx, dtype=float)
        cols_1d[(tk, "Close")] = pd.Series([r[1] for r in rows], index=idx, dtype=float)
        cols_1d[(tk, "Volume")] = pd.Series([500000.0 for _ in rows], index=idx, dtype=float)
    df_1d = pd.DataFrame(cols_1d)
    df_1d.columns = pd.MultiIndex.from_tuples(df_1d.columns)
    return df_5m, df_1d


class IntradayT1PrevCloseRegressionTests(unittest.TestCase):
    """Verify zero T-2 leakage for indices, sectors, and stocks in LAST_SESSION and EOD sync."""

    def setUp(self) -> None:
        self._tmp_dir = tempfile.TemporaryDirectory()
        self._orig_db_path = db_mod.DB_PATH
        self._test_db_path = Path(self._tmp_dir.name) / "test_apexflow.db"
        db_mod.DB_PATH = self._test_db_path
        db_mod.init_db()
        intraday.clear_intraday_cache()

        self.stocks = {
            "HDFCBANK": (850.0, 854.0, 867.65),
            "RELIANCE": (1270.0, 1278.8, 1284.70),
            "INFY": (1240.0, 1228.0, 1204.00),
            "ICICIBANK": (1650.0, 1660.0, 1674.00),
            "TCS": (3150.0, 3100.0, 3075.00),
            "SBIN": (810.0, 815.0, 822.50),
        }
        self.weights = {sym: round(100.0 / len(self.stocks), 2) for sym in self.stocks}

        # T-2 (Dec 9), T-1 (Dec 10), T (Dec 11) reference levels
        self.t2_indices = {
            "NIFTY": 25963.35,
            "BANKNIFTY": 64295.95,
            "FINNIFTY": 28776.95,
            "SENSEX": 84512.45,
            "INDIAVIX": 14.45,
        }
        self.t1_indices = {
            "NIFTY": 25719.45,
            "BANKNIFTY": 63869.55,
            "FINNIFTY": 28524.75,
            "SENSEX": 83839.77,
            "INDIAVIX": 14.52,
        }
        self.t0_indices = {
            "NIFTY": 25921.80,
            "BANKNIFTY": 64552.90,
            "FINNIFTY": 28920.05,
            "SENSEX": 84605.19,
            "INDIAVIX": 14.85,
        }

        self.t2_sectors = {
            "NIFTY BANK": 64295.95,
            "NIFTY IT": 35143.75,
            "NIFTY PHARMA": 30392.10,
            "NIFTY AUTO": 28259.00,
            "NIFTY METAL": 11938.50,
            "NIFTY FMCG": 49261.80,
            "NIFTY ENERGY": 36945.00,
            "NIFTY REALTY": 942.05,
        }
        self.t1_sectors = {
            "NIFTY BANK": 63869.55,
            "NIFTY IT": 34495.10,
            "NIFTY PHARMA": 30259.00,
            "NIFTY AUTO": 28235.90,
            "NIFTY METAL": 11744.85,
            "NIFTY FMCG": 49034.35,
            "NIFTY ENERGY": 36734.00,
            "NIFTY REALTY": 936.00,
        }
        self.t0_sectors = {
            "NIFTY BANK": 64552.90,
            "NIFTY IT": 34191.60,
            "NIFTY PHARMA": 30224.45,
            "NIFTY AUTO": 28700.35,
            "NIFTY METAL": 11642.25,
            "NIFTY FMCG": 49150.25,
            "NIFTY ENERGY": 36702.10,
            "NIFTY REALTY": 946.55,
        }

    def tearDown(self) -> None:
        intraday.clear_intraday_cache()
        db_mod.DB_PATH = self._orig_db_path
        self._tmp_dir.cleanup()

    def _seed_base_db(
        self,
        *,
        poison_nifty_index_history: bool = False,
        lag_index_history_t1: bool = False,
        sector_rrg_mode: str = "valid",
    ) -> None:
        """Populate SQLite with T-2/T-1 cash_delivery and fo_contracts plus configurable index_history/sector_rrg."""
        with db_mod.get_connection() as conn:
            # cash_delivery for 2026-12-09 and 2026-12-10
            for sym, (c9, c10, _) in self.stocks.items():
                conn.execute(
                    "INSERT INTO cash_delivery VALUES (?, ?, 'EQ', ?, ?, 1000000, 500000, 50.0)",
                    ("2026-12-09", sym, c9 * 0.99, c9),
                )
                conn.execute(
                    "INSERT INTO cash_delivery VALUES (?, ?, 'EQ', ?, ?, 1200000, 600000, 50.0)",
                    ("2026-12-10", sym, c9, c10),
                )

            # fo_contracts (authoritative F&O Bhavcopy spots on 2026-12-09 & 2026-12-10)
            for td, spot_map in (("2026-12-09", self.t2_indices), ("2026-12-10", self.t1_indices)):
                for sym in ("NIFTY", "BANKNIFTY", "FINNIFTY", "SENSEX"):
                    exch = "BSE" if sym == "SENSEX" else "NSE"
                    spot = spot_map[sym]
                    strike = round(spot / 100.0) * 100.0
                    for ot in ("CE", "PE"):
                        conn.execute(
                            """
                            INSERT INTO fo_contracts (
                                trade_date, exchange, symbol, instrument, expiry_date,
                                strike_price, option_type, close_price, prev_close,
                                underlying_price, open_interest, chg_in_oi, volume
                            ) VALUES (?, ?, ?, 'IDO', '2026-12-24', ?, ?, 120.0, 100.0, ?, 500000, 10000, 100000)
                            """,
                            (td, exch, sym, strike, ot, spot),
                        )

            # index_history: always has T-2; T-1 may be omitted or poisoned for NIFTY
            for sym, val in self.t2_indices.items():
                conn.execute(
                    "INSERT INTO index_history VALUES ('2026-12-09', ?, ?)",
                    (sym, val),
                )
            if not lag_index_history_t1:
                for sym, val in self.t1_indices.items():
                    stored = self.t2_indices["NIFTY"] if (poison_nifty_index_history and sym == "NIFTY") else val
                    conn.execute(
                        "INSERT INTO index_history VALUES ('2026-12-10', ?, ?)",
                        (sym, stored),
                    )

            # sector_rrg: always has T-2; T-1 may be valid, lagged (missing), or duplicate-poisoned
            for sec, val in self.t2_sectors.items():
                conn.execute(
                    "INSERT INTO sector_rrg VALUES ('2026-12-09', ?, ?, 100.0, 100.0, 'Leading')",
                    (sec, val),
                )
            if sector_rrg_mode == "valid":
                for sec, val in self.t1_sectors.items():
                    conn.execute(
                        "INSERT INTO sector_rrg VALUES ('2026-12-10', ?, ?, 100.1, 100.1, 'Leading')",
                        (sec, val),
                    )
            elif sector_rrg_mode == "duplicate_t2":
                for sec, val in self.t2_sectors.items():
                    conn.execute(
                        "INSERT INTO sector_rrg VALUES ('2026-12-10', ?, ?, 99.8, 99.8, 'Lagging')",
                        (sec, val),
                    )

            conn.execute(
                "INSERT OR REPLACE INTO sync_meta VALUES ('latest_market_date', '2026-12-10', '2026-12-11T00:50:00+05:30')"
            )
            conn.execute(
                "INSERT OR REPLACE INTO sync_meta VALUES ('india_vix_value', '14.52', '2026-12-11T00:50:00+05:30')"
            )
            conn.execute(
                "INSERT OR REPLACE INTO sync_meta VALUES ('india_vix_chg_pct', '0.48', '2026-12-11T00:50:00+05:30')"
            )

    def _build_frames(self, include_t1_in_1d: bool = True) -> tuple[pd.DataFrame, pd.DataFrame]:
        bars_5m: dict[str, list[tuple[str, float, float, float, float]]] = {}
        bars_1d: dict[str, list[tuple[str, float]]] = {}

        idx_tk_map = {
            **intraday.INTRADAY_INDEX_TICKERS,
            "INDIAVIX": intraday.INDIA_VIX_TICKER,
        }
        for sym, tk in idx_tk_map.items():
            v9, v10, v11 = self.t2_indices[sym], self.t1_indices[sym], self.t0_indices[sym]
            bars_5m[tk] = [
                ("2026-12-10 09:15:00+05:30", v10 * 1.001, v10 * 1.003, v10 * 0.998, v10 * 1.001),
                ("2026-12-10 15:25:00+05:30", v10, v10 * 1.001, v10 * 0.999, v10),
                ("2026-12-11 09:15:00+05:30", v10 * 0.996, v11 * 1.001, v10 * 0.994, v10 * 0.998),
                ("2026-12-11 15:25:00+05:30", v11 * 0.999, v11 * 1.001, v11 * 0.998, v11),
            ]
            bars_1d[tk] = (
                [("2026-12-09", v9), ("2026-12-10", v10), ("2026-12-11", v11)]
                if include_t1_in_1d
                else [("2026-12-09", v9), ("2026-12-11", v11)]
            )

        for sec, tk in intraday.SECTOR_TICKERS.items():
            if tk in bars_5m:
                continue
            v9, v10, v11 = self.t2_sectors[sec], self.t1_sectors[sec], self.t0_sectors[sec]
            bars_5m[tk] = [
                ("2026-12-10 15:25:00+05:30", v10, v10 * 1.001, v10 * 0.999, v10),
                ("2026-12-11 15:25:00+05:30", v11, v11 * 1.001, v11 * 0.999, v11),
            ]
            bars_1d[tk] = (
                [("2026-12-09", v9), ("2026-12-10", v10), ("2026-12-11", v11)]
                if include_t1_in_1d
                else [("2026-12-09", v9), ("2026-12-11", v11)]
            )

        for sym, (c9, c10, c11) in self.stocks.items():
            tk = f"{sym}.NS"
            bars_5m[tk] = [
                ("2026-12-10 15:25:00+05:30", c10, c10 * 1.002, c10 * 0.998, c10),
                ("2026-12-11 09:15:00+05:30", c10, c10 * 1.002, c10 * 0.998, c10),
                ("2026-12-11 15:25:00+05:30", c11, c11 * 1.002, c11 * 0.998, c11),
            ]
            bars_1d[tk] = (
                [("2026-12-09", c9), ("2026-12-10", c10), ("2026-12-11", c11)]
                if include_t1_in_1d
                else [("2026-12-09", c9), ("2026-12-11", c11)]
            )

        return _make_multiindex_frames(bars_5m, bars_1d)

    def test_last_session_recovers_from_poisoned_index_history_and_duplicate_sector_rrg(self) -> None:
        """Exact Dec 11 incident repro: index_history NIFTY=T-2 & sector_rrg=T-2 under T-1."""
        self._seed_base_db(
            poison_nifty_index_history=True,
            lag_index_history_t1=False,
            sector_rrg_mode="duplicate_t2",
        )
        b5, b1 = self._build_frames(include_t1_in_1d=True)
        eod_ctx = intraday._load_settled_eod_context(list(self.stocks.keys()))

        pulse = intraday._assemble_intraday_pulse_from_frames(
            batch_5m=b5,
            batch_1d=b1,
            n50_weights=self.weights,
            eod_ctx=eod_ctx,
            market_status="CLOSED",
            session_state="LAST_SESSION",
            session_elapsed_pct=1.0,
            fetched_at_ist="17:26:00 IST",
            now_ist_date=date(2026, 12, 11),
            use_nse_settled_quote=False,
            allow_single_ticker_fallback=False,
        )
        self.assertIsNotNone(pulse)
        cards = {c.symbol: c for c in pulse.indices}
        self.assertEqual(cards["NIFTY"].prev_close, 25719.45)
        self.assertEqual(cards["NIFTY"].chg_pts, 202.35)
        self.assertEqual(cards["NIFTY"].chg_pct, 0.79)
        self.assertEqual(pulse.nifty_vix_regime.label, "Call Buying / Event Hedge")

        self.assertEqual(cards["BANKNIFTY"].prev_close, 63869.55)
        self.assertEqual(cards["BANKNIFTY"].chg_pct, 1.07)

        sec_map = {s.name: s for s in pulse.sectors}
        self.assertEqual(sec_map["NIFTY BANK"].ltp, cards["BANKNIFTY"].ltp)
        self.assertEqual(sec_map["NIFTY BANK"].chg_pct, 1.07)

        for sec, exp_prev in self.t1_sectors.items():
            exp_ltp = self.t0_sectors[sec]
            exp_pct = round(((exp_ltp - exp_prev) / exp_prev) * 100.0, 2)
            self.assertEqual(sec_map[sec].chg_pct, exp_pct, f"Sector mismatch for {sec}")

    def test_last_session_lagging_index_history_and_sector_rrg_never_uses_fast_info(self) -> None:
        """When index_history/sector_rrg lack T-1 AND batch_1d omits T-1, fo_contracts + 5m T-1 block T-2 fast_info."""
        self._seed_base_db(
            poison_nifty_index_history=False,
            lag_index_history_t1=True,
            sector_rrg_mode="lagging",
        )
        b5, b1 = self._build_frames(include_t1_in_1d=False)
        eod_ctx = intraday._load_settled_eod_context(list(self.stocks.keys()))

        class _PoisonedTicker:
            def __init__(self, sym: str) -> None:
                self.sym = sym
                self.fast_info = type(
                    "FI",
                    (),
                    {"regular_market_previous_close": 25963.35},
                )()

            def history(self, **_kwargs):
                # Omit 2026-12-10, keep 2026-12-09 and 2026-12-11
                idx = pd.DatetimeIndex(["2026-12-09 00:00:00+05:30", "2026-12-11 00:00:00+05:30"])
                return pd.DataFrame({"Close": [25963.35, 25921.80]}, index=idx)

        with patch("app.services.intraday.yf.Ticker", side_effect=_PoisonedTicker):
            pulse = intraday._assemble_intraday_pulse_from_frames(
                batch_5m=b5,
                batch_1d=b1,
                n50_weights=self.weights,
                eod_ctx=eod_ctx,
                market_status="CLOSED",
                session_state="LAST_SESSION",
                session_elapsed_pct=1.0,
                fetched_at_ist="17:26:00 IST",
                now_ist_date=date(2026, 12, 11),
                use_nse_settled_quote=False,
                allow_single_ticker_fallback=True,
            )

        self.assertIsNotNone(pulse)
        cards = {c.symbol: c for c in pulse.indices}
        self.assertEqual(cards["NIFTY"].prev_close, 25719.45)
        self.assertEqual(cards["BANKNIFTY"].prev_close, 63869.55)
        self.assertEqual(cards["FINNIFTY"].prev_close, 28524.75)
        self.assertEqual(cards["SENSEX"].prev_close, 83839.77)

        sec_map = {s.name: s for s in pulse.sectors}
        self.assertEqual(sec_map["NIFTY BANK"].chg_pct, 1.07)
        for sec, exp_prev in self.t1_sectors.items():
            exp_pct = round(((self.t0_sectors[sec] - exp_prev) / exp_prev) * 100.0, 2)
            self.assertEqual(sec_map[sec].chg_pct, exp_pct, f"Lagging sector leaked T-2 for {sec}")

    def test_extract_1d_settled_close_blocks_t2_when_t1_omitted(self) -> None:
        df = pd.DataFrame(
            {"Close": [25963.35, 25921.80]},
            index=pd.DatetimeIndex(["2026-12-09", "2026-12-11"]),
        )
        self.assertEqual(
            intraday._extract_1d_settled_close(df, date(2026, 12, 11), expected_prev_dt=date(2026, 12, 10)),
            (25921.80, 0.0),
        )
        self.assertEqual(
            intraday._extract_1d_settled_close(df, date(2026, 12, 11), expected_prev_dt=None),
            (25921.80, 0.0),
        )

    def test_nse_all_indices_key_map_populates_both_banknifty_and_nifty_bank(self) -> None:
        sample_payload = {
            "timestamp": "11-Dec-2026 15:30",
            "data": [
                {"index": "NIFTY 50", "last": 25921.8, "previousClose": 25719.45},
                {"index": "NIFTY BANK", "last": 64552.9, "previousClose": 63869.55},
                {"index": "NIFTY IT", "last": 34191.6, "previousClose": 34495.1},
            ],
        }

        class _MockResp:
            status_code = 200

            def json(self):
                return sample_payload

        class _MockClient:
            def __init__(self, **_kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def get(self, *_args, **_kwargs):
                return _MockResp()

        with patch("app.services.intraday.httpx.Client", _MockClient):
            quotes = intraday._fetch_nse_settled_all_indices(date(2026, 12, 11))

        self.assertEqual(quotes["NIFTY"], (25921.8, 25719.45))
        self.assertEqual(quotes["BANKNIFTY"], (64552.9, 63869.55))
        self.assertEqual(quotes["NIFTY BANK"], (64552.9, 63869.55))
        self.assertEqual(quotes["NIFTY IT"], (34191.6, 34495.1))

    def test_exchange_sync_never_writes_lagged_yahoo_t1_under_t(self) -> None:
        """Simulate Yahoo lagging on latest_date (returning NaN or T-1 prices) while NSE CSV/F&O have T."""
        csv_text = "\n".join(
            [
                "Index Name,Index Date,Open Index Value,High Index Value,Low Index Value,Closing Index Value,Points Change,Change(%)",
                "Nifty 50,10-12-2026,25891.15,26008.25,25704.4,25719.45,-243.9,-0.94",
                "Nifty Bank,10-12-2026,64102.45,64492.4,63833.45,63869.55,-426.4,-0.66",
                "Nifty IT,10-12-2026,34887.5,34887.5,34330.9,34495.1,-648.65,-1.85",
                "Nifty Pharma,10-12-2026,30376.55,30511.85,30203.85,30259.0,-133.1,-0.44",
                "Nifty Auto,10-12-2026,28232.45,28543.15,28203.4,28235.9,-23.1,-0.08",
                "Nifty Metal,10-12-2026,11924.2,11930.25,11736.25,11744.85,-193.65,-1.62",
                "Nifty FMCG,10-12-2026,49147.35,49420.7,48952.9,49034.35,-227.45,-0.46",
                "Nifty Energy,10-12-2026,37058.5,37245.3,36688.75,36734.0,-211.0,-0.57",
                "Nifty Realty,10-12-2026,939.5,952.2,932.3,936.0,-6.05,-0.64",
                "India VIX,10-12-2026,14.45,14.69,13.93,14.52,0.07,0.48",
            ]
        )
        idx_map, sec_map = exchange_sync.parse_nse_ind_close_all(csv_text, date(2026, 12, 10))
        self.assertEqual(idx_map["NIFTY"], 25719.45)
        self.assertEqual(idx_map["BANKNIFTY"], 63869.55)
        self.assertEqual(idx_map["INDIAVIX"], 14.52)
        self.assertEqual(sec_map["NIFTY BANK"], 63869.55)
        self.assertEqual(sec_map["NIFTY IT"], 34495.10)

        # Build 25 historical days ending 2026-12-09 + NaN row on 2026-12-10 (exact ffill trigger)
        hist_dates = pd.bdate_range("2026-11-05", "2026-12-09")
        yf_cols: dict[tuple[str, str], pd.Series] = {}
        all_tks = ["^NSEI", *exchange_sync.SECTOR_TICKERS.values()]
        idx_all = hist_dates.append(pd.DatetimeIndex(["2026-12-10"]))
        for tk in all_tks:
            base = 25000.0 if tk == "^NSEI" else 30000.0
            vals = [base + i * 10.0 for i in range(len(hist_dates))] + [float("nan")]
            yf_cols[("Close", tk)] = pd.Series(vals, index=idx_all, dtype=float)
        fake_yf = pd.DataFrame(yf_cols)
        fake_yf.columns = pd.MultiIndex.from_tuples(fake_yf.columns)

        # Pre-seed poisoned 2026-12-10 in index_history & sector_rrg
        self._seed_base_db(poison_nifty_index_history=True, sector_rrg_mode="duplicate_t2")

        official_idx = {("2026-12-10", k): v for k, v in idx_map.items()}
        official_sec = {("2026-12-10", k): v for k, v in sec_map.items()}

        with patch("app.services.exchange_sync.yf.download", return_value=fake_yf):
            # Case A: official NSE CSV available -> writes exact 2026-12-10 closes and preserves NIFTY=25719.45
            with db_mod.get_connection() as conn:
                conn.execute("INSERT OR REPLACE INTO index_history VALUES ('2026-12-10', 'NIFTY', 25719.45)")
            written = exchange_sync._sync_sector_rrg(
                official_index_closes=official_idx,
                official_sector_closes=official_sec,
                latest_date=date(2026, 12, 10),
            )
            self.assertGreater(written, 0)

        with db_mod.get_connection() as conn:
            nifty_10 = conn.execute(
                "SELECT close_price FROM index_history WHERE symbol='NIFTY' AND trade_date='2026-12-10'"
            ).fetchone()["close_price"]
            sec_10 = {
                r["sector"]: r["close_price"]
                for r in conn.execute("SELECT sector, close_price FROM sector_rrg WHERE trade_date='2026-12-10'").fetchall()
            }
        self.assertEqual(nifty_10, 25719.45)
        self.assertEqual(sec_10["NIFTY BANK"], 63869.55)
        self.assertEqual(sec_10["NIFTY IT"], 34495.10)

        # Case B: if Yahoo explicitly duplicated 2026-12-09 onto 2026-12-10 and official CSV wasn't present,
        # _filter_yahoo_series must refuse to store 2026-12-09's close under 2026-12-10.
        dup_series = pd.Series(
            [25935.35, 25963.35, 25963.35],
            index=pd.DatetimeIndex(["2026-12-08", "2026-12-09", "2026-12-10"]),
        )
        filtered = exchange_sync._filter_yahoo_series(dup_series, latest_date=date(2026, 12, 10))
        self.assertNotIn("2026-12-10", filtered)

    def test_ind_close_all_t1_resolves_sectors_before_stale_batch_1d(self) -> None:
        """When sector_rrg lags or duplicates T-2 and batch_1d lags, NSE ind_close_all CSV resolves T-1 cleanly."""
        self._seed_base_db(
            poison_nifty_index_history=True,
            lag_index_history_t1=False,
            sector_rrg_mode="duplicate_t2",
        )
        b5, b1 = self._build_frames(include_t1_in_1d=False)
        eod_ctx = intraday._load_settled_eod_context(list(self.stocks.keys()))

        ind_csv_t1 = "\n".join(
            [
                "Index Name,Index Date,Open Index Value,High Index Value,Low Index Value,Closing Index Value",
                "Nifty 50,10-12-2026,25891.15,26008.25,25704.4,25719.45",
                "Nifty Bank,10-12-2026,64102.45,64492.4,63833.45,63869.55",
                "Nifty IT,10-12-2026,34887.5,34887.5,34330.9,34495.1",
                "Nifty Pharma,10-12-2026,30376.55,30511.85,30203.85,30259.0",
                "Nifty Auto,10-12-2026,28232.45,28543.15,28203.4,28235.9",
                "Nifty Metal,10-12-2026,11924.2,11930.25,11736.25,11744.85",
                "Nifty FMCG,10-12-2026,49147.35,49420.7,48952.9,49034.35",
                "Nifty Energy,10-12-2026,37058.5,37245.3,36688.75,36734.0",
                "Nifty Realty,10-12-2026,939.5,952.2,932.3,936.0",
                "India VIX,10-12-2026,14.45,14.69,13.93,14.52",
            ]
        )

        class _MockResp:
            def __init__(self, status_code: int, text: str = "", json_data=None):
                self.status_code = status_code
                self.text = text
                self._json_data = json_data

            def json(self):
                return self._json_data

        class _MockClient:
            def __init__(self, **_kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def get(self, url: str, **_kwargs):
                if "ind_close_all_10122026.csv" in url:
                    return _MockResp(200, text=ind_csv_t1)
                if "allIndices" in url:
                    return _MockResp(
                        200,
                        json_data={
                            "timestamp": "11-Dec-2026 15:30",
                            "data": [
                                {"index": "NIFTY 50", "last": 25921.8, "previousClose": 25719.45},
                                {"index": "NIFTY BANK", "last": 64552.9, "previousClose": 63869.55},
                                {"index": "NIFTY FINANCIAL SERVICES", "last": 28920.05, "previousClose": 28524.75},
                                {"index": "INDIA VIX", "last": 14.85, "previousClose": 14.52},
                                {"index": "NIFTY IT", "last": 34191.6, "previousClose": 34495.1},
                                {"index": "NIFTY PHARMA", "last": 30224.45, "previousClose": 30259.0},
                                {"index": "NIFTY AUTO", "last": 28700.35, "previousClose": 28235.9},
                                {"index": "NIFTY METAL", "last": 11642.25, "previousClose": 11744.85},
                                {"index": "NIFTY FMCG", "last": 49150.25, "previousClose": 49034.35},
                                {"index": "NIFTY ENERGY", "last": 36702.1, "previousClose": 36734.0},
                                {"index": "NIFTY REALTY", "last": 946.55, "previousClose": 936.0},
                            ],
                        },
                    )
                return _MockResp(404)

        with patch("app.services.intraday.httpx.Client", _MockClient):
            pulse = intraday._assemble_intraday_pulse_from_frames(
                batch_5m=b5,
                batch_1d=b1,
                n50_weights=self.weights,
                eod_ctx=eod_ctx,
                market_status="CLOSED",
                session_state="LAST_SESSION",
                session_elapsed_pct=1.0,
                fetched_at_ist="17:26:00 IST",
                now_ist_date=date(2026, 12, 11),
                use_nse_settled_quote=True,
                allow_single_ticker_fallback=False,
            )

        self.assertIsNotNone(pulse)
        sec_map = {s.name: s for s in pulse.sectors}
        for sec, exp_prev in self.t1_sectors.items():
            exp_pct = round(((self.t0_sectors[sec] - exp_prev) / exp_prev) * 100.0, 2)
            self.assertEqual(sec_map[sec].chg_pct, exp_pct)

    def test_eod_fallback_pulse_prefers_fo_contracts_and_aligns_nifty_bank(self) -> None:
        self._seed_base_db(
            poison_nifty_index_history=True,
            lag_index_history_t1=False,
            sector_rrg_mode="duplicate_t2",
        )
        eod_ctx = intraday._load_settled_eod_context(list(self.stocks.keys()))
        fallback = intraday._build_eod_fallback_pulse(
            n50_weights=self.weights,
            eod_ctx=eod_ctx,
            market_status="CLOSED",
            session_state="LAST_SESSION",
            session_elapsed_pct=1.0,
            fetched_at_ist="17:26:00 IST",
        )
        cards = {c.symbol: c for c in fallback.indices}
        self.assertEqual(cards["NIFTY"].ltp, 25719.45)
        self.assertEqual(cards["NIFTY"].prev_close, 25963.35)
        sec_map = {s.name: s for s in fallback.sectors}
        self.assertEqual(sec_map["NIFTY BANK"].ltp, cards["BANKNIFTY"].ltp)
        self.assertEqual(sec_map["NIFTY BANK"].chg_pct, cards["BANKNIFTY"].chg_pct)


if __name__ == "__main__":
    unittest.main()
