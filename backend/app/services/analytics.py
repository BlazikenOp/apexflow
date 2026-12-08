import math
from datetime import date, datetime, time as dt_time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from app.db.database import get_connection
from app.models.fo_radar import (
    ExpiryOption,
    FOSymbolsResponse,
    IndexPulseItem,
    IndexSymbolItem,
    IndicesPulseResponse,
    KeyLevels,
    OIRadarResponse,
    RegimeFactor,
    RegimeFilterResponse,
    RegimeInfo,
    StockRegimeItem,
    StrikeOIItem,
    StrikeWallLevel,
    TopSetupItem,
    TopSetupsResponse,
)
from app.models.health import HealthResponse, IndiaVIXInfo
from app.models.smart_money import (
    DeliverySpikeItem,
    DeliverySpikesResponse,
    FIIHistoryPoint,
    FIIHistoryResponse,
    FOHeatmapResponse,
    FOHeatmapSummary,
    FOMarketBreadth,
    HeatmapBuildupType,
    HeatmapStockItem,
    HeatmapThresholds,
    ParticipantPosition,
    ParticipantsResponse,
    RRGPoint,
    SectorRRGItem,
    SectorRRGResponse,
    SectorStockItem,
    SectorStocksResponse,
)
from app.services import mock_fo_radar, mock_smart_money
from app.services.iv_engine import (
    compute_benchmark_atm_ivs_from_db,
    compute_forward_and_atm_iv,
)
from app.services.weight_constants import (
    STATIC_NIFTY50_WEIGHTS,
    STATIC_SECTOR_WEIGHTS,
)
from app.services.exchange_sync import (
    get_last_sync_error,
    get_last_sync_succeeded,
    has_market_data,
    is_sync_running,
)

SECTOR_MAP: dict[str, str] = {
    "RELIANCE": "Energy",
    "ONGC": "Energy",
    "BPCL": "Energy",
    "IOC": "Energy",
    "NTPC": "Power",
    "POWERGRID": "Power",
    "TATAPOWER": "Power",
    "COALINDIA": "Metals & Mining",
    "TATASTEEL": "Metals",
    "HINDALCO": "Metals",
    "JSWSTEEL": "Metals",
    "VEDL": "Metals",
    "NMDC": "Metals",
    "HDFCBANK": "Banking",
    "ICICIBANK": "Banking",
    "SBIN": "Banking",
    "AXISBANK": "Banking",
    "KOTAKBANK": "Banking",
    "INDUSINDBK": "Banking",
    "BANKBARODA": "Banking",
    "PNB": "Banking",
    "CANBK": "Banking",
    "FEDERALBNK": "Banking",
    "IDFCFIRSTB": "Banking",
    "AUBANK": "Banking",
    "BAJFINANCE": "NBFC",
    "BAJAJFINSV": "NBFC",
    "JIOFIN": "NBFC",
    "SHRIRAMFIN": "NBFC",
    "CHOLAFIN": "NBFC",
    "MUTHOOTFIN": "NBFC",
    "INFY": "IT",
    "TCS": "IT",
    "WIPRO": "IT",
    "HCLTECH": "IT",
    "TECHM": "IT",
    "LTIM": "IT",
    "PERSISTENT": "IT",
    "COFORGE": "IT",
    "MPHASIS": "IT",
    "KPITTECH": "IT",
    "TATAMOTORS": "Auto",
    "M&M": "Auto",
    "MARUTI": "Auto",
    "BAJAJ-AUTO": "Auto",
    "EICHERMOT": "Auto",
    "HEROMOTOCO": "Auto",
    "TVSMOTOR": "Auto",
    "ASHOKLEY": "Auto",
    "SUNPHARMA": "Pharma",
    "CIPLA": "Pharma",
    "DRREDDY": "Pharma",
    "DIVISLAB": "Pharma",
    "LUPIN": "Pharma",
    "AUROPHARMA": "Pharma",
    "TORNTPHARM": "Pharma",
    "APOLLOHOSP": "Healthcare",
    "MAXHEALTH": "Healthcare",
    "ITC": "FMCG",
    "HINDUNILVR": "FMCG",
    "NESTLEIND": "FMCG",
    "BRITANNIA": "FMCG",
    "TATACONSUM": "FMCG",
    "VBL": "FMCG",
    "DABUR": "FMCG",
    "GODREJCP": "FMCG",
    "TRENT": "Retail",
    "TITAN": "Consumer",
    "ASIANPAINT": "Consumer",
    "ETERNAL": "Consumer Tech",
    "DMART": "Retail",
    "DIXON": "Electronics",
    "KAYNES": "Electronics",
    "BEL": "Defence",
    "HAL": "Defence",
    "MAZDOCK": "Defence",
    "LT": "Infra",
    "SIEMENS": "Capital Goods",
    "ABB": "Capital Goods",
    "CUMMINSIND": "Capital Goods",
    "BHEL": "Capital Goods",
    "BHARTIARTL": "Telecom",
    "INDIGO": "Aviation",
    "DLF": "Realty",
    "GODREJPROP": "Realty",
    "OBEROIRLTY": "Realty",
    "LODHA": "Realty",
    "PRESTIGE": "Realty",
    "CDSL": "Capital Markets",
    "BSE": "Capital Markets",
    "ANGELONE": "Capital Markets",
    "MCX": "Capital Markets",
    "ULTRACEMCO": "Cement",
    "AMBUJACEM": "Cement",
    "GRASIM": "Cement",
    "ADANIENT": "Conglomerate",
    "ADANIPORTS": "Ports & Infra",
}

HEATMAP_SECTOR_ORDER: list[str] = [
    "Banking",
    "Financial Services",
    "IT",
    "Auto",
    "Pharma",
    "Energy & Oil",
    "Metals",
    "FMCG",
    "Capital Goods",
    "Realty & Infra",
    "Consumer & Retail",
    "Telecom & Tech",
    "Chemicals & Materials",
    "Others",
]

HEATMAP_SECTOR_MAP: dict[str, str] = {
    # Banking
    "AUBANK": "Banking",
    "AXISBANK": "Banking",
    "BANDHANBNK": "Banking",
    "BANKBARODA": "Banking",
    "BANKINDIA": "Banking",
    "CANBK": "Banking",
    "CUB": "Banking",
    "FEDERALBNK": "Banking",
    "HDFCBANK": "Banking",
    "ICICIBANK": "Banking",
    "IDFCFIRSTB": "Banking",
    "INDIANB": "Banking",
    "INDUSINDBK": "Banking",
    "KARURVYSYA": "Banking",
    "KOTAKBANK": "Banking",
    "MAHABANK": "Banking",
    "PNB": "Banking",
    "RBLBANK": "Banking",
    "SBIN": "Banking",
    "UJJIVANSFB": "Banking",
    "UNIONBANK": "Banking",
    "YESBANK": "Banking",
    # Financial Services
    "360ONE": "Financial Services",
    "ABCAPITAL": "Financial Services",
    "ANANDRATHI": "Financial Services",
    "ANGELONE": "Financial Services",
    "BAJAJFINSV": "Financial Services",
    "BAJFINANCE": "Financial Services",
    "BSE": "Financial Services",
    "CAMS": "Financial Services",
    "CDSL": "Financial Services",
    "CHOLAFIN": "Financial Services",
    "HDFCAMC": "Financial Services",
    "HDFCLIFE": "Financial Services",
    "ICICIGI": "Financial Services",
    "ICICILIFE": "Financial Services",
    "IRFC": "Financial Services",
    "JIOFIN": "Financial Services",
    "KFINTECH": "Financial Services",
    "LICHSGFIN": "Financial Services",
    "LICI": "Financial Services",
    "LTF": "Financial Services",
    "MANAPPURAM": "Financial Services",
    "MCX": "Financial Services",
    "MFSL": "Financial Services",
    "MOTILALOFS": "Financial Services",
    "MUTHOOTFIN": "Financial Services",
    "NAM-INDIA": "Financial Services",
    "PAYTM": "Financial Services",
    "PFC": "Financial Services",
    "PNBHOUSING": "Financial Services",
    "POLICYBZR": "Financial Services",
    "RECLTD": "Financial Services",
    "SBICARD": "Financial Services",
    "SBILIFE": "Financial Services",
    "SHRIRAMFIN": "Financial Services",
    # IT
    "COFORGE": "IT",
    "HCLTECH": "IT",
    "INFY": "IT",
    "KPITTECH": "IT",
    "LTIM": "IT",
    "LTM": "IT",
    "MPHASIS": "IT",
    "OFSS": "IT",
    "PERSISTENT": "IT",
    "SAGILITY": "IT",
    "TATAELXSI": "IT",
    "TCS": "IT",
    "TECHM": "IT",
    "WIPRO": "IT",
    # Auto
    "ASHOKLEY": "Auto",
    "ATHERENERG": "Auto",
    "BAJAJ-AUTO": "Auto",
    "BHARATFORG": "Auto",
    "BOSCHLTD": "Auto",
    "EICHERMOT": "Auto",
    "FORCEMOT": "Auto",
    "HEROMOTOCO": "Auto",
    "HYUNDAI": "Auto",
    "M&M": "Auto",
    "MARUTI": "Auto",
    "MOTHERSON": "Auto",
    "SONACOMS": "Auto",
    "TATAMOTORS": "Auto",
    "TIINDIA": "Auto",
    "TMPV": "Auto",
    "TVSMOTOR": "Auto",
    "UNOMINDA": "Auto",
    # Pharma
    "ALKEM": "Pharma",
    "APOLLOHOSP": "Pharma",
    "AUROPHARMA": "Pharma",
    "BIOCON": "Pharma",
    "CIPLA": "Pharma",
    "DIVISLAB": "Pharma",
    "DRREDDY": "Pharma",
    "FORTIS": "Pharma",
    "GLENMARK": "Pharma",
    "LAURUSLABS": "Pharma",
    "LUPIN": "Pharma",
    "MANKIND": "Pharma",
    "MAXHEALTH": "Pharma",
    "SUNPHARMA": "Pharma",
    "TORNTPHARM": "Pharma",
    "ZYDUSLIFE": "Pharma",
    # Energy & Oil
    "ADANIENSOL": "Energy & Oil",
    "ADANIGREEN": "Energy & Oil",
    "ADANIPOWER": "Energy & Oil",
    "BPCL": "Energy & Oil",
    "GAIL": "Energy & Oil",
    "HINDPETRO": "Energy & Oil",
    "INOXWIND": "Energy & Oil",
    "IOC": "Energy & Oil",
    "JSWENERGY": "Energy & Oil",
    "NHPC": "Energy & Oil",
    "NTPC": "Energy & Oil",
    "OIL": "Energy & Oil",
    "ONGC": "Energy & Oil",
    "PETRONET": "Energy & Oil",
    "POWERGRID": "Energy & Oil",
    "PREMIERENE": "Energy & Oil",
    "RELIANCE": "Energy & Oil",
    "SUZLON": "Energy & Oil",
    "TATAPOWER": "Energy & Oil",
    "WAAREEENER": "Energy & Oil",
    # Metals
    "APLAPOLLO": "Metals",
    "COALINDIA": "Metals",
    "HINDALCO": "Metals",
    "HINDZINC": "Metals",
    "JINDALSTEL": "Metals",
    "JSWSTEEL": "Metals",
    "NATIONALUM": "Metals",
    "NMDC": "Metals",
    "SAIL": "Metals",
    "TATASTEEL": "Metals",
    "VEDL": "Metals",
    # FMCG
    "BRITANNIA": "FMCG",
    "COLPAL": "FMCG",
    "DABUR": "FMCG",
    "GODFRYPHLP": "FMCG",
    "GODREJCP": "FMCG",
    "HINDUNILVR": "FMCG",
    "ITC": "FMCG",
    "MARICO": "FMCG",
    "NESTLEIND": "FMCG",
    "PATANJALI": "FMCG",
    "RADICO": "FMCG",
    "TATACONSUM": "FMCG",
    "UNITDSPR": "FMCG",
    "VBL": "FMCG",
    # Capital Goods
    "ABB": "Capital Goods",
    "APARINDS": "Capital Goods",
    "BDL": "Capital Goods",
    "BEL": "Capital Goods",
    "BHEL": "Capital Goods",
    "CGPOWER": "Capital Goods",
    "COCHINSHIP": "Capital Goods",
    "CUMMINSIND": "Capital Goods",
    "DATAPATTNS": "Capital Goods",
    "ENRIN": "Capital Goods",
    "GVT&D": "Capital Goods",
    "HAL": "Capital Goods",
    "HAVELLS": "Capital Goods",
    "KEI": "Capital Goods",
    "MAZDOCK": "Capital Goods",
    "POLYCAB": "Capital Goods",
    "POWERINDIA": "Capital Goods",
    "SIEMENS": "Capital Goods",
    # Realty & Infra
    "ADANIENT": "Realty & Infra",
    "ADANIPORTS": "Realty & Infra",
    "AMBUJACEM": "Realty & Infra",
    "CONCOR": "Realty & Infra",
    "DELHIVERY": "Realty & Infra",
    "DLF": "Realty & Infra",
    "GMRAIRPORT": "Realty & Infra",
    "GODREJPROP": "Realty & Infra",
    "GRASIM": "Realty & Infra",
    "INDIGO": "Realty & Infra",
    "LODHA": "Realty & Infra",
    "LT": "Realty & Infra",
    "NBCC": "Realty & Infra",
    "OBEROIRLTY": "Realty & Infra",
    "PHOENIXLTD": "Realty & Infra",
    "PRESTIGE": "Realty & Infra",
    "RVNL": "Realty & Infra",
    "SHREECEM": "Realty & Infra",
    "ULTRACEMCO": "Realty & Infra",
    # Consumer & Retail
    "AMBER": "Consumer & Retail",
    "ASIANPAINT": "Consumer & Retail",
    "BLUESTARCO": "Consumer & Retail",
    "CROMPTON": "Consumer & Retail",
    "DIXON": "Consumer & Retail",
    "DMART": "Consumer & Retail",
    "INDHOTEL": "Consumer & Retail",
    "JUBLFOOD": "Consumer & Retail",
    "KALYANKJIL": "Consumer & Retail",
    "KAYNES": "Consumer & Retail",
    "NYKAA": "Consumer & Retail",
    "PAGEIND": "Consumer & Retail",
    "PGEL": "Consumer & Retail",
    "SYRMA": "Consumer & Retail",
    "TITAN": "Consumer & Retail",
    "TRENT": "Consumer & Retail",
    "VMM": "Consumer & Retail",
    "VOLTAS": "Consumer & Retail",
    # Telecom & Tech
    "BHARTIARTL": "Telecom & Tech",
    "ETERNAL": "Telecom & Tech",
    "IDEA": "Telecom & Tech",
    "INDUSTOWER": "Telecom & Tech",
    "NAUKRI": "Telecom & Tech",
    "SWIGGY": "Telecom & Tech",
    # Chemicals & Materials
    "ACUTAAS": "Chemicals & Materials",
    "ASTRAL": "Chemicals & Materials",
    "COROMANDEL": "Chemicals & Materials",
    "NAVINFLUOR": "Chemicals & Materials",
    "PIDILITIND": "Chemicals & Materials",
    "PIIND": "Chemicals & Materials",
    "SOLARINDS": "Chemicals & Materials",
    "SRF": "Chemicals & Materials",
    "SUPREMEIND": "Chemicals & Materials",
    "UPL": "Chemicals & Materials",
}

