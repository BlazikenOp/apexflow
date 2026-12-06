import csv
import gzip
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

DB_PATH = Path(__file__).resolve().parents[2] / "data" / "apexflow.db"
IV_SEED_PATH = DB_PATH.parent / "iv_history_seed.csv.gz"


def _ensure_db_dir() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection configured with WAL mode and Row factory."""
    _ensure_db_dir()
    conn = sqlite3.connect(str(DB_PATH), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Initialize SQLite schema and indexes if they do not exist."""
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sync_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS cash_delivery (
                trade_date TEXT NOT NULL,
                symbol TEXT NOT NULL,
                series TEXT NOT NULL,
                prev_close REAL NOT NULL,
                close_price REAL NOT NULL,
                ttl_trd_qnty INTEGER NOT NULL,
                deliv_qty INTEGER NOT NULL,
                deliv_per REAL NOT NULL,
                PRIMARY KEY (trade_date, symbol)
            );

            CREATE INDEX IF NOT EXISTS idx_cash_delivery_date
                ON cash_delivery (trade_date);

            CREATE INDEX IF NOT EXISTS idx_cash_delivery_symbol_date
                ON cash_delivery (symbol, trade_date DESC);

            CREATE TABLE IF NOT EXISTS participant_oi (
                trade_date TEXT NOT NULL,
                client_type TEXT NOT NULL,
                fut_idx_long INTEGER NOT NULL,
                fut_idx_short INTEGER NOT NULL,
                fut_stk_long INTEGER NOT NULL,
                fut_stk_short INTEGER NOT NULL,
                opt_idx_call_long INTEGER NOT NULL,
                opt_idx_call_short INTEGER NOT NULL,
                opt_idx_put_long INTEGER NOT NULL,
                opt_idx_put_short INTEGER NOT NULL,
                PRIMARY KEY (trade_date, client_type)
            );

            CREATE TABLE IF NOT EXISTS fii_dii_cash (
                trade_date TEXT NOT NULL,
                category TEXT NOT NULL,
                buy_val REAL NOT NULL,
                sell_val REAL NOT NULL,
                net_val REAL NOT NULL,
                PRIMARY KEY (trade_date, category)
            );

            CREATE TABLE IF NOT EXISTS fo_contracts (
                trade_date TEXT NOT NULL,
                exchange TEXT NOT NULL,
                symbol TEXT NOT NULL,
                instrument TEXT NOT NULL,
                expiry_date TEXT NOT NULL,
                strike_price REAL NOT NULL,
                option_type TEXT NOT NULL,
                close_price REAL NOT NULL,
                prev_close REAL NOT NULL DEFAULT 0,
                underlying_price REAL NOT NULL,
                open_interest INTEGER NOT NULL,
                chg_in_oi INTEGER NOT NULL,
                volume INTEGER NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_fo_contracts_lookup
                ON fo_contracts (trade_date, symbol, expiry_date);

            CREATE TABLE IF NOT EXISTS sector_rrg (
                trade_date TEXT NOT NULL,
                sector TEXT NOT NULL,
                close_price REAL NOT NULL,
                rs_ratio REAL NOT NULL,
                rs_momentum REAL NOT NULL,
                quadrant TEXT NOT NULL,
                PRIMARY KEY (trade_date, sector)
            );

            CREATE TABLE IF NOT EXISTS index_spot_daily (
                trade_date TEXT NOT NULL,
                symbol TEXT NOT NULL,
                close_price REAL NOT NULL,
                PRIMARY KEY (trade_date, symbol)
            );

            CREATE TABLE IF NOT EXISTS index_history (
                trade_date TEXT NOT NULL,
                symbol TEXT NOT NULL,
                close_price REAL NOT NULL,
                PRIMARY KEY (trade_date, symbol)
            );

            CREATE TABLE IF NOT EXISTS index_weights (
                index_name TEXT NOT NULL,
                symbol TEXT NOT NULL,
                sector_weight_pct REAL NOT NULL,
                nifty50_weight_pct REAL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (index_name, symbol)
            );

            CREATE TABLE IF NOT EXISTS iv_history (
                trade_date TEXT NOT NULL,
                symbol TEXT NOT NULL,
                atm_iv REAL NOT NULL,
                PRIMARY KEY (trade_date, symbol)
            );

            CREATE INDEX IF NOT EXISTS idx_iv_history_symbol_date
                ON iv_history (symbol, trade_date DESC);
            """
        )

        # Auto-load pre-seeded 1-year IV history when table is empty
        has_iv = conn.execute("SELECT 1 FROM iv_history LIMIT 1").fetchone()
        if not has_iv and IV_SEED_PATH.exists():
            with gzip.open(IV_SEED_PATH, "rt", encoding="utf-8") as gz_f:
                reader = csv.DictReader(gz_f)
                seed_rows = [
                    (
                        str(r["trade_date"]),
                        str(r["symbol"]),
                        float(r["atm_iv"]),
                    )
                    for r in reader
                    if r.get("trade_date") and r.get("symbol") and r.get("atm_iv")
                ]
            if seed_rows:
                conn.executemany(
                    """
                    INSERT OR IGNORE INTO iv_history (trade_date, symbol, atm_iv)
                    VALUES (?, ?, ?)
                    """,
                    seed_rows,
                )
