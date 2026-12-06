import logging
import sys

from app.services.exchange_sync import run_full_sync


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    print("Starting ApexFlow NSE + BSE EOD sync...")
    summary = run_full_sync()
    print(f"Sync complete for market_date: {summary.market_date}")
    print(
        f"  Cash delivery: {summary.cash_days_synced} new days "
        f"({summary.cash_rows_total} rows stored)"
    )
    print(f"  Participant OI: {summary.participant_dates_synced} days synced")
    print(f"  FII/DII Cash: {summary.fii_dii_cash_rows} rows synced")
    print(
        f"  NSE F&O UDiFF: {summary.nse_fo_symbols} symbols "
        f"({summary.nse_fo_contracts} contracts)"
    )
    print(
        f"  BSE F&O UDiFF: {summary.bse_fo_symbols} symbols "
        f"({summary.bse_fo_contracts} contracts)"
    )
    print(f"  Sector RRG: {summary.sector_rrg_rows} rows synced")
    if summary.warnings:
        print(f"  Warnings: {', '.join(summary.warnings)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