INDEX_DEFINITIONS: list[tuple[str, Literal["NSE", "BSE"]]] = [
    ("NIFTY", "NSE"),
    ("SENSEX", "BSE"),
    ("BANKNIFTY", "NSE"),
    ("FINNIFTY", "NSE"),
    ("BANKEX", "BSE"),
    ("MIDCAPNIFTY", "NSE"),
]

SECTOR_CONSTITUENTS: dict[str, list[str]] = {
    "NIFTY IT": [
        "TCS",
        "INFY",
        "HCLTECH",
        "WIPRO",
        "TECHM",
        "LTIM",
        "PERSISTENT",
        "COFORGE",
        "MPHASIS",
    ],
    "NIFTY BANK": [
        "HDFCBANK",
        "ICICIBANK",
        "SBIN",
        "KOTAKBANK",
        "AXISBANK",
        "INDUSINDBK",
        "BANKBARODA",
        "PNB",
        "FEDERALBNK",
        "AUBANK",
    ],
    "NIFTY PHARMA": [
        "SUNPHARMA",
        "CIPLA",
        "DRREDDY",
        "DIVISLAB",
        "LUPIN",
        "AUROPHARMA",
        "TORNTPHARM",
        "ALKEM",
        "BIOCON",
    ],
    "NIFTY AUTO": [
        "M&M",
        "MARUTI",
        "TATAMOTORS",
        "BAJAJ-AUTO",
        "EICHERMOT",
        "HEROMOTOCO",
        "TVSMOTOR",
        "ASHOKLEY",
        "BHARATFORG",
    ],
    "NIFTY METAL": [
        "TATASTEEL",
        "HINDALCO",
        "JSWSTEEL",
        "VEDL",
        "NMDC",
        "JINDALSTEL",
        "SAIL",
        "NATIONALUM",
        "HINDZINC",
    ],
    "NIFTY FMCG": [
        "ITC",
        "HINDUNILVR",
        "NESTLEIND",
        "BRITANNIA",
        "TATACONSUM",
        "VBL",
        "DABUR",
        "GODREJCP",
        "COLPAL",
    ],
    "NIFTY ENERGY": [
        "RELIANCE",
        "ONGC",
        "NTPC",
        "POWERGRID",
        "BPCL",
        "IOC",
        "TATAPOWER",
        "GAIL",
        "COALINDIA",
    ],
    "NIFTY REALTY": [
        "DLF",
        "LODHA",
        "GODREJPROP",
        "OBEROIRLTY",
        "PRESTIGE",
        "PHOENIXLTD",
        "BRIGADE",
        "SOBHA",
    ],
}


def _get_sync_meta() -> dict[str, str]:
    with get_connection() as conn:
        rows = conn.execute("SELECT key, value FROM sync_meta").fetchall()
    return {str(r["key"]): str(r["value"]) for r in rows}


def _classify_vix_regime(val: float) -> Literal["Low Vol", "Normal", "Elevated"]:
    if val < 14.0:
        return "Low Vol"
    if val <= 20.0:
        return "Normal"
    return "Elevated"


IST = ZoneInfo("Asia/Kolkata")

# Fixed Indian national / exchange holidays (2025-2027)
NSE_FIXED_HOLIDAYS: set[date] = {
    # 2025
    date(2025, 1, 26),
    date(2025, 5, 1),
    date(2025, 8, 15),
    date(2025, 10, 2),
    date(2025, 12, 25),
    # 2026
    date(2026, 1, 26),
    date(2026, 5, 1),
    date(2026, 8, 15),
    date(2026, 10, 2),
    date(2026, 12, 25),
    # 2027
    date(2027, 1, 26),
    date(2027, 5, 1),
    date(2027, 8, 15),
    date(2027, 10, 2),
    date(2027, 12, 25),
}


def is_nse_trading_day(d: date) -> bool:
    """Return True when date is a weekday and not a known fixed NSE holiday."""
    return d.weekday() < 5 and d not in NSE_FIXED_HOLIDAYS


def _normalize_ist(now_ist: datetime | None = None) -> datetime:
    cur = now_ist or datetime.now(IST)
    if cur.tzinfo is None:
        return cur.replace(tzinfo=IST)
    return cur.astimezone(IST)


def get_ist_session_state(
    now_ist: datetime | None = None,
) -> Literal["LIVE", "SETTLING", "LAST_SESSION"]:
    """Classify current IST market state into LIVE, SETTLING (15:30-15:45), or LAST_SESSION."""
    cur = _normalize_ist(now_ist)
    if not is_nse_trading_day(cur.date()):
        return "LAST_SESSION"
    cur_t = cur.time()
    if dt_time(9, 15) <= cur_t < dt_time(15, 30):
        return "LIVE"
    if dt_time(15, 30) <= cur_t < dt_time(15, 45):
        return "SETTLING"
    return "LAST_SESSION"


def get_ist_market_status(
    now_ist: datetime | None = None,
) -> tuple[Literal["OPEN", "CLOSED"], float]:
    """Return ('OPEN'|'CLOSED', session_elapsed_pct) in Asia/Kolkata IST market hours."""
    cur = _normalize_ist(now_ist)
    if get_ist_session_state(cur) == "LIVE":
        open_dt = cur.replace(hour=9, minute=15, second=0, microsecond=0)
        elapsed_mins = (cur - open_dt).total_seconds() / 60.0
        elapsed_pct = round(max(0.05, min(1.0, elapsed_mins / 375.0)), 4)
        return "OPEN", elapsed_pct
    return "CLOSED", 1.0


def get_expected_latest_eod_date(now_ist: datetime | None = None) -> date:
    """Return the latest completed NSE EOD session expected (19:30 IST cutoff on trading days)."""
    cur = _normalize_ist(now_ist)
    today = cur.date()
    if is_nse_trading_day(today) and cur.time() >= dt_time(19, 30):
        return today
    probe = today - timedelta(days=1)
    for _ in range(14):
        if is_nse_trading_day(probe):
            return probe
        probe -= timedelta(days=1)
    return probe


def count_trading_sessions_behind(
    market_date_str: str | None, expected_date: date
) -> int:
    """Count completed NSE trading sessions between market_date_str and expected_date."""
    if not market_date_str:
        return 1
    try:
        cur_dt = date.fromisoformat(market_date_str[:10])
    except ValueError:
        return 1
    if cur_dt >= expected_date:
        return 0
    behind = 0
    probe = cur_dt + timedelta(days=1)
    while probe <= expected_date:
        if is_nse_trading_day(probe):
            behind += 1
        probe += timedelta(days=1)
    return behind


def get_health_status() -> HealthResponse:
    """Return live sync status, market hours status, honest EOD staleness, and India VIX from SQLite."""
    meta = _get_sync_meta()
    market_date = meta.get("latest_market_date")
    data_mode = meta.get("data_mode")
    now_ist = datetime.now(IST)
    session_state = get_ist_session_state(now_ist)
    market_status, _ = get_ist_market_status(now_ist)
    expected_eod = get_expected_latest_eod_date(now_ist)
    expected_str = expected_eod.isoformat()

    last_attempt = meta.get("last_sync_attempt_ist")
    mem_ok = get_last_sync_succeeded()
    if mem_ok is not None:
        last_sync_ok: bool | None = mem_ok
    elif "last_sync_ok" in meta:
        last_sync_ok = meta["last_sync_ok"].lower() == "true"
    else:
        last_sync_ok = None

    last_sync_error = get_last_sync_error() or meta.get("last_sync_error") or None

    india_vix: IndiaVIXInfo | None = None
    raw_vix = meta.get("india_vix_value")
    raw_vix_chg = meta.get("india_vix_chg_pct")
    raw_vix_pctl = meta.get("india_vix_percentile")
    vix_pctl: float | None = None
    if raw_vix_pctl is not None:
        try:
            vix_pctl = round(float(raw_vix_pctl), 1)
        except ValueError:
            vix_pctl = None

    if raw_vix is not None:
        try:
            v_val = float(raw_vix)
            v_chg = float(raw_vix_chg or 0.0)
            if v_val > 0:
                if vix_pctl is None:
                    with get_connection() as conn:
                        p_rows = conn.execute(
                            """
                            SELECT close_price
                            FROM index_history
                            WHERE symbol = 'INDIAVIX'
                            ORDER BY trade_date DESC
                            LIMIT 252
                            """
                        ).fetchall()
                    if len(p_rows) >= 20:
                        vals = [float(r["close_price"]) for r in p_rows]
                        vix_pctl = round(
                            (sum(1 for val in vals if val < v_val) / len(vals)) * 100.0,
                            1,
                        )
                india_vix = IndiaVIXInfo(
                    value=round(v_val, 2),
                    chg_pct=round(v_chg, 2),
                    regime=_classify_vix_regime(v_val),
                    percentile=vix_pctl,
                )
        except ValueError:
            india_vix = None

    if india_vix is None:
        with get_connection() as conn:
            vix_rows = conn.execute(
                """
                SELECT close_price
                FROM index_history
                WHERE symbol = 'INDIAVIX'
                ORDER BY trade_date DESC
                LIMIT 252
                """
            ).fetchall()
        if vix_rows:
            cur_v = float(vix_rows[0]["close_price"])
            prev_v = float(vix_rows[1]["close_price"]) if len(vix_rows) > 1 else cur_v
            chg_v = round(((cur_v - prev_v) / prev_v) * 100.0, 2) if prev_v > 0 else 0.0
            if len(vix_rows) >= 20:
                vals = [float(r["close_price"]) for r in vix_rows]
                vix_pctl = round(
                    (sum(1 for val in vals if val < cur_v) / len(vals)) * 100.0, 1
                )
            if cur_v > 0:
                india_vix = IndiaVIXInfo(
                    value=round(cur_v, 2),
                    chg_pct=chg_v,
                    regime=_classify_vix_regime(cur_v),
                    percentile=vix_pctl,
                )

    db_ready = has_market_data() and bool(market_date and data_mode == "live")
    syncing = is_sync_running()

    if market_date and data_mode == "live":
        sessions_behind = count_trading_sessions_behind(market_date, expected_eod)
        eod_status: Literal["UPDATED", "STALE", "MOCK"] = (
            "STALE" if sessions_behind > 0 else "UPDATED"
        )
        return HealthResponse(
            status="ok",
            db_ready=db_ready,
            syncing=syncing,
            market_date=market_date,
            data_mode="live",
            market_status=market_status,
            session_state=session_state,
            eod_status=eod_status,
            expected_market_date=expected_str,
            sessions_behind=sessions_behind,
            last_sync_attempt_ist=last_attempt,
            last_sync_ok=last_sync_ok,
            last_sync_error=last_sync_error,
            india_vix=india_vix,
        )
    return HealthResponse(
        status="ok",
        db_ready=db_ready,
        syncing=syncing,
        market_date="2026-12-01",
        data_mode="mock",
        market_status=market_status,
        session_state=session_state,
        eod_status="MOCK",
        expected_market_date=expected_str,
        sessions_behind=count_trading_sessions_behind("2026-12-01", expected_eod),
        last_sync_attempt_ist=last_attempt,
        last_sync_ok=last_sync_ok,
        last_sync_error=last_sync_error,
        india_vix=india_vix
        or IndiaVIXInfo(
            value=14.85, chg_pct=0.42, regime="Normal", percentile=54.0
        ),
    )


