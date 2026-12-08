"""Thread-safe in-memory EOD response cache and non-blocking startup warmup."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Mapping
from typing import Any, TypeVar

from app.models.fo_radar import (
    FOSymbolsResponse,
    IndicesPulseResponse,
    OIRadarResponse,
    RegimeFilterResponse,
    TopSetupsResponse,
)
from app.models.smart_money import (
    DeliverySpikesResponse,
    FIIHistoryResponse,
    FOHeatmapResponse,
    ParticipantsResponse,
    SectorRRGResponse,
    SectorStocksResponse,
)

logger = logging.getLogger(__name__)

T = TypeVar("T")

_LOCK = threading.Lock()
_CACHE: dict[str, Any] = {}
_KEY_LOCKS: dict[str, threading.Lock] = {}
_GENERATION = 0
_WARMUP_LOCK = threading.Lock()
_WARMUP_RUNNING = False


def make_cache_key(path: str, params: Mapping[str, Any] | None = None) -> str:
    """Build deterministic cache key from endpoint path and normalized query parameters."""
    clean_path = path.strip()
    if not params:
        return clean_path
    items: list[tuple[str, str]] = []
    for raw_k, raw_v in params.items():
        if raw_v is None:
            continue
        k = str(raw_k).strip()
        v = str(raw_v).strip()
        if not v:
            continue
        if k in ("symbol", "regime", "sector"):
            v = v.upper()
        elif k == "expiry":
            v = v.lower()
        items.append((k, v))
    if not items:
        return clean_path
    items.sort(key=lambda pair: pair[0])
    qs = "&".join(f"{k}={v}" for k, v in items)
    return f"{clean_path}?{qs}"


def _get_key_lock(key: str) -> threading.Lock:
    with _LOCK:
        lock = _KEY_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _KEY_LOCKS[key] = lock
        return lock


def get_or_set_eod_cache(key: str, loader: Callable[[], T]) -> T:
    """Return cached EOD payload or compute once per key unless invalidated by sync."""
    with _LOCK:
        if key in _CACHE:
            return _CACHE[key]

    key_lock = _get_key_lock(key)
    with key_lock:
        with _LOCK:
            if key in _CACHE:
                return _CACHE[key]
            gen_at_start = _GENERATION

        value = loader()
        with _LOCK:
            if _GENERATION == gen_at_start:
                _CACHE[key] = value
        return value


def clear_eod_cache() -> int:
    """Invalidate all cached EOD endpoint payloads after a successful sync."""
    global _GENERATION
    with _LOCK:
        cleared = len(_CACHE)
        _CACHE.clear()
        _GENERATION += 1
    logger.info("Cleared EOD cache (%d entries, generation=%d)", cleared, _GENERATION)
    return cleared


def invalidate_all_caches() -> dict[str, int]:
    """Invalidate EOD, Intraday pulse, and Stock Detail caches atomically after sync/reload."""
    eod_cleared = clear_eod_cache()
    from app.services.intraday import clear_intraday_cache
    from app.services.stock_detail import clear_stock_detail_cache

    clear_intraday_cache()
    stock_cleared = clear_stock_detail_cache()
    logger.info(
        "Invalidated all backend caches (eod=%d, stock_detail=%d, intraday=reset)",
        eod_cleared,
        stock_cleared,
    )
    return {
        "eod_cleared": eod_cleared,
        "stock_detail_cleared": stock_cleared,
        "intraday_cleared": 1,
    }


def get_eod_cache_stats() -> dict[str, int]:
    """Return entry count and generation for diagnostics and tests."""
    with _LOCK:
        return {"entries": len(_CACHE), "generation": _GENERATION}


def cached_participants() -> ParticipantsResponse:
    from app.services import analytics

    key = make_cache_key("/api/smart-money/participants")
    return get_or_set_eod_cache(key, analytics.get_participants_data)


def cached_fii_history(days: int = 20) -> FIIHistoryResponse:
    from app.services import analytics

    key = make_cache_key("/api/smart-money/fii-history", {"days": days})
    return get_or_set_eod_cache(key, lambda: analytics.get_fii_history_data(days=days))


def cached_fo_heatmap() -> FOHeatmapResponse:
    from app.services import analytics

    key = make_cache_key("/api/smart-money/fo-heatmap")
    return get_or_set_eod_cache(key, analytics.get_fo_heatmap_data)


def cached_delivery_spikes() -> DeliverySpikesResponse:
    from app.services import analytics

    key = make_cache_key("/api/smart-money/delivery-spikes")
    return get_or_set_eod_cache(key, analytics.get_delivery_spikes_data)


def cached_sector_rrg() -> SectorRRGResponse:
    from app.services import analytics

    key = make_cache_key("/api/smart-money/sector-rrg")
    return get_or_set_eod_cache(key, analytics.get_sector_rrg_data)


def cached_sector_stocks(sector: str) -> SectorStocksResponse:
    from app.services import analytics

    clean_sector = sector.strip().upper()
    key = make_cache_key("/api/smart-money/sector-stocks", {"sector": clean_sector})
    return get_or_set_eod_cache(key, lambda: analytics.get_sector_stocks_data(clean_sector))


def cached_fo_symbols() -> FOSymbolsResponse:
    from app.services import analytics

    key = make_cache_key("/api/fo/symbols")
    return get_or_set_eod_cache(key, analytics.get_fo_symbols)


def cached_regime_filter(regime: str = "ALL") -> RegimeFilterResponse:
    from app.services import analytics

    clean_regime = regime.strip().upper()
    key = make_cache_key("/api/fo/regime-filter", {"regime": clean_regime})
    return get_or_set_eod_cache(key, lambda: analytics.get_regime_filtered_stocks(clean_regime))


def cached_indices_pulse() -> IndicesPulseResponse:
    from app.services import analytics

    key = make_cache_key("/api/fo/indices-pulse")
    return get_or_set_eod_cache(key, analytics.get_indices_pulse)


def cached_top_setups() -> TopSetupsResponse:
    from app.services import analytics

    key = make_cache_key("/api/fo/top-setups")
    return get_or_set_eod_cache(key, analytics.get_top_setups)


def cached_oi_radar(symbol: str = "NIFTY", expiry: str = "nearest") -> OIRadarResponse:
    from app.services import analytics

    clean_sym = symbol.strip().upper()
    clean_exp = expiry.strip().lower()
    key = make_cache_key("/api/fo/oi-radar", {"symbol": clean_sym, "expiry": clean_exp})
    return get_or_set_eod_cache(key, lambda: analytics.get_oi_radar(symbol=clean_sym, expiry=clean_exp))


def warm_eod_cache() -> int:
    """Pre-populate primary EOD endpoints in memory without touching Intraday endpoints."""
    tasks: list[tuple[str, Callable[[], Any]]] = [
        ("participants", cached_participants),
        ("fii-history", lambda: cached_fii_history(days=20)),
        ("delivery-spikes", cached_delivery_spikes),
        ("sector-rrg", cached_sector_rrg),
        ("fo-symbols", cached_fo_symbols),
        ("oi-radar-nifty", lambda: cached_oi_radar("NIFTY", "nearest")),
        ("indices-pulse", cached_indices_pulse),
        ("top-setups", cached_top_setups),
        ("fo-heatmap", cached_fo_heatmap),
    ]
    warmed = 0
    for name, fn in tasks:
        try:
            fn()
            warmed += 1
        except Exception:
            logger.exception("EOD cache warmup task failed for %s", name)
    logger.info("EOD cache warmup finished (%d/%d endpoints warmed)", warmed, len(tasks))
    return warmed


def trigger_eod_cache_warmup() -> bool:
    """Launch non-blocking daemon thread to warm primary EOD caches on startup."""
    global _WARMUP_RUNNING
    with _WARMUP_LOCK:
        if _WARMUP_RUNNING:
            return False
        _WARMUP_RUNNING = True

    def _worker() -> None:
        global _WARMUP_RUNNING
        try:
            warm_eod_cache()
        finally:
            with _WARMUP_LOCK:
                _WARMUP_RUNNING = False

    thread = threading.Thread(
        target=_worker,
        name="apexflow-eod-warmup",
        daemon=True,
    )
    thread.start()
    return True
