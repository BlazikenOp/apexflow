import hashlib
from typing import Literal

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

INDICES: list[IndexSymbolItem] = [
    IndexSymbolItem(symbol="NIFTY", exchange="NSE"),
    IndexSymbolItem(symbol="SENSEX", exchange="BSE"),
    IndexSymbolItem(symbol="BANKNIFTY", exchange="NSE"),
    IndexSymbolItem(symbol="FINNIFTY", exchange="NSE"),
    IndexSymbolItem(symbol="BANKEX", exchange="BSE"),
    IndexSymbolItem(symbol="MIDCAPNIFTY", exchange="NSE"),
]

FO_STOCKS: list[str] = [
    "RELIANCE",
    "HDFCBANK",
    "ICICIBANK",
    "INFY",
    "TCS",
    "SBIN",
    "AXISBANK",
    "BHARTIARTL",
    "LT",
    "ITC",
    "KOTAKBANK",
    "BAJFINANCE",
    "M&M",
    "TATAMOTORS",
    "SUNPHARMA",
    "TRENT",
    "BEL",
    "HAL",
    "MARUTI",
    "ADANIENT",
    "DIXON",
    "PERSISTENT",
    "CDSL",
    "ETERNAL",
    "JIOFIN",
    "ANGELONE",
    "BSE",
    "COFORGE",
    "DLF",
    "INDIGO",
    "TITAN",
    "WIPRO",
    "HINDALCO",
    "TATASTEEL",
    "VEDL",
    "ONGC",
    "NTPC",
    "POWERGRID",
    "COALINDIA",
    "BAJAJ-AUTO",
    "ULTRACEMCO",
    "ASIANPAINT",
]

# (spot_price, spot_chg_pct, strike_step, base_oi_scale, exchange)
_SYMBOL_SPECS: dict[str, tuple[float, float, float, int, Literal["NSE", "BSE"]]] = {
    "NIFTY": (25672.40, 0.74, 50.0, 1_450_000, "NSE"),
    "SENSEX": (84248.10, 0.68, 100.0, 920_000, "BSE"),
    "BANKNIFTY": (54184.30, 1.18, 100.0, 880_000, "NSE"),
    "FINNIFTY": (25062.80, 0.56, 50.0, 410_000, "NSE"),
    "BANKEX": (61412.60, 0.94, 100.0, 320_000, "BSE"),
    "MIDCAPNIFTY": (13242.15, -0.32, 25.0, 360_000, "NSE"),
    "RELIANCE": (1298.40, -0.52, 20.0, 420_000, "NSE"),
    "HDFCBANK": (1782.15, 0.88, 20.0, 390_000, "NSE"),
    "ICICIBANK": (1318.60, 1.45, 20.0, 340_000, "NSE"),
    "INFY": (1912.40, 1.64, 20.0, 290_000, "NSE"),
    "TCS": (4286.50, 0.42, 50.0, 210_000, "NSE"),
    "SBIN": (842.75, 1.28, 10.0, 480_000, "NSE"),
    "AXISBANK": (1168.30, -0.45, 20.0, 270_000, "NSE"),
    "BHARTIARTL": (1624.80, 0.91, 20.0, 250_000, "NSE"),
    "LT": (3694.50, 0.52, 50.0, 195_000, "NSE"),
    "ITC": (476.85, 0.24, 5.0, 510_000, "NSE"),
    "KOTAKBANK": (1764.20, -0.18, 20.0, 230_000, "NSE"),
    "BAJFINANCE": (6712.00, -1.48, 100.0, 180_000, "NSE"),
    "M&M": (3042.80, 2.31, 50.0, 220_000, "NSE"),
    "TATAMOTORS": (786.25, -2.15, 10.0, 460_000, "NSE"),
    "SUNPHARMA": (1846.30, 1.92, 20.0, 175_000, "NSE"),
    "TRENT": (6842.50, 3.84, 100.0, 140_000, "NSE"),
    "BEL": (312.40, 2.95, 5.0, 540_000, "NSE"),
    "HAL": (4512.75, 2.18, 50.0, 165_000, "NSE"),
    "MARUTI": (11240.00, -0.62, 100.0, 130_000, "NSE"),
    "ADANIENT": (2468.90, -1.14, 50.0, 260_000, "NSE"),
    "DIXON": (15840.25, 3.42, 200.0, 125_000, "NSE"),
    "PERSISTENT": (5918.00, 4.12, 100.0, 135_000, "NSE"),
    "CDSL": (1724.90, 4.76, 20.0, 215_000, "NSE"),
    "ETERNAL": (284.60, 2.45, 5.0, 620_000, "NSE"),
    "JIOFIN": (338.15, 1.12, 5.0, 490_000, "NSE"),
    "ANGELONE": (2948.40, 2.68, 50.0, 160_000, "NSE"),
    "BSE": (4812.30, 3.15, 50.0, 185_000, "NSE"),
    "COFORGE": (8420.50, 1.84, 100.0, 120_000, "NSE"),
    "DLF": (846.90, -0.86, 10.0, 310_000, "NSE"),
    "INDIGO": (4418.20, 0.72, 50.0, 155_000, "NSE"),
    "TITAN": (3392.40, -0.34, 50.0, 170_000, "NSE"),
    "WIPRO": (584.75, 1.08, 10.0, 380_000, "NSE"),
    "HINDALCO": (668.40, -1.25, 10.0, 340_000, "NSE"),
    "TATASTEEL": (148.90, -1.62, 2.5, 890_000, "NSE"),
    "VEDL": (462.30, 0.96, 5.0, 450_000, "NSE"),
    "ONGC": (258.45, -0.78, 5.0, 520_000, "NSE"),
    "NTPC": (368.20, 0.64, 5.0, 480_000, "NSE"),
    "POWERGRID": (326.80, 0.41, 5.0, 410_000, "NSE"),
    "COALINDIA": (418.50, -0.29, 5.0, 360_000, "NSE"),
    "BAJAJ-AUTO": (9184.60, -1.36, 100.0, 145_000, "NSE"),
    "ULTRACEMCO": (11420.00, 0.58, 100.0, 115_000, "NSE"),
    "ASIANPAINT": (2486.30, -1.84, 50.0, 210_000, "NSE"),
}