def get_participants_data() -> ParticipantsResponse:
    """Compute EOD participant positioning & deltas from SQLite."""
    with get_connection() as conn:
        date_rows = conn.execute(
            "SELECT DISTINCT trade_date FROM participant_oi ORDER BY trade_date DESC LIMIT 2"
        ).fetchall()
        if not date_rows:
            return mock_smart_money.get_participants_data()

        latest_date = str(date_rows[0]["trade_date"])
        prev_date = str(date_rows[1]["trade_date"]) if len(date_rows) > 1 else None

        latest_rows = {
            str(r["client_type"]): dict(r)
            for r in conn.execute(
                "SELECT * FROM participant_oi WHERE trade_date = ?",
                (latest_date,),
            ).fetchall()
        }
        prev_rows = (
            {
                str(r["client_type"]): dict(r)
                for r in conn.execute(
                    "SELECT * FROM participant_oi WHERE trade_date = ?",
                    (prev_date,),
                ).fetchall()
            }
            if prev_date
            else {}
        )

        cash_date_row = conn.execute(
            "SELECT MAX(trade_date) AS d FROM fii_dii_cash"
        ).fetchone()
        cash_map: dict[str, float] = {}
        if cash_date_row and cash_date_row["d"]:
            for cr in conn.execute(
                "SELECT category, net_val FROM fii_dii_cash WHERE trade_date = ?",
                (str(cash_date_row["d"]),),
            ).fetchall():
                cash_map[str(cr["category"])] = float(cr["net_val"])

    order = [
        ("FII", "FII / FPI", "Foreign Institutional", "FII/FPI"),
        ("DII", "DII", "Domestic Institutional", "DII"),
        ("Pro", "PRO", "Proprietary Desks", None),
        ("Client", "CLIENT", "Retail & HNI", None),
    ]

    participants: list[ParticipantPosition] = []
    for db_key, display_name, role, cash_key in order:
        cur = latest_rows.get(db_key)
        if not cur:
            continue
        prv = prev_rows.get(db_key)

        idx_fut_net = int(cur["fut_idx_long"]) - int(cur["fut_idx_short"])
        stk_fut_net = int(cur["fut_stk_long"]) - int(cur["fut_stk_short"])
        call_net = int(cur["opt_idx_call_long"]) - int(cur["opt_idx_call_short"])
        put_net = int(cur["opt_idx_put_long"]) - int(cur["opt_idx_put_short"])

        if prv:
            prev_idx_fut = int(prv["fut_idx_long"]) - int(prv["fut_idx_short"])
            prev_stk_fut = int(prv["fut_stk_long"]) - int(prv["fut_stk_short"])
            idx_delta = idx_fut_net - prev_idx_fut
            stk_delta = stk_fut_net - prev_stk_fut
        else:
            idx_delta = 0
            stk_delta = 0

        # Options bias: net long calls - net long puts (selling puts is bullish, buying puts is bearish/hedged)
        net_opt_bull_score = call_net - put_net
        if db_key == "DII" and put_net > 20_000 and idx_fut_net < 0:
            opt_bias: Literal["Bullish", "Bearish", "Hedged", "Neutral"] = "Hedged"
        elif net_opt_bull_score > 40_000:
            opt_bias = "Bullish"
        elif net_opt_bull_score < -40_000:
            opt_bias = "Bearish"
        elif put_net > 20_000 and call_net < 0:
            opt_bias = "Hedged"
        else:
            opt_bias = "Neutral"

        if idx_fut_net > 10_000 and (idx_delta >= 0 or stk_fut_net > 0):
            sentiment: Literal["Bullish", "Bearish", "Covering", "Mixed"] = "Bullish"
        elif idx_fut_net < -10_000 and idx_delta <= 0:
            sentiment = "Bearish"
        elif idx_fut_net < 0 and idx_delta > 0:
            sentiment = "Covering"
        elif idx_fut_net > 0 and idx_delta < 0:
            sentiment = "Mixed"
        else:
            sentiment = "Bullish" if opt_bias == "Bullish" else "Mixed"

        cash_net = round(cash_map[cash_key], 2) if cash_key and cash_key in cash_map else None

        participants.append(
            ParticipantPosition(
                participant=display_name,
                role=role,
                index_fut_net=idx_fut_net,
                index_fut_delta=idx_delta,
                stock_fut_net=stk_fut_net,
                stock_fut_delta=stk_delta,
                opt_net_bias=opt_bias,
                index_call_net=call_net,
                index_put_net=put_net,
                cash_net_cr=cash_net,
                sentiment_tag=sentiment,
            )
        )

    if len(participants) < 4:
        return mock_smart_money.get_participants_data()

    # Compute real EOD F&O Market Breadth matching get_fo_heatmap_data active universe
    breadth_obj: FOMarketBreadth | None = None
    with get_connection() as conn:
        fo_dt_row = conn.execute("SELECT MAX(trade_date) AS d FROM fo_contracts").fetchone()
        fo_dt = str(fo_dt_row["d"]) if fo_dt_row and fo_dt_row["d"] else None
        if fo_dt:
            cash_dt_row = conn.execute(
                "SELECT MAX(trade_date) AS d FROM cash_delivery WHERE trade_date <= ?",
                (fo_dt,),
            ).fetchone()
            cash_dt = str(cash_dt_row["d"]) if cash_dt_row and cash_dt_row["d"] else fo_dt
            b_rows = conn.execute(
                """
                SELECT DISTINCT c.symbol, c.prev_close, c.close_price
                FROM cash_delivery c
                INNER JOIN (
                    SELECT DISTINCT symbol
                    FROM fo_contracts
                    WHERE trade_date = ? AND instrument IN ('STF', 'STO')
                ) f ON c.symbol = f.symbol
                WHERE c.trade_date = ?
                """,
                (fo_dt, cash_dt),
            ).fetchall()
            adv = 0
            dec = 0
            unch = 0
            for br in b_rows:
                pc = float(br["prev_close"] or 0.0)
                cp = float(br["close_price"] or 0.0)
                if pc <= 0 or cp <= 0:
                    continue
                chg = round(((cp - pc) / pc) * 100.0, 2)
                if chg > 0:
                    adv += 1
                elif chg < 0:
                    dec += 1
                else:
                    unch += 1
            tot = adv + dec + unch
            if tot > 0:
                breadth_obj = FOMarketBreadth(
                    advancers=adv,
                    decliners=dec,
                    unchanged=unch,
                    total=tot,
                )

    return ParticipantsResponse(
        market_date=latest_date,
        participants=participants,
        breadth=breadth_obj,
    )


def get_delivery_spikes_data() -> DeliverySpikesResponse:
    """Compute delivery spike scanner & Accumulation Score from SQLite."""
    with get_connection() as conn:
        date_row = conn.execute(
            "SELECT MAX(trade_date) AS d FROM cash_delivery"
        ).fetchone()
        if not date_row or not date_row["d"]:
            return mock_smart_money.get_delivery_spikes_data()

        latest_date = str(date_row["d"])

        fo_date_row = conn.execute(
            "SELECT MAX(trade_date) AS d FROM fo_contracts"
        ).fetchone()
        fo_stocks: set[str] = set()
        if fo_date_row and fo_date_row["d"]:
            fo_stocks = {
                str(r["symbol"])
                for r in conn.execute(
                    """
                    SELECT DISTINCT symbol FROM fo_contracts
                    WHERE trade_date = ? AND instrument IN ('STF', 'STO')
                    """,
                    (str(fo_date_row["d"]),),
                ).fetchall()
            }

        today_rows = conn.execute(
            "SELECT * FROM cash_delivery WHERE trade_date = ?",
            (latest_date,),
        ).fetchall()

        baseline_rows = {
            str(r["symbol"]): float(r["avg_vol"])
            for r in conn.execute(
                """
                SELECT symbol, AVG(ttl_trd_qnty) AS avg_vol
                FROM (
                    SELECT symbol, ttl_trd_qnty,
                           ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY trade_date DESC) AS rn
                    FROM cash_delivery
                    WHERE trade_date < ?
                )
                WHERE rn <= 20
                GROUP BY symbol
                """,
                (latest_date,),
            ).fetchall()
        }

    scored: list[DeliverySpikeItem] = []
    for r in today_rows:
        sym = str(r["symbol"])
        if fo_stocks and sym not in fo_stocks:
            continue

        prev_close = float(r["prev_close"])
        close_price = float(r["close_price"])
        vol = int(r["ttl_trd_qnty"])
        deliv_per = float(r["deliv_per"])
        if prev_close <= 0 or close_price <= 0 or vol <= 0:
            continue

        chg_pct = round(((close_price - prev_close) / prev_close) * 100.0, 2)
        avg_vol = baseline_rows.get(sym, float(vol))
        vol_ratio = round(vol / max(avg_vol, 1.0), 2)
        deliv_rounded = round(deliv_per, 1)
        effective_delivery = round(vol_ratio * deliv_rounded, 2)

        is_standard_momentum = (vol_ratio >= 1.5) and (25.0 <= deliv_rounded < 55.0)
        is_extreme_override = (
            (abs(chg_pct) >= 3.0)
            and (vol_ratio >= 2.0)
            and (20.0 <= deliv_rounded < 25.0)
            and (effective_delivery >= 45.0)
        )

        if chg_pct >= 0.5 and vol_ratio >= 1.2 and deliv_rounded >= 55.0:
            signal: Literal[
                "Accumulation", "Breakout", "Distribution", "Breakdown", "Neutral"
            ] = "Accumulation"
        elif chg_pct >= 0.5 and (is_standard_momentum or is_extreme_override):
            signal = "Breakout"
        elif chg_pct <= -0.5 and vol_ratio >= 1.2 and deliv_rounded >= 55.0:
            signal = "Distribution"
        elif chg_pct <= -0.5 and (is_standard_momentum or is_extreme_override):
            signal = "Breakdown"
        else:
            signal = "Neutral"

        is_spike = signal != "Neutral"
        is_override = signal in ("Breakout", "Breakdown") and is_extreme_override

        # Single unified 0-100 Score across Full Table and Split Boards:
        # Uses abs(chg_pct) symmetrically so bearish/bullish strength is scored identically.
        deliv_basis = (
            max(deliv_rounded, min(80.0, effective_delivery))
            if is_override
            else deliv_rounded
        )
        vol_norm = min(max((vol_ratio - 0.8) / 2.4, 0.0), 1.0)
        deliv_norm = min(max((deliv_basis - 20.0) / 60.0, 0.0), 1.0)
        move_norm = min(max(abs(chg_pct) / 5.0, 0.0), 1.0)
        raw_strength = 0.40 * vol_norm + 0.35 * deliv_norm + 0.25 * move_norm

        if is_spike:
            unified_score = int(
                round(min(100.0, max(40.0, 40.0 + raw_strength * 60.0)))
            )
        else:
            unified_score = int(round(min(39.0, max(0.0, raw_strength * 39.0))))

        scored.append(
            DeliverySpikeItem(
                symbol=sym,
                sector=SECTOR_MAP.get(sym, "NSE F&O"),
                ltp=round(close_price, 2),
                chg_pct=chg_pct,
                delivery_pct=deliv_rounded,
                vol_ratio=vol_ratio,
                smart_money_score=unified_score,
                selling_score=unified_score if chg_pct < 0 else 0,
                is_spike=is_spike,
                is_override=is_override,
                signal=signal,
            )
        )

    if not scored:
        return mock_smart_money.get_delivery_spikes_data()

    # Return ALL active F&O stocks sorted by Accumulation Score descending
    all_sorted = sorted(
        scored,
        key=lambda x: x.smart_money_score,
        reverse=True,
    )
    return DeliverySpikesResponse(market_date=latest_date, items=all_sorted)


