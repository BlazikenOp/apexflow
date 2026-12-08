import argparse
import logging
import sys
from datetime import date
from pathlib import Path

from app.db.database import export_clean_sqlite_snapshot
from app.services.exchange_sync import run_full_sync


def main() -> int:
    parser = argparse.ArgumentParser(description="Run ApexFlow NSE + BSE EOD sync.")
    parser.add_argument(
        "--backfill-days",
        type=int,
        default=5,
        help="Number of recent trading days to check and backfill for F&O Bhavcopy (default: 5).",
    )
    parser.add_argument(
        "--target-date",
        type=str,
        default="",
        help="Optional explicit trade date (YYYY-MM-DD) to sync instead of auto-detecting latest.",
    )
    parser.add_argument(
        "--export-gz",
        type=str,
        default="",
        help="Optional output path to write WAL-free VACUUMed apexflow.db.gz snapshot.",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    parsed_target = date.fromisoformat(args.target_date) if args.target_date.strip() else None

    print(
        f"Starting ApexFlow NSE + BSE EOD sync (backfill_days={args.backfill_days}, target={parsed_target or 'auto'})..."
    )
    summary = run_full_sync(backfill_days=args.backfill_days, target_date=parsed_target)
    print(f"Sync complete for market_date: {summary.market_date} (previous={summary.previous_date})")
    print(
        f"  Cash delivery: {summary.cash_days_synced} new days "
        f"({summary.cash_rows_total} rows stored)"
    )
    print(f"  Participant OI: {summary.participant_dates_synced} days synced")
    print(f"  FII/DII Cash: {summary.fii_dii_cash_rows} rows synced")
    print(
        f"  NSE F&O UDiFF: {summary.nse_fo_symbols} symbols "
        f"({summary.nse_fo_contracts} contracts) | fo_dates_synced={summary.fo_dates_synced}"
    )
    print(
        f"  BSE F&O UDiFF: {summary.bse_fo_symbols} symbols "
        f"({summary.bse_fo_contracts} contracts)"
    )
    print(f"  Sector RRG: {summary.sector_rrg_rows} rows synced")
    print(f"  Sources succeeded: {', '.join(summary.sources_succeeded) or 'none'}")
    if summary.sources_failed:
        print(f"  Sources failed: {', '.join(summary.sources_failed)}")
    if summary.warnings:
        print(f"  Warnings: {', '.join(summary.warnings)}")

    if args.export_gz.strip():
        out_path = export_clean_sqlite_snapshot(Path(args.export_gz.strip()))
        size_mb = out_path.stat().st_size / (1024 * 1024)
        print(f"  Snapshot exported: {out_path} ({size_mb:.2f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
