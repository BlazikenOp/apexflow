import csv
import gzip
import logging
import os
import sqlite3
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import httpx

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).resolve().parents[2] / "data" / "apexflow.db"
IV_SEED_PATH = DB_PATH.parent / "iv_history_seed.csv.gz"
_DB_SWAP_LOCK = threading.Lock()
_REQUIRED_TABLES = ("sync_meta", "cash_delivery", "fo_contracts", "participant_oi")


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


def _remove_sidecar_files(db_path: Path) -> None:
    """Delete stale SQLite WAL/SHM/journal sidecar files before an atomic DB swap."""
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = Path(f"{db_path}{suffix}")
        try:
            if sidecar.exists():
                sidecar.unlink()
        except OSError as exc:
            logger.warning("Could not remove SQLite sidecar %s: %s", sidecar, exc)


def validate_sqlite_file(candidate_path: Path) -> dict[str, Any]:
    """Verify PRAGMA integrity_check, required tables, and market rows on a SQLite file."""
    conn = sqlite3.connect(str(candidate_path), timeout=15.0)
    try:
        integrity_row = conn.execute("PRAGMA integrity_check;").fetchone()
        integrity = str(integrity_row[0]) if integrity_row else ""
        if integrity.lower() != "ok":
            raise ValueError(f"SQLite integrity_check failed: {integrity}")

        tables = {
            str(r[0])
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        missing = [t for t in _REQUIRED_TABLES if t not in tables]
        if missing:
            raise ValueError(f"Candidate SQLite missing required tables: {missing}")

        cash_count = int(conn.execute("SELECT COUNT(*) FROM cash_delivery").fetchone()[0])
        fo_count = int(conn.execute("SELECT COUNT(*) FROM fo_contracts").fetchone()[0])
        if cash_count <= 0 or fo_count <= 0:
            raise ValueError(
                f"Candidate SQLite has empty core tables (cash={cash_count}, fo={fo_count})"
            )

        meta_row = conn.execute(
            "SELECT value FROM sync_meta WHERE key='latest_market_date'"
        ).fetchone()
        market_date = str(meta_row[0]) if meta_row and meta_row[0] else None
        if not market_date:
            max_fo = conn.execute("SELECT MAX(trade_date) FROM fo_contracts").fetchone()
            market_date = str(max_fo[0]) if max_fo and max_fo[0] else ""

        # Ensure zero pending WAL before atomic replace
        conn.execute("PRAGMA journal_mode=DELETE;")
        conn.commit()
        return {
            "market_date": market_date,
            "cash_count": cash_count,
            "fo_count": fo_count,
        }
    finally:
        conn.close()


def atomic_swap_database_from_bytes(
    raw_bytes: bytes, min_market_date: str | None = None
) -> dict[str, Any]:
    """Validate (and gunzip if needed) a SQLite snapshot and atomically replace DB_PATH."""
    if not raw_bytes:
        raise ValueError("Empty database payload")

    payload = (
        gzip.decompress(raw_bytes)
        if raw_bytes[:2] == b"\x1f\x8b"
        else raw_bytes
    )
    if not payload.startswith(b"SQLite format 3\x00"):
        raise ValueError("Payload is not a valid SQLite 3 database")

    _ensure_db_dir()
    fd, tmp_name = tempfile.mkstemp(
        prefix=".apexflow_swap_", suffix=".db", dir=str(DB_PATH.parent)
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())

        info = validate_sqlite_file(tmp_path)
        remote_dt = str(info.get("market_date") or "")
        if min_market_date and remote_dt and remote_dt < min_market_date:
            raise ValueError(
                f"Snapshot date {remote_dt} is older than existing local DB {min_market_date}"
            )

        with _DB_SWAP_LOCK:
            if DB_PATH.exists():
                try:
                    existing_conn = sqlite3.connect(str(DB_PATH), timeout=10.0)
                    try:
                        existing_conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
                    finally:
                        existing_conn.close()
                except Exception:
                    pass
            _remove_sidecar_files(DB_PATH)
            os.replace(tmp_path, DB_PATH)
            _remove_sidecar_files(DB_PATH)

        init_db()
        logger.info(
            "Atomically swapped SQLite database (market_date=%s, cash=%d, fo=%d)",
            info["market_date"],
            info["cash_count"],
            info["fo_count"],
        )
        return info
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def export_clean_sqlite_snapshot(dest_gz_path: Path) -> Path:
    """Checkpoint WAL, export a WAL-free VACUUMed snapshot, validate it, and gzip-compress."""
    dest_gz_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_db_name = tempfile.mkstemp(
        prefix=".apexflow_export_", suffix=".db", dir=str(dest_gz_path.parent)
    )
    os.close(fd)
    tmp_db_path = Path(tmp_db_name)
    tmp_gz_path = Path(f"{dest_gz_path}.tmp")

    try:
        src_conn = sqlite3.connect(str(DB_PATH), timeout=30.0)
        try:
            src_conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            dst_conn = sqlite3.connect(str(tmp_db_path), timeout=30.0)
            try:
                src_conn.backup(dst_conn)
            finally:
                dst_conn.close()
        finally:
            src_conn.close()

        clean_conn = sqlite3.connect(str(tmp_db_path), timeout=30.0)
        try:
            clean_conn.execute("PRAGMA journal_mode=DELETE;")
            clean_conn.execute("VACUUM;")
            clean_conn.commit()
        finally:
            clean_conn.close()

        _remove_sidecar_files(tmp_db_path)
        validate_sqlite_file(tmp_db_path)

        with open(tmp_db_path, "rb") as src_f, gzip.open(
            tmp_gz_path, "wb", compresslevel=6
        ) as gz_f:
            while True:
                chunk = src_f.read(1024 * 1024)
                if not chunk:
                    break
                gz_f.write(chunk)

        os.replace(tmp_gz_path, dest_gz_path)
        return dest_gz_path
    finally:
        for p in (tmp_db_path, tmp_gz_path):
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass


def get_local_latest_market_date() -> str | None:
    """Read latest_market_date (or MAX fo_contracts trade_date) from local SQLite if present."""
    if not DB_PATH.exists():
        return None
    try:
        with get_connection() as conn:
            row = conn.execute(
                "SELECT value FROM sync_meta WHERE key='latest_market_date'"
            ).fetchone()
            if row and row["value"]:
                return str(row["value"])
            fo_row = conn.execute(
                "SELECT MAX(trade_date) AS d FROM fo_contracts"
            ).fetchone()
            return str(fo_row["d"]) if fo_row and fo_row["d"] else None
    except Exception:
        return None


def pull_release_db_if_needed(
    expected_market_date: str | None = None,
    db_url: str | None = None,
    timeout_sec: float = 10.0,
    force: bool = False,
) -> dict[str, Any] | None:
    """Download remote apexflow.db.gz release asset when local DB is missing or stale."""
    target_url = (db_url or os.getenv("APEXFLOW_DB_URL", "")).strip()
    if not target_url:
        return None

    local_date = get_local_latest_market_date()
    if not force and local_date and expected_market_date and local_date >= expected_market_date:
        logger.info(
            "Local SQLite is already current (%s >= expected %s); skipping release pull.",
            local_date,
            expected_market_date,
        )
        return None

    logger.info(
        "Pulling remote EOD database snapshot from %s (local=%s, expected=%s, timeout=%.1fs)",
        target_url,
        local_date,
        expected_market_date,
        timeout_sec,
    )
    try:
        with httpx.Client(timeout=timeout_sec, follow_redirects=True) as client:
            resp = client.get(target_url)
            if resp.status_code != 200 or not resp.content:
                logger.warning(
                    "Remote EOD DB pull returned HTTP %s from %s; keeping local DB (%s).",
                    resp.status_code,
                    target_url,
                    local_date,
                )
                return None

        info = atomic_swap_database_from_bytes(
            resp.content,
            min_market_date=None if force else local_date,
        )
        return info
    except Exception as exc:
        logger.warning(
            "Remote EOD DB pull failed (%s); falling back cleanly to local SQLite (%s).",
            exc,
            local_date,
        )
        return None