def get_nifty50_weights_map() -> tuple[dict[str, float], Literal["live", "indicative"]]:
    """Return Nifty 50 constituent weights (live NSE or price-drifted normalized 100.0% baseline)."""
    meta = _get_sync_meta()
    basis = meta.get("index_weights_basis")

    with get_connection() as conn:
        n50_rows = conn.execute(
            """
            SELECT symbol, nifty50_weight_pct
            FROM index_weights
            WHERE index_name = 'NIFTY 50'
            """
        ).fetchall()

        if basis == "live" and len(n50_rows) >= 40:
            live_map = {
                str(r["symbol"]).upper(): round(float(r["nifty50_weight_pct"] or 0.0), 2)
                for r in n50_rows
            }
            return live_map, "live"

        returns_map: dict[str, float] = {}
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

    adj = {
        sym: base_w * max(0.2, 1.0 + returns_map.get(sym, 0.0))
        for sym, base_w in STATIC_NIFTY50_WEIGHTS.items()
    }
    total_adj = sum(adj.values()) or 100.0
    drifted = {
        sym: round((w / total_adj) * 100.0, 2) for sym, w in adj.items()
    }
    return drifted, "indicative"


def _get_sector_nifty_weights_meta() -> tuple[dict[str, float], float, Literal["live", "indicative"]]:
    """Return (sector -> Nifty 50 weight %, coverage %, weights basis)."""
    n50_map, basis = get_nifty50_weights_map()

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT index_name, symbol, nifty50_weight_pct
            FROM index_weights
            WHERE index_name != 'NIFTY 50'
            """
        ).fetchall()

    sector_members: dict[str, set[str]] = {}
    sector_live_sums: dict[str, float] = {}
    for r in rows:
        sec_name = str(r["index_name"]).upper()
        sym = str(r["symbol"]).upper()
        sector_members.setdefault(sec_name, set()).add(sym)
        sector_live_sums[sec_name] = sector_live_sums.get(sec_name, 0.0) + float(
            r["nifty50_weight_pct"] or 0.0
        )

    if basis == "live" and rows:
        sec_weights = {
            sec: (0.0 if sec == "NIFTY REALTY" else round(val, 2))
            for sec, val in sector_live_sums.items()
        }
        sec_weights.setdefault("NIFTY REALTY", 0.0)
        return sec_weights, round(sum(sec_weights.values()), 2), "live"

    sec_weights = {}
    all_sectors = set(STATIC_SECTOR_WEIGHTS.keys()) | set(sector_members.keys())
    for sec_name in sorted(all_sectors):
        if sec_name == "NIFTY REALTY":
            sec_weights[sec_name] = 0.0
            continue
        members = sector_members.get(sec_name) or set(
            STATIC_SECTOR_WEIGHTS.get(sec_name, {}).keys()
        )
        sec_weights[sec_name] = round(
            sum(n50_map.get(sym, 0.0) for sym in members), 2
        )

    coverage = round(sum(sec_weights.values()), 2)
    return sec_weights, coverage, "indicative"


def get_sector_rrg_data() -> SectorRRGResponse:
    """Load 10-period sector RRG tails and Nifty 50 sector weights from SQLite."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT trade_date, sector, rs_ratio, rs_momentum, quadrant
            FROM sector_rrg
            ORDER BY sector ASC, trade_date ASC
            """
        ).fetchall()

    if not rows:
        return mock_smart_money.get_sector_rrg_data()

    n50_sector_weights, coverage_pct, weights_basis = _get_sector_nifty_weights_meta()

    by_sector: dict[str, list[dict[str, object]]] = {}
    latest_date = ""
    for r in rows:
        sec = str(r["sector"])
        dt = str(r["trade_date"])
        if dt > latest_date:
            latest_date = dt
        by_sector.setdefault(sec, []).append(dict(r))

    sectors: list[SectorRRGItem] = []
    for sec, pts in by_sector.items():
        tail_pts = pts[-10:]
        if not tail_pts:
            continue
        last = tail_pts[-1]
        sectors.append(
            SectorRRGItem(
                sector=sec,
                quadrant=str(last["quadrant"]),  # type: ignore[arg-type]
                rs_ratio=float(last["rs_ratio"]),  # type: ignore[arg-type]
                rs_momentum=float(last["rs_momentum"]),  # type: ignore[arg-type]
                nifty_weight_pct=n50_sector_weights.get(sec, 0.0),
                tail=[
                    RRGPoint(
                        date=str(p["trade_date"]),
                        rs_ratio=float(p["rs_ratio"]),  # type: ignore[arg-type]
                        rs_momentum=float(p["rs_momentum"]),  # type: ignore[arg-type]
                    )
                    for p in tail_pts
                ],
            )
        )

    if not sectors:
        return mock_smart_money.get_sector_rrg_data()

    return SectorRRGResponse(
        market_date=latest_date,
        benchmark="NIFTY 50",
        nifty_coverage_pct=coverage_pct,
        weights_basis=weights_basis,
        sectors=sectors,
    )


def get_sector_stocks_data(sector: str) -> SectorStocksResponse:
    """Return live constituent stocks snapshot with sector & Nifty 50 weights sorted by weight."""
    sec_key = sector.strip().upper()
    drifted_n50_map, weights_basis = get_nifty50_weights_map()

    with get_connection() as conn:
        w_rows = conn.execute(
            """
            SELECT symbol, sector_weight_pct, nifty50_weight_pct
            FROM index_weights
            WHERE UPPER(index_name) = ?
            ORDER BY sector_weight_pct DESC
            """,
            (sec_key,),
        ).fetchall()

        weight_meta: dict[str, tuple[float, float | None]] = {}
        if w_rows:
            for wr in w_rows:
                sym_u = str(wr["symbol"]).upper()
                n50_val = (
                    wr["nifty50_weight_pct"]
                    if weights_basis == "live"
                    else drifted_n50_map.get(sym_u)
                )
                weight_meta[sym_u] = (
                    round(float(wr["sector_weight_pct"]), 2),
                    round(float(n50_val), 2) if n50_val is not None else None,
                )
        else:
            static_sec = STATIC_SECTOR_WEIGHTS.get(sec_key, {})
            if static_sec:
                for sym, sw in static_sec.items():
                    n50 = drifted_n50_map.get(sym)
                    weight_meta[sym] = (round(sw, 2), round(n50, 2) if n50 is not None else None)
            else:
                for sym in SECTOR_CONSTITUENTS.get(sec_key, []):
                    n50 = drifted_n50_map.get(sym)
                    weight_meta[sym] = (0.0, round(n50, 2) if n50 is not None else None)

        constituents = list(weight_meta.keys())
        if not constituents:
            return SectorStocksResponse(
                market_date="2026-12-01", sector=sec_key, stocks=[]
            )

        date_row = conn.execute(
            "SELECT MAX(trade_date) AS d FROM cash_delivery"
        ).fetchone()
        if not date_row or not date_row["d"]:
            return mock_smart_money.get_sector_stocks_data(sec_key)

        latest_date = str(date_row["d"])
        placeholders = ", ".join("?" for _ in constituents)

        today_rows = conn.execute(
            f"""
            SELECT symbol, prev_close, close_price, ttl_trd_qnty, deliv_per
            FROM cash_delivery
            WHERE trade_date = ? AND symbol IN ({placeholders})
            """,
            (latest_date, *constituents),
        ).fetchall()

        baseline_rows = {
            str(r["symbol"]): float(r["avg_vol"])
            for r in conn.execute(
                f"""
                SELECT symbol, AVG(ttl_trd_qnty) AS avg_vol
                FROM (
                    SELECT symbol, ttl_trd_qnty,
                           ROW_NUMBER() OVER (PARTITION BY symbol ORDER BY trade_date DESC) AS rn
                    FROM cash_delivery
                    WHERE trade_date < ? AND symbol IN ({placeholders})
                )
                WHERE rn <= 20
                GROUP BY symbol
                """,
                (latest_date, *constituents),
            ).fetchall()
        }

    items: list[SectorStockItem] = []
    for r in today_rows:
        sym = str(r["symbol"])
        pc = float(r["prev_close"])
        cp = float(r["close_price"])
        vol = int(r["ttl_trd_qnty"])
        deliv = float(r["deliv_per"])
        if pc <= 0 or cp <= 0:
            continue
        chg_pct = round(((cp - pc) / pc) * 100.0, 2)
        avg_vol = baseline_rows.get(sym, float(max(vol, 1)))
        vol_ratio = round(vol / max(avg_vol, 1.0), 1)
        sec_wt, n50_wt = weight_meta.get(sym, (0.0, None))
        items.append(
            SectorStockItem(
                symbol=sym,
                ltp=round(cp, 2),
                chg_pct=chg_pct,
                delivery_pct=round(deliv, 1),
                vol_ratio=vol_ratio,
                sector_weight_pct=sec_wt,
                nifty_weight_pct=n50_wt,
            )
        )

    items.sort(key=lambda x: (x.sector_weight_pct, x.chg_pct), reverse=True)
    return SectorStocksResponse(
        market_date=latest_date,
        sector=sec_key,
        stocks=items,
    )


def get_fii_history_data(days: int = 20) -> FIIHistoryResponse:
    """Return chronological FII and Client net index futures alongside Nifty 50 closes."""
    target_days = min(max(days, 5), 60)
    with get_connection() as conn:
        p_rows = conn.execute(
            """
            SELECT trade_date, client_type, fut_idx_long, fut_idx_short
            FROM participant_oi
            WHERE client_type IN ('FII', 'Client')
            ORDER BY trade_date ASC
            """
        ).fetchall()

        if not p_rows:
            return mock_smart_money.get_fii_history_data(target_days)

        nifty_rows = conn.execute(
            """
            SELECT trade_date, close_price
            FROM index_history
            WHERE symbol = 'NIFTY'
            ORDER BY trade_date ASC
            """
        ).fetchall()

        spot_rows = conn.execute(
            """
            SELECT trade_date, close_price
            FROM index_spot_daily
            WHERE symbol = 'NIFTY'
            ORDER BY trade_date ASC
            """
        ).fetchall()

    by_date: dict[str, dict[str, int]] = {}
    for r in p_rows:
        dt = str(r["trade_date"])
        ctype = str(r["client_type"])
        net_idx = int(r["fut_idx_long"]) - int(r["fut_idx_short"])
        by_date.setdefault(dt, {})[ctype] = net_idx

    all_dates = sorted(dt for dt, vals in by_date.items() if "FII" in vals)
    if len(all_dates) < 2:
        return mock_smart_money.get_fii_history_data(target_days)

    nifty_map: dict[str, float] = {}
    for r in nifty_rows:
        val = float(r["close_price"])
        if val > 0:
            nifty_map[str(r["trade_date"])] = round(val, 2)
    # Prefer official NSE index spot close for recent dates when stored
    for r in spot_rows:
        val = float(r["close_price"])
        if val > 0:
            nifty_map[str(r["trade_date"])] = round(val, 2)

    sorted_nifty_dates = sorted(nifty_map.keys())

    def _lookup_nifty_with_chg(dt: str) -> tuple[float, float]:
        if not sorted_nifty_dates:
            return 0.0, 0.0
        # Find exact or nearest prior close
        match_idx = -1
        for i, nd in enumerate(sorted_nifty_dates):
            if nd <= dt:
                match_idx = i
            else:
                break
        if match_idx < 0:
            return nifty_map[sorted_nifty_dates[0]], 0.0
        cur_close = nifty_map[sorted_nifty_dates[match_idx]]
        if match_idx > 0:
            prev_close = nifty_map[sorted_nifty_dates[match_idx - 1]]
            chg_pct = (
                round(((cur_close - prev_close) / prev_close) * 100.0, 2)
                if prev_close > 0
                else 0.0
            )
            return cur_close, chg_pct
        return cur_close, 0.0

    # Keep 1 extra prior date to calculate accurate day-1 fii_idx_fut_chg
    window_dates = all_dates[-(target_days + 1) :]
    full_points: list[FIIHistoryPoint] = []
    for idx, dt in enumerate(window_dates):
        fii_net = by_date[dt].get("FII", 0)
        client_net = by_date[dt].get("Client", 0)
        prev_fii = by_date[window_dates[idx - 1]].get("FII", 0) if idx > 0 else fii_net
        prev_client = (
            by_date[window_dates[idx - 1]].get("Client", 0) if idx > 0 else client_net
        )
        fii_chg = fii_net - prev_fii if idx > 0 else 0
        client_chg = client_net - prev_client if idx > 0 else 0
        nifty_close, nifty_chg = _lookup_nifty_with_chg(dt)
        full_points.append(
            FIIHistoryPoint(
                date=dt,
                fii_idx_fut_net=fii_net,
                fii_idx_fut_chg=fii_chg,
                client_idx_fut_net=client_net,
                client_idx_fut_chg=client_chg,
                nifty_close=nifty_close,
                nifty_chg_pct=nifty_chg,
            )
        )

    points = full_points[-target_days:]
    return FIIHistoryResponse(
        market_date=points[-1].date,
        days=len(points),
        points=points,
    )


def get_fo_heatmap_data() -> FOHeatmapResponse:
    """Return all active NSE F&O stocks grouped by sector for the treemap heatmap."""
    fo_date = _get_latest_fo_date()
    if not fo_date:
        return mock_smart_money.get_fo_heatmap_data()

    regimes = _compute_stock_regimes_batch(fo_date)
    regime_by_sym = {r.symbol: r.regime_label for r in regimes}

    with get_connection() as conn:
        cash_date_row = conn.execute(
            "SELECT MAX(trade_date) AS d FROM cash_delivery WHERE trade_date <= ?",
            (fo_date,),
        ).fetchone()
        cash_date = str(cash_date_row["d"]) if cash_date_row and cash_date_row["d"] else fo_date

        cash_rows = conn.execute(
            """
            SELECT symbol, prev_close, close_price, ttl_trd_qnty, deliv_per
            FROM cash_delivery
            WHERE trade_date = ?
            """,
            (cash_date,),
        ).fetchall()

        fo_stock_rows = conn.execute(
            """
            SELECT DISTINCT symbol
            FROM fo_contracts
            WHERE trade_date = ? AND instrument IN ('STF', 'STO')
            """,
            (fo_date,),
        ).fetchall()

        fut_rows = conn.execute(
            """
            SELECT symbol, expiry_date, open_interest, chg_in_oi
            FROM fo_contracts
            WHERE trade_date = ? AND instrument = 'STF' AND expiry_date > ?
            ORDER BY symbol ASC, expiry_date ASC
            """,
            (fo_date, fo_date),
        ).fetchall()
        if not fut_rows:
            fut_rows = conn.execute(
                """
                SELECT symbol, expiry_date, open_interest, chg_in_oi
                FROM fo_contracts
                WHERE trade_date = ? AND instrument = 'STF' AND expiry_date >= ?
                ORDER BY symbol ASC, expiry_date ASC
                """,
                (fo_date, fo_date),
            ).fetchall()

        iv_rows = conn.execute(
            """
            SELECT symbol, atm_iv
            FROM (
                SELECT symbol, atm_iv,
                       ROW_NUMBER() OVER (
                           PARTITION BY symbol ORDER BY trade_date DESC
                       ) AS rn
                FROM iv_history
                WHERE trade_date <= ?
            )
            WHERE rn <= 252
            ORDER BY symbol ASC, rn ASC
            """,
            (fo_date,),
        ).fetchall()

    fo_stocks = {str(r["symbol"]) for r in fo_stock_rows}
    if not fo_stocks or not cash_rows:
        return mock_smart_money.get_fo_heatmap_data()

    iv_series_by_sym: dict[str, list[float]] = {}
    for ir in iv_rows:
        val = float(ir["atm_iv"] or 0.0)
        if val > 0:
            iv_series_by_sym.setdefault(str(ir["symbol"]).upper(), []).append(val)

    # Nearest-expiry Stock Futures OI & 1D Chg per symbol
    nearest_fut_exp: dict[str, str] = {}
    fut_totals: dict[str, list[int]] = {}
    for r in fut_rows:
        sym = str(r["symbol"])
        exp = str(r["expiry_date"])
        if sym not in nearest_fut_exp:
            nearest_fut_exp[sym] = exp
        if exp != nearest_fut_exp[sym]:
            continue
        pair = fut_totals.setdefault(sym, [0, 0])
        pair[0] += int(r["open_interest"] or 0)
        pair[1] += int(r["chg_in_oi"] or 0)

    MIN_PRICE_CHG_PCT = 0.5
    MIN_OI_CHG_PCT = 2.0

    items: list[HeatmapStockItem] = []
    for r in cash_rows:
        sym = str(r["symbol"])
        if sym not in fo_stocks:
            continue
        pc = float(r["prev_close"])
        cp = float(r["close_price"])
        vol = int(r["ttl_trd_qnty"])
        deliv = float(r["deliv_per"])
        if pc <= 0 or cp <= 0:
            continue

        chg_pct = round(((cp - pc) / pc) * 100.0, 2)
        turnover_cr = round((cp * vol) / 1e7, 2)

        fut_oi, fut_chg = fut_totals.get(sym, [0, 0])
        prev_oi = fut_oi - fut_chg
        if prev_oi > 0:
            fut_oi_chg_pct = round((fut_chg / prev_oi) * 100.0, 2)
        elif fut_oi > 0 and fut_chg > 0:
            fut_oi_chg_pct = 100.0
        else:
            fut_oi_chg_pct = 0.0

        if abs(chg_pct) < MIN_PRICE_CHG_PCT or abs(fut_oi_chg_pct) < MIN_OI_CHG_PCT:
            buildup: HeatmapBuildupType = "Neutral"
        elif chg_pct > 0 and fut_oi_chg_pct > 0:
            buildup = "Long Buildup"
        elif chg_pct > 0 and fut_oi_chg_pct < 0:
            buildup = "Short Covering"
        elif chg_pct < 0 and fut_oi_chg_pct > 0:
            buildup = "Short Buildup"
        elif chg_pct < 0 and fut_oi_chg_pct < 0:
            buildup = "Long Unwinding"
        else:
            buildup = "Neutral"

        sym_ivs = iv_series_by_sym.get(sym.upper(), [])
        atm_iv_val = round(sym_ivs[0], 2) if sym_ivs else None
        atm_iv_chg_val = (
            round(sym_ivs[0] - sym_ivs[1], 2) if len(sym_ivs) >= 2 else None
        )
        iv_pctl_val = (
            round(
                (sum(1 for v in sym_ivs if v < sym_ivs[0]) / len(sym_ivs)) * 100.0,
                1,
            )
            if len(sym_ivs) >= 20
            else None
        )

        items.append(
            HeatmapStockItem(
                symbol=sym,
                sector=HEATMAP_SECTOR_MAP.get(sym, "Others"),
                ltp=round(cp, 2),
                chg_pct=chg_pct,
                turnover_cr=turnover_cr,
                futures_oi_chg_pct=fut_oi_chg_pct,
                futures_buildup=buildup,
                delivery_pct=round(deliv, 1),
                regime_label=regime_by_sym.get(sym, "CHOPPY"),
                atm_iv=atm_iv_val,
                atm_iv_chg=atm_iv_chg_val,
                iv_percentile=iv_pctl_val,
            )
        )

    if not items:
        return mock_smart_money.get_fo_heatmap_data()

    items.sort(key=lambda x: x.turnover_cr, reverse=True)
    present_sectors = {i.sector for i in items}
    sectors = [s for s in HEATMAP_SECTOR_ORDER if s in present_sectors]

    summary = FOHeatmapSummary(
        total_stocks=len(items),
        advancers=sum(1 for i in items if i.chg_pct > 0),
        decliners=sum(1 for i in items if i.chg_pct < 0),
        unchanged=sum(1 for i in items if i.chg_pct == 0),
        long_buildup=sum(1 for i in items if i.futures_buildup == "Long Buildup"),
        short_covering=sum(1 for i in items if i.futures_buildup == "Short Covering"),
        short_buildup=sum(1 for i in items if i.futures_buildup == "Short Buildup"),
        long_unwinding=sum(1 for i in items if i.futures_buildup == "Long Unwinding"),
        neutral=sum(1 for i in items if i.futures_buildup == "Neutral"),
    )
    return FOHeatmapResponse(
        market_date=cash_date,
        sectors=sectors,
        thresholds=HeatmapThresholds(
            min_price_chg_pct=MIN_PRICE_CHG_PCT,
            min_oi_chg_pct=MIN_OI_CHG_PCT,
        ),
        summary=summary,
        items=items,
    )


def _get_latest_fo_date() -> str | None:
    with get_connection() as conn:
        row = conn.execute("SELECT MAX(trade_date) AS d FROM fo_contracts").fetchone()
    return str(row["d"]) if row and row["d"] else None


def _derive_regime_label(score: int) -> Literal["TRENDING", "CHOPPY", "PINNING"]:
    """Derive regime classification strictly from numeric score with zero overrides."""
    if score >= 70:
        return "TRENDING"
    if score >= 35:
        return "CHOPPY"
    return "PINNING"


def _classify_futures_buildup(
    spot_chg_pct: float, fut_oi_chg: int
) -> Literal["Long Buildup", "Short Buildup", "Short Covering", "Long Unwinding"]:
    if spot_chg_pct >= 0 and fut_oi_chg >= 0:
        return "Long Buildup"
    if spot_chg_pct < 0 and fut_oi_chg >= 0:
        return "Short Buildup"
    if spot_chg_pct >= 0 and fut_oi_chg < 0:
        return "Short Covering"
    return "Long Unwinding"


def _clean_zero(val: float, decimals: int = 2) -> float:
    """Round cleanly and prevent IEEE-754 negative zero (-0.00%)."""
    rounded = round(val, decimals)
    threshold = 0.5 * (10.0 ** (-decimals))
    return 0.0 if abs(rounded) < threshold else rounded


def _compute_regime_core(
    spot_price: float,
    spot_chg_pct: float,
    max_pain_strike: float,
    pcr_oi: float,
    fut_oi_chg: int,
) -> tuple[RegimeInfo, float]:
    """Single shared 0-100 Regime Score, strict label, max-pain distance, and factor breakdown."""
    oi_buildup = _classify_futures_buildup(spot_chg_pct, fut_oi_chg)
    max_pain_dist_pct = (
        _clean_zero(((max_pain_strike - spot_price) / spot_price) * 100.0)
        if spot_price > 0
        else 0.0
    )
    spot_vs_mp_pct = _clean_zero(-max_pain_dist_pct)

    abs_chg = abs(spot_chg_pct)
    abs_mp_dist = abs(max_pain_dist_pct)

    move_score = min(abs_chg / 2.2, 1.0) * 45.0
    mp_score = min(abs_mp_dist / 1.5, 1.0) * 30.0
    align_points = 0.0
    if (spot_chg_pct > 0 and pcr_oi >= 1.0) or (spot_chg_pct < 0 and pcr_oi <= 0.9):
        align_points += 15.0
    else:
        align_points += 6.0
    if oi_buildup in ("Long Buildup", "Short Buildup"):
        align_points += 10.0
    else:
        align_points += 4.0

    regime_score = int(round(min(96.0, max(12.0, move_score + mp_score + align_points))))
    regime_label = _derive_regime_label(regime_score)

    trend_bias: Literal["bullish", "bearish", "neutral"] = (
        "bullish"
        if spot_chg_pct >= 0.4
        else ("bearish" if spot_chg_pct <= -0.4 else "neutral")
    )
    trend_strength_str = (
        f"Strong ({spot_chg_pct:+.2f}%)"
        if abs_chg >= 1.0
        else (
            f"Compressed ({spot_chg_pct:+.2f}%)"
            if abs_chg < 0.4
            else f"Moderate ({spot_chg_pct:+.2f}%)"
        )
    )
    oi_align_bias: Literal["bullish", "bearish", "neutral"] = (
        "bullish" if pcr_oi >= 1.05 else ("bearish" if pcr_oi <= 0.85 else "neutral")
    )
    oi_align_str = (
        "Put-heavy support"
        if oi_align_bias == "bullish"
        else ("Call-heavy cap" if oi_align_bias == "bearish" else "Balanced walls")
    )

    factors = [
        RegimeFactor(label="Trend Strength", value=trend_strength_str, bias=trend_bias),
        RegimeFactor(
            label="Options OI Alignment", value=oi_align_str, bias=oi_align_bias
        ),
        RegimeFactor(
            label="Dist. vs Max Pain",
            value="0.00%" if spot_vs_mp_pct == 0.0 else f"{spot_vs_mp_pct:+.2f}%",
            bias="neutral" if abs_mp_dist < 0.35 else trend_bias,
        ),
    ]

    return (
        RegimeInfo(
            score=regime_score,
            label=regime_label,
            oi_buildup=oi_buildup,
            factors=factors,
        ),
        max_pain_dist_pct,
    )


def compute_symbol_regime(
    symbol: str, expiry_date: str | None = None
) -> tuple[RegimeInfo, float]:
    """Single source of truth for a symbol's 0-100 Regime Score and strict label."""
    radar = get_oi_radar(symbol, expiry_date or "nearest")
    return radar.regime, radar.spot_chg_pct