_EXPIRY_DATES: dict[str, dict[Literal["nearest", "next"], str]] = {
    "NIFTY": {"nearest": "2026-12-08", "next": "2026-12-15"},
    "SENSEX": {"nearest": "2026-12-03", "next": "2026-12-10"},
    "BANKEX": {"nearest": "2026-12-31", "next": "2027-01-28"},
}
_DEFAULT_MONTHLY_TUESDAY: dict[Literal["nearest", "next"], str] = {
    "nearest": "2026-12-29",
    "next": "2027-01-26",
}


def _derive_regime_label(score: int) -> Literal["TRENDING", "CHOPPY", "PINNING"]:
    if score >= 70:
        return "TRENDING"
    if score >= 35:
        return "CHOPPY"
    return "PINNING"


def compute_symbol_regime(
    symbol: str, expiry_date: str | None = None
) -> tuple[RegimeInfo, float]:
    radar = get_oi_radar(symbol, expiry_date or "nearest")
    return radar.regime, radar.spot_chg_pct


def get_fo_symbols() -> FOSymbolsResponse:
    """Return grouped index and 40+ stock F&O symbols with regime tags."""
    regimes: list[StockRegimeItem] = []
    for sym in FO_STOCKS:
        reg, chg = compute_symbol_regime(sym)
        regimes.append(
            StockRegimeItem(
                symbol=sym,
                regime_label=reg.label,
                regime_score=reg.score,
                spot_chg_pct=chg,
            )
        )
    return FOSymbolsResponse(indices=INDICES, stocks=FO_STOCKS, stock_regimes=regimes)


def get_regime_filtered_stocks(regime: str) -> RegimeFilterResponse:
    """Return F&O stocks filtered by regime in mock mode."""
    all_regimes = get_fo_symbols().stock_regimes
    upper = regime.strip().upper()
    filtered = (
        all_regimes
        if upper in ("ALL", "")
        else [r for r in all_regimes if r.regime_label == upper]
    )
    filtered.sort(key=lambda r: r.regime_score, reverse=True)
    return RegimeFilterResponse(
        market_date="2026-12-01",
        regime=upper or "ALL",
        total_count=len(filtered),
        stocks=filtered,
    )


def is_valid_symbol(symbol: str) -> bool:
    """Allow all seeded symbols and any valid alphanumeric NSE F&O ticker."""
    sym = symbol.strip().upper()
    if sym in _SYMBOL_SPECS:
        return True
    return 2 <= len(sym) <= 16 and all(c.isalnum() or c in "-&" for c in sym)