def _compute_stock_regimes_batch(fo_date: str) -> list[StockRegimeItem]:
    """Batch-compute regime_label, regime_score, and spot_chg_pct for all F&O stocks via _compute_regime_core."""
    with get_connection() as conn:
        cash_map = {
            str(r["symbol"]): (float(r["prev_close"]), float(r["close_price"]))
            for r in conn.execute(
                "SELECT symbol, prev_close, close_price FROM cash_delivery WHERE trade_date = ?",
                (fo_date,),
            ).fetchall()
        }

        fut_chg_map: dict[str, int] = {}
        fut_near_exp: dict[str, str] = {}
        fut_spot_map: dict[str, float] = {}
        stf_rows = conn.execute(
            """
            SELECT symbol, expiry_date, underlying_price, close_price, chg_in_oi
            FROM fo_contracts
            WHERE trade_date = ? AND instrument = 'STF' AND expiry_date > ?
            ORDER BY symbol ASC, expiry_date ASC
            """,
            (fo_date, fo_date),
        ).fetchall()
        if not stf_rows:
            stf_rows = conn.execute(
                """
                SELECT symbol, expiry_date, underlying_price, close_price, chg_in_oi
                FROM fo_contracts
                WHERE trade_date = ? AND instrument = 'STF' AND expiry_date >= ?
                ORDER BY symbol ASC, expiry_date ASC
                """,
                (fo_date, fo_date),
            ).fetchall()
        for r in stf_rows:
            sym = str(r["symbol"])
            exp = str(r["expiry_date"])
            if sym not in fut_near_exp:
                fut_near_exp[sym] = exp
                fut_spot_map[sym] = float(r["underlying_price"]) or float(r["close_price"])
            if exp == fut_near_exp[sym]:
                fut_chg_map[sym] = fut_chg_map.get(sym, 0) + int(r["chg_in_oi"] or 0)

        # Nearest active option expiry per stock (rolls past same-day settled expiry)
        min_exp_rows = conn.execute(
            """
            SELECT symbol, MIN(expiry_date) AS min_exp
            FROM fo_contracts
            WHERE trade_date = ? AND instrument = 'STO' AND expiry_date > ?
            GROUP BY symbol
            """,
            (fo_date, fo_date),
        ).fetchall()
        if not min_exp_rows:
            min_exp_rows = conn.execute(
                """
                SELECT symbol, MIN(expiry_date) AS min_exp
                FROM fo_contracts
                WHERE trade_date = ? AND instrument = 'STO' AND expiry_date >= ?
                GROUP BY symbol
                """,
                (fo_date, fo_date),
            ).fetchall()
        nearest_exp_map = {
            str(r["symbol"]): str(r["min_exp"]) for r in min_exp_rows
        }

        opt_rows = conn.execute(
            """
            SELECT symbol, expiry_date, strike_price, option_type, underlying_price, open_interest
            FROM fo_contracts
            WHERE trade_date = ? AND instrument = 'STO'
            ORDER BY symbol ASC, strike_price ASC
            """,
            (fo_date,),
        ).fetchall()

    # Group nearest-expiry option rows per stock identically to get_oi_radar
    by_sym: dict[str, dict[str, object]] = {}
    for r in opt_rows:
        sym = str(r["symbol"])
        if str(r["expiry_date"]) != nearest_exp_map.get(sym):
            continue
        bucket = by_sym.setdefault(
            sym, {"spot": 0.0, "strikes": {}}
        )
        up = float(r["underlying_price"])
        if up > 0 and bucket["spot"] == 0.0:
            bucket["spot"] = up
        strikes: dict[float, list[int]] = bucket["strikes"]  # type: ignore[assignment]
        k = float(r["strike_price"])
        pair = strikes.setdefault(k, [0, 0])
        ot = str(r["option_type"]).upper()
        oi = int(r["open_interest"])
        if ot == "CE":
            pair[0] += oi
        elif ot == "PE":
            pair[1] += oi

    regimes: list[StockRegimeItem] = []
    for sym in sorted(by_sym.keys()):
        bucket = by_sym[sym]
        strikes_dict: dict[float, list[int]] = bucket["strikes"]  # type: ignore[assignment]
        if not strikes_dict:
            continue

        spot = float(bucket["spot"])  # type: ignore[arg-type]
        if spot <= 0 and sym in fut_spot_map:
            spot = fut_spot_map[sym]
        cash_pair = cash_map.get(sym)
        if spot <= 0 and cash_pair:
            spot = cash_pair[1]

        spot_chg_pct = 0.0
        if cash_pair and cash_pair[0] > 0:
            spot_chg_pct = round(
                ((cash_pair[1] - cash_pair[0]) / cash_pair[0]) * 100.0, 2
            )

        sorted_k = sorted(strikes_dict.keys())
        tuples = [(k, strikes_dict[k][0], strikes_dict[k][1]) for k in sorted_k]
        max_pain = _compute_max_pain(tuples)

        tot_c = sum(strikes_dict[k][0] for k in sorted_k)
        tot_p = sum(strikes_dict[k][1] for k in sorted_k)
        pcr_oi = round(tot_p / max(tot_c, 1), 2)

        regime_info, _ = _compute_regime_core(
            spot_price=spot,
            spot_chg_pct=spot_chg_pct,
            max_pain_strike=max_pain,
            pcr_oi=pcr_oi,
            fut_oi_chg=fut_chg_map.get(sym, 0),
        )

        regimes.append(
            StockRegimeItem(
                symbol=sym,
                regime_label=regime_info.label,
                regime_score=regime_info.score,
                spot_chg_pct=spot_chg_pct,
            )
        )

    return regimes


def get_fo_symbols() -> FOSymbolsResponse:
    """Return all 6 indices and all active NSE F&O stocks with regime tags."""
    fo_date = _get_latest_fo_date()
    if not fo_date:
        return mock_fo_radar.get_fo_symbols()

    with get_connection() as conn:
        available = {
            str(r["symbol"])
            for r in conn.execute(
                "SELECT DISTINCT symbol FROM fo_contracts WHERE trade_date = ?",
                (fo_date,),
            ).fetchall()
        }
        stocks = [
            str(r["symbol"])
            for r in conn.execute(
                """
                SELECT DISTINCT symbol FROM fo_contracts
                WHERE trade_date = ? AND instrument IN ('STF', 'STO')
                ORDER BY symbol ASC
                """,
                (fo_date,),
            ).fetchall()
        ]

    indices = [
        IndexSymbolItem(symbol=sym, exchange=ex)
        for sym, ex in INDEX_DEFINITIONS
        if sym in available
    ]
    if not indices:
        indices = [
            IndexSymbolItem(symbol=sym, exchange=ex) for sym, ex in INDEX_DEFINITIONS
        ]

    stock_regimes = _compute_stock_regimes_batch(fo_date)
    return FOSymbolsResponse(
        indices=indices, stocks=stocks, stock_regimes=stock_regimes
    )


def get_regime_filtered_stocks(regime: str) -> RegimeFilterResponse:
    """Return F&O stocks filtered by regime classification."""
    fo_date = _get_latest_fo_date()
    if not fo_date:
        return mock_fo_radar.get_regime_filtered_stocks(regime)

    all_regimes = _compute_stock_regimes_batch(fo_date)
    upper = regime.strip().upper()
    filtered = (
        all_regimes
        if upper in ("ALL", "")
        else [r for r in all_regimes if r.regime_label == upper]
    )
    filtered.sort(key=lambda r: r.regime_score, reverse=True)
    return RegimeFilterResponse(
        market_date=fo_date,
        regime=upper or "ALL",
        total_count=len(filtered),
        stocks=filtered,
    )


def is_valid_symbol(symbol: str) -> bool:
    """Verify symbol exists in SQLite F&O contracts (or mock fallback if DB empty)."""
    fo_date = _get_latest_fo_date()
    if not fo_date:
        return mock_fo_radar.is_valid_symbol(symbol)

    sym = symbol.strip().upper()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT 1 FROM fo_contracts WHERE trade_date = ? AND symbol = ? LIMIT 1",
            (fo_date, sym),
        ).fetchone()
    return row is not None


def _compute_max_pain(strikes_data: list[tuple[float, int, int]]) -> float:
    """Find strike K minimizing total option-writer payout across all strikes S."""
    best_strike = strikes_data[0][0]
    best_payout = math.inf
    for k, _, _ in strikes_data:
        payout = 0.0
        for s, call_oi, put_oi in strikes_data:
            if k > s:
                payout += (k - s) * call_oi
            elif s > k:
                payout += (s - k) * put_oi
        if payout < best_payout:
            best_payout = payout
            best_strike = k
    return best_strike


def _classify_option_activity(
    put_chg: int, call_chg: int
) -> Literal[
    "Put Writing", "Call Writing", "Call Unwinding", "Put Unwinding", "Balanced"
]:
    if put_chg > 0 and put_chg > abs(call_chg) * 0.7 and put_chg >= call_chg:
        return "Put Writing"
    if call_chg > 0 and call_chg > abs(put_chg) * 0.7 and call_chg > put_chg:
        return "Call Writing"
    if call_chg < 0 and abs(call_chg) >= abs(put_chg):
        return "Call Unwinding"
    if put_chg < 0 and abs(put_chg) > abs(call_chg):
        return "Put Unwinding"
    return "Balanced"


def _compute_pcr_meaning(pcr: float) -> str:
    if pcr > 1.50:
        return "Overbought (Very Bullish)"
    if pcr >= 1.20:
        return "Bullish (Strong Put Support)"
    if pcr >= 0.85:
        return "Neutral (Balanced)"
    if pcr >= 0.60:
        return "Bearish (Call-Heavy Resistance)"
    return "Oversold (Heavy Call Writing)"


def _classify_expiry_type(
    exp_date_str: str, ref_date_str: str
) -> Literal["Weekly", "Monthly", "Quarterly", "Yearly"]:
    dt = datetime.strptime(exp_date_str, "%Y-%m-%d").date()
    ref_dt = datetime.strptime(ref_date_str, "%Y-%m-%d").date()
    days_out = (dt - ref_dt).days
    is_month_end = (dt + timedelta(days=7)).month != dt.month

    if days_out > 270:
        return "Yearly"
    if not is_month_end:
        return "Weekly"
    if dt.month in (3, 6, 9, 12) and days_out > 45:
        return "Quarterly"
    return "Monthly"


def _format_expiry_label(exp_date_str: str) -> str:
    dt = datetime.strptime(exp_date_str, "%Y-%m-%d").date()
    return dt.strftime("%d %b %Y")