def _resolve_symbol_spec(
    sym: str,
) -> tuple[float, float, float, int, Literal["NSE", "BSE"]]:
    if sym in _SYMBOL_SPECS:
        return _SYMBOL_SPECS[sym]
    # Deterministic realistic spec for any additional NSE F&O ticker
    digest = hashlib.sha256(sym.encode()).digest()
    spot_price = round(350.0 + (int.from_bytes(digest[0:2], "big") % 4500), 2)
    spot_chg_pct = round(((digest[2] / 255.0) - 0.45) * 4.2, 2)
    step = 50.0 if spot_price >= 2500 else (20.0 if spot_price >= 1000 else 10.0)
    base_scale = 180_000 + (int.from_bytes(digest[3:5], "big") % 280_000)
    return (spot_price, spot_chg_pct, step, base_scale, "NSE")


def _deterministic_jitter(seed_key: str, idx: int) -> float:
    digest = hashlib.sha256(f"{seed_key}:{idx}".encode()).digest()
    return 0.82 + (digest[0] / 255.0) * 0.36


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


def _pcr_meaning(pcr: float) -> str:
    if pcr > 1.50:
        return "Overbought (Very Bullish)"
    if pcr >= 1.20:
        return "Bullish (Strong Put Support)"
    if pcr >= 0.85:
        return "Neutral (Balanced)"
    if pcr >= 0.60:
        return "Bearish (Call-Heavy Resistance)"
    return "Oversold (Heavy Call Writing)"


def get_oi_radar(symbol: str, expiry: str) -> OIRadarResponse:
    """Return realistic option chain OI walls, key levels, and regime score."""
    sym = symbol.strip().upper()
    spot_price, spot_chg_pct, step, base_scale, exchange = _resolve_symbol_spec(sym)

    atm_strike = round(spot_price / step) * step
    exp_pair = _EXPIRY_DATES.get(sym, _DEFAULT_MONTHLY_TUESDAY)
    expiry_scale = 1.0 if expiry in ("nearest", exp_pair["nearest"]) else 0.58
    expiry_date = exp_pair["next"] if expiry in ("next", exp_pair["next"]) else exp_pair["nearest"]
    available_expiries = [
        ExpiryOption(date=exp_pair["nearest"], label=exp_pair["nearest"], type="Weekly" if sym in ("NIFTY", "SENSEX") else "Monthly"),
        ExpiryOption(date=exp_pair["next"], label=exp_pair["next"], type="Weekly" if sym in ("NIFTY", "SENSEX") else "Monthly"),
    ]

    if spot_chg_pct >= 0.8:
        put_wall_offset = -2
        call_wall_offset = 4
        max_pain_offset = 1
    elif spot_chg_pct <= -0.8:
        put_wall_offset = -4
        call_wall_offset = 2
        max_pain_offset = -1
    else:
        put_wall_offset = -3
        call_wall_offset = 3
        max_pain_offset = 0

    raw_rows: list[dict[str, float | int | bool | str]] = []
    total_call_oi = 0
    total_put_oi = 0
    total_call_chg = 0
    total_put_chg = 0

    for offset in range(-10, 11):
        strike = round(atm_strike + offset * step, 2)
        dist = abs(offset)
        jitter_c = _deterministic_jitter(f"{sym}:{expiry}:c", offset)
        jitter_p = _deterministic_jitter(f"{sym}:{expiry}:p", offset)

        call_envelope = max(0.14, 1.0 - abs(offset - 2.5) * 0.10)
        put_envelope = max(0.14, 1.0 - abs(offset + 2.5) * 0.10)

        call_boost = 1.75 if offset == call_wall_offset else (1.28 if offset == 0 else 1.0)
        put_boost = 1.78 if offset == put_wall_offset else (1.25 if offset == 0 else 1.0)

        if step >= 50 and strike % (step * 5) == 0:
            call_boost *= 1.15
            put_boost *= 1.15

        call_oi = int(base_scale * expiry_scale * call_envelope * call_boost * jitter_c)
        put_oi = int(base_scale * expiry_scale * put_envelope * put_boost * jitter_p)

        chg_factor = 0.08 + (0.06 if dist <= 4 else 0.02)
        if spot_chg_pct >= 0.5:
            put_oi_chg = int(put_oi * chg_factor * (1.2 if offset <= 0 else 0.5))
            call_oi_chg = int(
                call_oi * chg_factor * (-0.45 if offset <= 0 else 0.65)
            )
        elif spot_chg_pct <= -0.5:
            call_oi_chg = int(call_oi * chg_factor * (1.25 if offset >= 0 else 0.4))
            put_oi_chg = int(
                put_oi * chg_factor * (-0.5 if offset >= 0 else 0.5)
            )
        else:
            call_oi_chg = int(call_oi * chg_factor * 0.75)
            put_oi_chg = int(put_oi * chg_factor * 0.78)

        total_call_oi += call_oi
        total_put_oi += put_oi
        total_call_chg += call_oi_chg
        total_put_chg += put_oi_chg

        raw_rows.append(
            {
                "strike": strike,
                "call_oi": call_oi,
                "put_oi": put_oi,
                "call_oi_chg": call_oi_chg,
                "put_oi_chg": put_oi_chg,
                "buildup": _classify_option_activity(put_oi_chg, call_oi_chg),
                "is_atm": offset == 0,
            }
        )

    call_wall_row = max(raw_rows, key=lambda r: int(r["call_oi"]))
    put_wall_row = max(raw_rows, key=lambda r: int(r["put_oi"]))
    max_pain_strike = round(atm_strike + max_pain_offset * step, 2)

    strikes = [
        StrikeOIItem(
            strike=float(r["strike"]),
            call_oi=int(r["call_oi"]),
            put_oi=int(r["put_oi"]),
            call_oi_chg=int(r["call_oi_chg"]),
            put_oi_chg=int(r["put_oi_chg"]),
            buildup=r["buildup"],  # type: ignore[arg-type]
            is_atm=bool(r["is_atm"]),
            is_call_wall=float(r["strike"]) == float(call_wall_row["strike"]),
            is_put_wall=float(r["strike"]) == float(put_wall_row["strike"]),
            is_max_pain=float(r["strike"]) == max_pain_strike,
        )
        for r in raw_rows
    ]

    pcr_oi = round(total_put_oi / max(total_call_oi, 1), 2)
    pcr_chg_oi = round(total_put_chg / max(abs(total_call_chg), 1), 2)

    call_wall_strike = float(call_wall_row["strike"])
    put_wall_strike = float(put_wall_row["strike"])
    call_dist_pct = round(((call_wall_strike - spot_price) / spot_price) * 100, 2)
    put_dist_pct = round(((put_wall_strike - spot_price) / spot_price) * 100, 2)
    max_pain_dist_pct = round(((max_pain_strike - spot_price) / spot_price) * 100, 2)

    abs_chg = abs(spot_chg_pct)
    if abs_chg >= 1.1:
        regime_score = min(92, int(70 + abs_chg * 8))
        oi_buildup: Literal[
            "Long Buildup", "Short Buildup", "Short Covering", "Long Unwinding"
        ] = "Long Buildup" if spot_chg_pct > 0 else "Short Buildup"
        trend_val = f"Strong ({spot_chg_pct:+.2f}%)"
        trend_bias: Literal["bullish", "bearish", "neutral"] = (
            "bullish" if spot_chg_pct > 0 else "bearish"
        )
    elif abs_chg <= 0.45:
        regime_score = max(14, min(34, int(34 - (0.45 - abs_chg) * 32)))
        oi_buildup = "Short Covering" if spot_chg_pct >= 0 else "Long Unwinding"
        trend_val = f"Compressed ({spot_chg_pct:+.2f}%)"
        trend_bias = "neutral"
    else:
        regime_score = max(35, min(69, int(40 + abs_chg * 22)))
        oi_buildup = "Long Buildup" if spot_chg_pct > 0 else "Short Buildup"
        trend_val = f"Moderate ({spot_chg_pct:+.2f}%)"
        trend_bias = "bullish" if spot_chg_pct > 0 else "bearish"
    regime_label = _derive_regime_label(regime_score)

    oi_align_bias: Literal["bullish", "bearish", "neutral"] = (
        "bullish" if pcr_oi >= 1.05 else ("bearish" if pcr_oi <= 0.85 else "neutral")
    )
    oi_align_val = (
        "Put-heavy support"
        if oi_align_bias == "bullish"
        else ("Call-heavy cap" if oi_align_bias == "bearish" else "Balanced walls")
    )

    factors = [
        RegimeFactor(label="Trend Strength", value=trend_val, bias=trend_bias),
        RegimeFactor(label="Options OI Alignment", value=oi_align_val, bias=oi_align_bias),
        RegimeFactor(
            label="Dist. vs Max Pain",
            value=f"{-max_pain_dist_pct:+.2f}%",
            bias="neutral" if abs(max_pain_dist_pct) < 0.4 else trend_bias,
        ),
    ]

    mock_iv = round(14.42 + (abs_chg * 1.83), 2)
    if sym in ("NIFTY", "SENSEX", "BANKNIFTY", "FINNIFTY", "BANKEX", "MIDCAPNIFTY"):
        mock_hv = round(max(9.5, mock_iv - 1.44), 2)
        mock_pctl = round(min(92.0, max(12.0, 28.0 + abs_chg * 22.0)), 1)
    else:
        mock_iv = round(mock_iv + 8.54, 2)
        mock_hv = round(max(14.0, mock_iv - 2.13), 2)
        mock_pctl = round(min(94.0, max(14.0, 32.0 + abs_chg * 18.0)), 1)

    iv_status = (
        "High (Expensive)"
        if mock_pctl >= 80.0
        else ("Low (Cheap)" if mock_pctl <= 20.0 else "Moderate")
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
        expiry_date=expiry_date,
        available_expiries=available_expiries,
        spot_price=spot_clean,
        spot_chg_pct=spot_chg_pct,
        atm_strike=atm_strike,
        strike_step=step,
        atm_iv=mock_iv,
        hv_20=mock_hv,
        iv_percentile=mock_pctl,
        iv_history_days=252,
        iv_status=iv_status,
        key_levels=KeyLevels(
            call_wall=StrikeWallLevel(
                strike=call_wall_strike,
                oi=int(call_wall_row["call_oi"]),
                oi_chg=int(call_wall_row["call_oi_chg"]),
                dist_pct=call_dist_pct,
            ),
            put_wall=StrikeWallLevel(
                strike=put_wall_strike,
                oi=int(put_wall_row["put_oi"]),
                oi_chg=int(put_wall_row["put_oi_chg"]),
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
            pcr_meaning=_pcr_meaning(pcr_oi),
            pcr_chg_meaning=_pcr_meaning(pcr_chg_oi),
            total_call_oi=total_call_oi,
            total_put_oi=total_put_oi,
            total_call_oi_chg=total_call_chg,
            total_put_oi_chg=total_put_chg,
        ),
        regime=RegimeInfo(
            score=regime_score,
            label=regime_label,
            oi_buildup=oi_buildup,
            factors=factors,
        ),
        strikes=strikes,
    )


def get_top_setups() -> TopSetupsResponse:
    """Return top 6 ranked F&O setups (2 Bullish, 2 Bearish, 2 lowest-score Choppy/Pinning) for the strip."""
    picks: list[tuple[str, Literal["BULLISH", "BEARISH", "CHOPPY"]]] = [
        ("CDSL", "BULLISH"),
        ("TRENT", "BULLISH"),
        ("TATAMOTORS", "BEARISH"),
        ("ASIANPAINT", "BEARISH"),
        ("KOTAKBANK", "CHOPPY"),
        ("ITC", "CHOPPY"),
    ]
    setups: list[TopSetupItem] = []
    for sym, category in picks:
        radar = get_oi_radar(sym, "nearest")
        setups.append(
            TopSetupItem(
                symbol=radar.symbol,
                exchange=radar.exchange,
                category=category,
                spot_price=radar.spot_price,
                spot_chg_pct=radar.spot_chg_pct,
                regime_score=radar.regime.score,
                regime_label=radar.regime.label,
                oi_buildup=radar.regime.oi_buildup,
                put_wall=radar.key_levels.put_wall.strike,
                call_wall=radar.key_levels.call_wall.strike,
            )
        )
    return TopSetupsResponse(market_date="2026-12-01", setups=setups)


def get_indices_pulse() -> IndicesPulseResponse:
    """Return pulse summary for all 6 F&O indices."""
    items: list[IndexPulseItem] = []
    for idx in INDICES:
        radar = get_oi_radar(idx.symbol, "nearest")
        cat: Literal["BULLISH", "BEARISH", "CHOPPY"] = (
            "BULLISH"
            if radar.spot_chg_pct >= 0.4 and radar.regime.label == "TRENDING"
            else (
                "BEARISH"
                if radar.spot_chg_pct <= -0.4 and radar.regime.label == "TRENDING"
                else (
                    "BULLISH"
                    if radar.spot_chg_pct >= 0.8
                    else ("BEARISH" if radar.spot_chg_pct <= -0.8 else "CHOPPY")
                )
            )
        )
        items.append(
            IndexPulseItem(
                symbol=radar.symbol,
                exchange=radar.exchange,
                category=cat,
                spot_price=radar.spot_price,
                spot_chg_pct=radar.spot_chg_pct,
                regime_score=radar.regime.score,
                regime_label=radar.regime.label,
                oi_buildup=radar.regime.oi_buildup,
                put_wall=radar.key_levels.put_wall.strike,
                call_wall=radar.key_levels.call_wall.strike,
            )
        )
    return IndicesPulseResponse(market_date="2026-12-01", indices=items)