def _compute_hv20(
    symbol: str, as_of_date: str, is_index: bool
) -> float | None:
    """Compute annualized 20-day realized volatility (%) from the last 21 daily closes."""
    with get_connection() as conn:
        if is_index:
            rows = conn.execute(
                """
                SELECT close_price
                FROM index_history
                WHERE symbol = ? AND trade_date <= ?
                ORDER BY trade_date DESC
                LIMIT 21
                """,
                (symbol, as_of_date),
            ).fetchall()
            if len(rows) < 15:
                rows = conn.execute(
                    """
                    SELECT close_price
                    FROM index_spot_daily
                    WHERE symbol = ? AND trade_date <= ?
                    ORDER BY trade_date DESC
                    LIMIT 21
                    """,
                    (symbol, as_of_date),
                ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT close_price
                FROM cash_delivery
                WHERE symbol = ? AND trade_date <= ?
                ORDER BY trade_date DESC
                LIMIT 21
                """,
                (symbol, as_of_date),
            ).fetchall()

    closes = [float(r["close_price"]) for r in reversed(rows) if float(r["close_price"]) > 0]
    if len(closes) < 15:
        return None

    returns = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))]
    if len(returns) < 2:
        return None
    mean_r = sum(returns) / len(returns)
    var_r = sum((r - mean_r) ** 2 for r in returns) / (len(returns) - 1)
    hv = math.sqrt(var_r) * math.sqrt(252.0) * 100.0
    return round(hv, 2)


def _compute_benchmark_iv_from_db(
    sym: str, fo_date: str, spot_price: float, fut_rows: list[object]
) -> float | None:
    """Compute the DTE >= 5 benchmark ATM IV from SQLite to compare against iv_history."""
    return compute_benchmark_atm_ivs_from_db([sym], fo_date=fo_date).get(sym.upper())


def _compute_iv_metrics(
    sym: str,
    fo_date: str,
    chosen_expiry: str,
    opt_rows: list[object],
    fut_rows: list[object],
    spot_price: float,
    is_index: bool,
) -> tuple[float | None, float | None, float | None, int, str | None]:
    """Compute Black-76 ATM IV, 20D HV, 1-Year IV Percentile, history days, and IV status."""
    matched_fut = next(
        (
            float(fr["close_price"])
            for fr in fut_rows
            if str(fr["expiry_date"]) == chosen_expiry and float(fr["close_price"]) > 0
        ),
        0.0,
    )
    raw_iv = compute_forward_and_atm_iv(
        opt_rows=opt_rows,
        futures_price=matched_fut,
        spot_price=spot_price,
        trade_date_str=fo_date,
        expiry_date_str=chosen_expiry,
    )
    atm_iv = round(raw_iv, 2) if raw_iv is not None else None
    hv_20 = _compute_hv20(sym, fo_date, is_index)

    with get_connection() as conn:
        hist_rows = conn.execute(
            """
            SELECT atm_iv
            FROM iv_history
            WHERE symbol = ?
            ORDER BY trade_date DESC
            LIMIT 252
            """,
            (sym,),
        ).fetchall()

    hist_ivs = [float(r["atm_iv"]) for r in hist_rows if float(r["atm_iv"]) > 0]
    iv_history_days = len(hist_ivs)

    # Compare against benchmark DTE >= 5 ATM IV so scale matches iv_history
    bench_iv: float | None = None
    try:
        dte_sel = (
            datetime.strptime(chosen_expiry, "%Y-%m-%d").date()
            - datetime.strptime(fo_date, "%Y-%m-%d").date()
        ).days
    except ValueError:
        dte_sel = 0

    if dte_sel >= 5 and matched_fut > 0 and raw_iv is not None:
        bench_iv = raw_iv
    else:
        bench_iv = _compute_benchmark_iv_from_db(sym, fo_date, spot_price, fut_rows)
        if bench_iv is None:
            bench_iv = raw_iv

    iv_percentile: float | None = None
    iv_status: str | None = None

    if iv_history_days >= 20 and bench_iv is not None:
        below_cnt = sum(1 for h in hist_ivs if h < bench_iv)
        iv_percentile = round((below_cnt / iv_history_days) * 100.0, 1)
        if iv_percentile >= 80.0:
            iv_status = "High (Expensive)"
        elif iv_percentile <= 20.0:
            iv_status = "Low (Cheap)"
        else:
            iv_status = "Moderate"
    elif atm_iv is not None and hv_20 is not None and hv_20 > 0:
        ratio = atm_iv / hv_20
        if ratio >= 1.15:
            iv_status = "Expensive"
        elif ratio <= 0.85:
            iv_status = "Cheap"
        else:
            iv_status = "Fair"

    return atm_iv, hv_20, iv_percentile, iv_history_days, iv_status


def get_oi_radar(symbol: str, expiry: str = "nearest") -> OIRadarResponse:
    """Compute real diverging OI walls, Max Pain, key levels, and regime from SQLite."""
    fo_date = _get_latest_fo_date()
    if not fo_date:
        return mock_fo_radar.get_oi_radar(symbol, expiry)

    sym = symbol.strip().upper()
    with get_connection() as conn:
        exp_rows = conn.execute(
            """
            SELECT DISTINCT expiry_date
            FROM fo_contracts
            WHERE trade_date = ? AND symbol = ? AND instrument IN ('IDO', 'STO')
              AND expiry_date > ?
            ORDER BY expiry_date ASC
            """,
            (fo_date, sym, fo_date),
        ).fetchall()
        if not exp_rows:
            exp_rows = conn.execute(
                """
                SELECT DISTINCT expiry_date
                FROM fo_contracts
                WHERE trade_date = ? AND symbol = ? AND instrument IN ('IDO', 'STO')
                  AND expiry_date >= ?
                ORDER BY expiry_date ASC
                """,
                (fo_date, sym, fo_date),
            ).fetchall()
        if not exp_rows:
            exp_rows = conn.execute(
                """
                SELECT DISTINCT expiry_date
                FROM fo_contracts
                WHERE trade_date = ? AND symbol = ? AND instrument IN ('IDO', 'STO')
                ORDER BY expiry_date ASC
                """,
                (fo_date, sym),
            ).fetchall()

        if not exp_rows:
            return mock_fo_radar.get_oi_radar(symbol, expiry)

        expiries = [str(r["expiry_date"]) for r in exp_rows]
        available_expiries = [
            ExpiryOption(
                date=e,
                label=_format_expiry_label(e),
                type=_classify_expiry_type(e, fo_date),
            )
            for e in expiries
        ]

        if expiry == "nearest":
            selected_expiries = [expiries[0]]
            chosen_expiry = expiries[0]
        elif expiry == "next":
            chosen_expiry = expiries[min(1, len(expiries) - 1)]
            selected_expiries = [chosen_expiry]
        elif expiry == "monthly":
            monthly_candidates = [
                eo.date
                for eo in available_expiries
                if eo.type in ("Monthly", "Quarterly")
                and (datetime.strptime(eo.date, "%Y-%m-%d").date() - datetime.strptime(fo_date, "%Y-%m-%d").date()).days >= 5
            ]
            chosen_expiry = (
                monthly_candidates[0]
                if monthly_candidates
                else expiries[0]
            )
            selected_expiries = [chosen_expiry]
        elif expiry in expiries:
            chosen_expiry = expiry
            selected_expiries = [expiry]
        else:
            chosen_expiry = expiries[0]
            selected_expiries = [expiries[0]]

        placeholders = ", ".join("?" for _ in selected_expiries)
        opt_rows = conn.execute(
            f"""
            SELECT exchange, strike_price, option_type, close_price,
                   underlying_price, open_interest, chg_in_oi, volume
            FROM fo_contracts
            WHERE trade_date = ? AND symbol = ? AND expiry_date IN ({placeholders})
              AND instrument IN ('IDO', 'STO')
            ORDER BY strike_price ASC
            """,
            (fo_date, sym, *selected_expiries),
        ).fetchall()

        fut_rows = conn.execute(
            """
            SELECT expiry_date, close_price, prev_close, underlying_price,
                   open_interest, chg_in_oi, volume
            FROM fo_contracts
            WHERE trade_date = ? AND symbol = ? AND instrument IN ('IDF', 'STF')
            ORDER BY expiry_date ASC
            """,
            (fo_date, sym),
        ).fetchall()

        cash_row = conn.execute(
            """
            SELECT prev_close, close_price
            FROM cash_delivery
            WHERE trade_date = ? AND symbol = ?
            """,
            (fo_date, sym),
        ).fetchone()

        prev_index_spot_row = conn.execute(
            """
            SELECT close_price
            FROM index_spot_daily
            WHERE symbol = ? AND trade_date < ?
            ORDER BY trade_date DESC
            LIMIT 1
            """,
            (sym, fo_date),
        ).fetchone()

    if not opt_rows:
        return mock_fo_radar.get_oi_radar(symbol, expiry)

    exchange: Literal["NSE", "BSE"] = (
        "BSE" if str(opt_rows[0]["exchange"]) == "BSE" else "NSE"
    )

    # Determine Spot Price & exact Spot % Change (never comparing Spot to Futures PrvsClsgPric)
    spot_price = 0.0
    for r in opt_rows:
        up = float(r["underlying_price"])
        if up > 0:
            spot_price = up
            break
    if spot_price <= 0 and fut_rows:
        spot_price = float(fut_rows[0]["underlying_price"]) or float(
            fut_rows[0]["close_price"]
        )
    if spot_price <= 0 and cash_row:
        spot_price = float(cash_row["close_price"])

    index_symbol_set = {s for s, _ in INDEX_DEFINITIONS}
    spot_chg_pct = 0.0
    if sym in index_symbol_set:
        if prev_index_spot_row and float(prev_index_spot_row["close_price"]) > 0 and spot_price > 0:
            prev_spot = float(prev_index_spot_row["close_price"])
            spot_chg_pct = round(((spot_price - prev_spot) / prev_spot) * 100.0, 2)
    elif cash_row and float(cash_row["prev_close"]) > 0:
        pc = float(cash_row["prev_close"])
        cp = float(cash_row["close_price"])
        spot_chg_pct = round(((cp - pc) / pc) * 100.0, 2)

    # Aggregate Call & Put OI per strike
    strike_map: dict[float, dict[str, int]] = {}
    for r in opt_rows:
        k = float(r["strike_price"])
        ot = str(r["option_type"]).upper()
        entry = strike_map.setdefault(
            k, {"call_oi": 0, "put_oi": 0, "call_oi_chg": 0, "put_oi_chg": 0}
        )
        oi = int(r["open_interest"])
        chg = int(r["chg_in_oi"])
        if ot == "CE":
            entry["call_oi"] += oi
            entry["call_oi_chg"] += chg
        elif ot == "PE":
            entry["put_oi"] += oi
            entry["put_oi_chg"] += chg

    sorted_strikes = sorted(strike_map.keys())
    all_chain_tuples = [
        (k, strike_map[k]["call_oi"], strike_map[k]["put_oi"])
        for k in sorted_strikes
    ]

    max_pain_strike = _compute_max_pain(all_chain_tuples)

    # Find ATM strike
    atm_idx = min(
        range(len(sorted_strikes)),
        key=lambda i: abs(sorted_strikes[i] - spot_price),
    )
    atm_strike = sorted_strikes[atm_idx]

    # ±15 window for Call/Put walls
    w_start = max(0, atm_idx - 15)
    w_end = min(len(sorted_strikes), atm_idx + 16)
    wall_window = sorted_strikes[w_start:w_end]

    call_candidates = [k for k in wall_window if k >= spot_price] or wall_window
    put_candidates = [k for k in wall_window if k <= spot_price] or wall_window

    call_wall_strike = max(call_candidates, key=lambda k: strike_map[k]["call_oi"])
    put_wall_strike = max(put_candidates, key=lambda k: strike_map[k]["put_oi"])

    if strike_map[call_wall_strike]["call_oi"] == 0:
        call_wall_strike = max(wall_window, key=lambda k: strike_map[k]["call_oi"])
    if strike_map[put_wall_strike]["put_oi"] == 0:
        put_wall_strike = max(wall_window, key=lambda k: strike_map[k]["put_oi"])

    # Return up to ±20 strikes around ATM (41 strikes) so Strike Range controls can widen or narrow
    if len(sorted_strikes) <= 41:
        view_strikes = sorted_strikes
    else:
        lo = max(0, atm_idx - 20)
        hi = lo + 41
        if hi > len(sorted_strikes):
            hi = len(sorted_strikes)
            lo = max(0, hi - 41)
        view_strikes = sorted_strikes[lo:hi]

    # Determine strike interval cleanly from strikes around ATM
    diffs = [
        round(sorted_strikes[i + 1] - sorted_strikes[i], 2)
        for i in range(max(0, atm_idx - 3), min(len(sorted_strikes) - 1, atm_idx + 3))
        if sorted_strikes[i + 1] > sorted_strikes[i]
    ]
    strike_step = min(diffs) if diffs else 50.0

    # Ensure walls & max pain are visible or flagged cleanly
    total_call_oi = sum(strike_map[k]["call_oi"] for k in sorted_strikes)
    total_put_oi = sum(strike_map[k]["put_oi"] for k in sorted_strikes)
    total_call_chg = sum(strike_map[k]["call_oi_chg"] for k in sorted_strikes)
    total_put_chg = sum(strike_map[k]["put_oi_chg"] for k in sorted_strikes)

    pcr_oi = round(total_put_oi / max(total_call_oi, 1), 2)
    pcr_chg_oi = round(total_put_chg / max(abs(total_call_chg), 1), 2)

    call_dist_pct = (
        _clean_zero(((call_wall_strike - spot_price) / spot_price) * 100.0)
        if spot_price > 0
        else 0.0
    )
    put_dist_pct = (
        _clean_zero(((put_wall_strike - spot_price) / spot_price) * 100.0)
        if spot_price > 0
        else 0.0
    )
    active_futs = (
        [fr for fr in fut_rows if str(fr["expiry_date"]) > fo_date]
        or [fr for fr in fut_rows if str(fr["expiry_date"]) >= fo_date]
        or fut_rows
    )
    near_fut_exp = str(active_futs[0]["expiry_date"]) if active_futs else None
    fut_oi_chg = (
        sum(
            int(fr["chg_in_oi"])
            for fr in active_futs
            if str(fr["expiry_date"]) == near_fut_exp
        )
        if near_fut_exp
        else 0
    )
    spot_chg_pct = _clean_zero(spot_chg_pct)
    regime_info, max_pain_dist_pct = _compute_regime_core(
        spot_price=spot_price,
        spot_chg_pct=spot_chg_pct,
        max_pain_strike=max_pain_strike,
        pcr_oi=pcr_oi,
        fut_oi_chg=fut_oi_chg,
    )

    strikes = [
        StrikeOIItem(
            strike=k,
            call_oi=strike_map[k]["call_oi"],
            put_oi=strike_map[k]["put_oi"],
            call_oi_chg=strike_map[k]["call_oi_chg"],
            put_oi_chg=strike_map[k]["put_oi_chg"],
            buildup=_classify_option_activity(
                strike_map[k]["put_oi_chg"],
                strike_map[k]["call_oi_chg"],
            ),
            is_atm=k == atm_strike,
            is_call_wall=k == call_wall_strike,
            is_put_wall=k == put_wall_strike,
            is_max_pain=k == max_pain_strike,
        )
        for k in view_strikes
    ]

    atm_iv, hv_20, iv_percentile, iv_history_days, iv_status = _compute_iv_metrics(
        sym=sym,
        fo_date=fo_date,
        chosen_expiry=chosen_expiry,
        opt_rows=opt_rows,
        fut_rows=fut_rows,
        spot_price=spot_price,
        is_index=(sym in index_symbol_set),
    )

    spot_clean = round(spot_price, 2)
    upside_pts = round(call_wall_strike - spot_clean, 2)
    downside_pts = round(spot_clean - put_wall_strike, 2)
    long_rr = (
        round(upside_pts / downside_pts, 2)
        if upside_pts > 0 and downside_pts > 0
        else None
    )
    short_rr = (
        round(downside_pts / upside_pts, 2)
        if upside_pts > 0 and downside_pts > 0
        else None
    )

    return OIRadarResponse(
        symbol=sym,
        exchange=exchange,
        expiry=expiry,
        expiry_date=chosen_expiry,
        available_expiries=available_expiries,
        spot_price=spot_clean,
        spot_chg_pct=spot_chg_pct,
        atm_strike=atm_strike,
        strike_step=strike_step,
        atm_iv=atm_iv,
        hv_20=hv_20,
        iv_percentile=iv_percentile,
        iv_history_days=iv_history_days,
        iv_status=iv_status,
        key_levels=KeyLevels(
            call_wall=StrikeWallLevel(
                strike=call_wall_strike,
                oi=strike_map[call_wall_strike]["call_oi"],
                oi_chg=strike_map[call_wall_strike]["call_oi_chg"],
                dist_pct=call_dist_pct,
            ),
            put_wall=StrikeWallLevel(
                strike=put_wall_strike,
                oi=strike_map[put_wall_strike]["put_oi"],
                oi_chg=strike_map[put_wall_strike]["put_oi_chg"],
                dist_pct=put_dist_pct,
            ),
            max_pain=max_pain_strike,
            max_pain_dist_pct=max_pain_dist_pct,
            upside_pts=upside_pts,
            downside_pts=downside_pts,
            long_rr=long_rr,
            short_rr=short_rr,
            pcr_oi=pcr_oi,
            pcr_chg_oi=pcr_chg_oi,
            pcr_meaning=_compute_pcr_meaning(pcr_oi),
            pcr_chg_meaning=_compute_pcr_meaning(pcr_chg_oi),
            total_call_oi=total_call_oi,
            total_put_oi=total_put_oi,
            total_call_oi_chg=total_call_chg,
            total_put_oi_chg=total_put_chg,
        ),
        regime=regime_info,
        strikes=strikes,
    )


def get_top_setups() -> TopSetupsResponse:
    """Dynamically rank F&O stocks from SQLite to surface 6 setups (2 Bullish, 2 Bearish, 2 lowest-score Choppy/Pinning)."""
    fo_date = _get_latest_fo_date()
    if not fo_date:
        return mock_fo_radar.get_top_setups()

    all_regimes = _compute_stock_regimes_batch(fo_date)
    if not all_regimes:
        return mock_fo_radar.get_top_setups()

    with get_connection() as conn:
        vol_map = {
            str(r["symbol"]): int(r["tv"] or 0)
            for r in conn.execute(
                """
                SELECT symbol, SUM(volume) AS tv
                FROM fo_contracts
                WHERE trade_date = ? AND instrument IN ('STF', 'STO')
                GROUP BY symbol
                """,
                (fo_date,),
            ).fetchall()
        }

    liquid_regimes = [r for r in all_regimes if vol_map.get(r.symbol, 0) > 0]
    pool_source = liquid_regimes if len(liquid_regimes) >= 20 else all_regimes

    bull_cands = sorted(
        [r for r in pool_source if r.spot_chg_pct > 0],
        key=lambda r: (r.regime_score, r.spot_chg_pct, vol_map.get(r.symbol, 0)),
        reverse=True,
    )[:15]
    bear_cands = sorted(
        [r for r in pool_source if r.spot_chg_pct < 0],
        key=lambda r: (r.regime_score, abs(r.spot_chg_pct), vol_map.get(r.symbol, 0)),
        reverse=True,
    )[:15]
    low_cands = sorted(
        [r for r in pool_source if r.regime_score < 70],
        key=lambda r: (r.regime_score, abs(r.spot_chg_pct), -vol_map.get(r.symbol, 0)),
    )[:15]

    cand_syms: list[str] = []
    seen: set[str] = set()
    for item in bull_cands + bear_cands + low_cands:
        if item.symbol not in seen:
            seen.add(item.symbol)
            cand_syms.append(item.symbol)

    radars: list[OIRadarResponse] = []
    for sym in cand_syms:
        try:
            radars.append(get_oi_radar(sym, "nearest"))
        except Exception:
            continue

    bullish_pool = sorted(
        [
            r
            for r in radars
            if r.spot_chg_pct > 0 and r.regime.oi_buildup in ("Long Buildup", "Short Covering")
        ],
        key=lambda r: (r.regime.score, r.spot_chg_pct),
        reverse=True,
    )
    if len(bullish_pool) < 2:
        bullish_pool = sorted(
            [r for r in radars if r.spot_chg_pct > 0],
            key=lambda r: (r.regime.score, r.spot_chg_pct),
            reverse=True,
        )

    bearish_pool = sorted(
        [
            r
            for r in radars
            if r.spot_chg_pct < 0 and r.regime.oi_buildup in ("Short Buildup", "Long Unwinding")
        ],
        key=lambda r: (r.regime.score, abs(r.spot_chg_pct)),
        reverse=True,
    )
    if len(bearish_pool) < 2:
        bearish_pool = sorted(
            [r for r in radars if r.spot_chg_pct < 0],
            key=lambda r: (r.regime.score, abs(r.spot_chg_pct)),
            reverse=True,
        )

    # Slots #5 & #6: strictly < 70 (Choppy or Pinning), sorted ASCENDING for lowest Regime Scores
    avoid_pool = sorted(
        [r for r in radars if r.regime.score < 70],
        key=lambda r: (r.regime.score, abs(r.key_levels.max_pain_dist_pct), abs(r.spot_chg_pct)),
    )

    chosen: list[tuple[OIRadarResponse, Literal["BULLISH", "BEARISH", "CHOPPY"]]] = []
    used_syms: set[str] = set()

    def _pick_top(
        pool: list[OIRadarResponse],
        category: Literal["BULLISH", "BEARISH", "CHOPPY"],
        limit: int = 2,
    ) -> None:
        picked = 0
        for r in pool:
            if picked >= limit:
                break
            if r.symbol in used_syms:
                continue
            chosen.append((r, category))
            used_syms.add(r.symbol)
            picked += 1

    _pick_top(bullish_pool, "BULLISH", 2)
    _pick_top(bearish_pool, "BEARISH", 2)
    _pick_top(avoid_pool, "CHOPPY", 2)

    # Guarantee 6 cards if any directional bucket was sparse
    for r in sorted(radars, key=lambda item: item.regime.score, reverse=True):
        if len(chosen) >= 6:
            break
        if r.symbol not in used_syms:
            cat: Literal["BULLISH", "BEARISH", "CHOPPY"] = (
                "BULLISH"
                if r.spot_chg_pct >= 0.5
                else ("BEARISH" if r.spot_chg_pct <= -0.5 else "CHOPPY")
            )
            chosen.append((r, cat))
            used_syms.add(r.symbol)

    setups = [
        TopSetupItem(
            symbol=r.symbol,
            exchange=r.exchange,
            category=cat,
            spot_price=r.spot_price,
            spot_chg_pct=r.spot_chg_pct,
            regime_score=r.regime.score,
            regime_label=r.regime.label,
            oi_buildup=r.regime.oi_buildup,
            put_wall=r.key_levels.put_wall.strike,
            call_wall=r.key_levels.call_wall.strike,
        )
        for r, cat in chosen
    ]

    return TopSetupsResponse(market_date=fo_date, setups=setups)


def get_indices_pulse() -> IndicesPulseResponse:
    """Return pulse summary cards for all 6 F&O indices."""
    fo_date = _get_latest_fo_date()
    if not fo_date:
        return mock_fo_radar.get_indices_pulse()

    items: list[IndexPulseItem] = []
    for sym, _ in INDEX_DEFINITIONS:
        try:
            r = get_oi_radar(sym, "nearest")
            cat: Literal["BULLISH", "BEARISH", "CHOPPY"] = (
                "BULLISH"
                if r.spot_chg_pct > 0 and r.regime.label == "TRENDING"
                else (
                    "BEARISH"
                    if r.spot_chg_pct < 0 and r.regime.label == "TRENDING"
                    else (
                        "BULLISH"
                        if r.spot_chg_pct >= 0.6 and r.regime.oi_buildup in ("Long Buildup", "Short Covering")
                        else (
                            "BEARISH"
                            if r.spot_chg_pct <= -0.6 and r.regime.oi_buildup in ("Short Buildup", "Long Unwinding")
                            else "CHOPPY"
                        )
                    )
                )
            )
            items.append(
                IndexPulseItem(
                    symbol=r.symbol,
                    exchange=r.exchange,
                    category=cat,
                    spot_price=r.spot_price,
                    spot_chg_pct=r.spot_chg_pct,
                    regime_score=r.regime.score,
                    regime_label=r.regime.label,
                    oi_buildup=r.regime.oi_buildup,
                    put_wall=r.key_levels.put_wall.strike,
                    call_wall=r.key_levels.call_wall.strike,
                )
            )
        except Exception:
            continue

    if not items:
        return mock_fo_radar.get_indices_pulse()

    return IndicesPulseResponse(market_date=fo_date, indices=items)
