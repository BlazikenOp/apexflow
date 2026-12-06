from app.models.smart_money import (
    DeliverySpikeItem,
    DeliverySpikesResponse,
    FIIHistoryPoint,
    FIIHistoryResponse,
    FOHeatmapResponse,
    FOHeatmapSummary,
    FOMarketBreadth,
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

MARKET_DATE = "2026-12-01"

RRG_DATES = [
    "2026-11-18",
    "2026-11-19",
    "2026-11-20",
    "2026-11-21",
    "2026-11-24",
    "2026-11-25",
    "2026-11-26",
    "2026-11-27",
    "2026-11-28",
    "2026-12-01",
]


def get_participants_data() -> ParticipantsResponse:
    """Return realistic EOD NSE participant derivatives positioning."""
    return ParticipantsResponse(
        market_date=MARKET_DATE,
        breadth=FOMarketBreadth(
            advancers=128,
            decliners=54,
            unchanged=0,
            total=182,
        ),
        participants=[
            ParticipantPosition(
                participant="FII / FPI",
                role="Foreign Institutional",
                index_fut_net=42180,
                index_fut_delta=6240,
                stock_fut_net=184620,
                stock_fut_delta=11350,
                opt_net_bias="Bullish",
                index_call_net=94200,
                index_put_net=-38400,
                cash_net_cr=2140.0,
                sentiment_tag="Bullish",
            ),
            ParticipantPosition(
                participant="DII",
                role="Domestic Institutional",
                index_fut_net=-14820,
                index_fut_delta=1940,
                stock_fut_net=-62450,
                stock_fut_delta=-3120,
                opt_net_bias="Hedged",
                index_call_net=-18500,
                index_put_net=64120,
                cash_net_cr=1685.0,
                sentiment_tag="Covering",
            ),
            ParticipantPosition(
                participant="PRO",
                role="Proprietary Desks",
                index_fut_net=8640,
                index_fut_delta=-2410,
                stock_fut_net=34190,
                stock_fut_delta=4820,
                opt_net_bias="Neutral",
                index_call_net=-41200,
                index_put_net=-36900,
                cash_net_cr=None,
                sentiment_tag="Mixed",
            ),
            ParticipantPosition(
                participant="CLIENT",
                role="Retail & HNI",
                index_fut_net=-36000,
                index_fut_delta=-5770,
                stock_fut_net=-156360,
                stock_fut_delta=-13050,
                opt_net_bias="Bearish",
                index_call_net=-34500,
                index_put_net=11180,
                cash_net_cr=None,
                sentiment_tag="Bearish",
            ),
        ],
    )


def get_delivery_spikes_data() -> DeliverySpikesResponse:
    """Return 15 realistic NSE F&O / Cash stocks with delivery spikes."""
    items = [
        DeliverySpikeItem(
            symbol="TRENT",
            sector="Retail",
            ltp=6842.50,
            chg_pct=3.84,
            delivery_pct=78.4,
            vol_ratio=4.2,
            smart_money_score=94,
            signal="Breakout",
        ),
        DeliverySpikeItem(
            symbol="BEL",
            sector="Defence",
            ltp=312.40,
            chg_pct=2.95,
            delivery_pct=74.6,
            vol_ratio=3.7,
            smart_money_score=91,
            signal="Accumulation",
        ),
        DeliverySpikeItem(
            symbol="PERSISTENT",
            sector="IT",
            ltp=5918.00,
            chg_pct=4.12,
            delivery_pct=76.2,
            vol_ratio=4.6,
            smart_money_score=93,
            signal="Breakout",
        ),
        DeliverySpikeItem(
            symbol="HAL",
            sector="Defence",
            ltp=4512.75,
            chg_pct=2.18,
            delivery_pct=71.8,
            vol_ratio=3.1,
            smart_money_score=87,
            signal="Accumulation",
        ),
        DeliverySpikeItem(
            symbol="DIXON",
            sector="Electronics",
            ltp=15840.25,
            chg_pct=3.42,
            delivery_pct=68.9,
            vol_ratio=3.9,
            smart_money_score=89,
            signal="Breakout",
        ),
        DeliverySpikeItem(
            symbol="ICICIBANK",
            sector="Banking",
            ltp=1318.60,
            chg_pct=1.45,
            delivery_pct=79.5,
            vol_ratio=2.8,
            smart_money_score=86,
            signal="Accumulation",
        ),
        DeliverySpikeItem(
            symbol="SUNPHARMA",
            sector="Pharma",
            ltp=1846.30,
            chg_pct=1.92,
            delivery_pct=75.1,
            vol_ratio=2.6,
            smart_money_score=83,
            signal="Accumulation",
        ),
        DeliverySpikeItem(
            symbol="CDSL",
            sector="Capital Markets",
            ltp=1724.90,
            chg_pct=4.76,
            delivery_pct=64.3,
            vol_ratio=4.8,
            smart_money_score=90,
            signal="Breakout",
        ),
        DeliverySpikeItem(
            symbol="HDFCBANK",
            sector="Banking",
            ltp=1782.15,
            chg_pct=0.88,
            delivery_pct=81.6,
            vol_ratio=2.3,
            smart_money_score=82,
            signal="Accumulation",
        ),
        DeliverySpikeItem(
            symbol="INFY",
            sector="IT",
            ltp=1912.40,
            chg_pct=1.64,
            delivery_pct=73.4,
            vol_ratio=2.5,
            smart_money_score=80,
            signal="Accumulation",
        ),
        DeliverySpikeItem(
            symbol="M&M",
            sector="Auto",
            ltp=3042.80,
            chg_pct=2.31,
            delivery_pct=66.8,
            vol_ratio=2.9,
            smart_money_score=78,
            signal="Breakout",
        ),
        DeliverySpikeItem(
            symbol="LT",
            sector="Infra",
            ltp=3694.50,
            chg_pct=0.52,
            delivery_pct=69.2,
            vol_ratio=2.1,
            smart_money_score=74,
            signal="Accumulation",
        ),
        DeliverySpikeItem(
            symbol="RELIANCE",
            sector="Energy",
            ltp=1298.40,
            chg_pct=-0.94,
            delivery_pct=62.5,
            vol_ratio=2.4,
            smart_money_score=44,
            selling_score=74,
            signal="Distribution",
        ),
        DeliverySpikeItem(
            symbol="BAJFINANCE",
            sector="NBFC",
            ltp=6712.00,
            chg_pct=-1.48,
            delivery_pct=58.7,
            vol_ratio=2.7,
            smart_money_score=64,
            selling_score=81,
            is_spike=True,
            signal="Distribution",
        ),
        DeliverySpikeItem(
            symbol="TATAMOTORS",
            sector="Auto",
            ltp=786.25,
            chg_pct=-2.15,
            delivery_pct=56.4,
            vol_ratio=3.2,
            smart_money_score=68,
            selling_score=88,
            is_spike=True,
            signal="Distribution",
        ),
    ]
    for item in items:
        item.is_spike = item.signal != "Neutral"
    return DeliverySpikesResponse(market_date=MARKET_DATE, items=items)


def _build_tail(coords: list[tuple[float, float]]) -> list[RRGPoint]:
    return [
        RRGPoint(date=date, rs_ratio=rs_ratio, rs_momentum=rs_momentum)
        for date, (rs_ratio, rs_momentum) in zip(RRG_DATES, coords, strict=True)
    ]


def get_sector_rrg_data() -> SectorRRGResponse:
    """Return 8 Nifty sectoral indices vs NIFTY 50 with 10-period RRG tails."""
    raw_sectors: list[tuple[str, str, list[tuple[float, float]]]] = [
        (
            "NIFTY IT",
            "Leading",
            [
                (100.4, 100.9),
                (100.8, 101.3),
                (101.2, 101.7),
                (101.7, 102.0),
                (102.1, 102.2),
                (102.6, 102.4),
                (103.0, 102.3),
                (103.4, 102.1),
                (103.8, 102.0),
                (104.2, 101.9),
            ],
        ),
        (
            "NIFTY BANK",
            "Leading",
            [
                (99.6, 100.4),
                (99.9, 100.7),
                (100.2, 101.0),
                (100.5, 101.2),
                (100.9, 101.3),
                (101.2, 101.4),
                (101.5, 101.3),
                (101.8, 101.2),
                (102.0, 101.1),
                (102.3, 101.0),
            ],
        ),
        (
            "NIFTY PHARMA",
            "Weakening",
            [
                (102.9, 101.1),
                (103.0, 100.7),
                (103.0, 100.3),
                (102.9, 99.9),
                (102.7, 99.6),
                (102.5, 99.3),
                (102.2, 99.1),
                (101.9, 98.9),
                (101.6, 98.8),
                (101.4, 98.7),
            ],
        ),
        (
            "NIFTY REALTY",
            "Improving",
            [
                (97.2, 98.8),
                (97.4, 99.2),
                (97.7, 99.6),
                (98.0, 100.1),
                (98.3, 100.5),
                (98.6, 100.9),
                (98.9, 101.2),
                (99.2, 101.4),
                (99.5, 101.6),
                (99.8, 101.8),
            ],
        ),
        (
            "NIFTY METAL",
            "Improving",
            [
                (96.4, 98.1),
                (96.6, 98.5),
                (96.8, 99.0),
                (97.1, 99.4),
                (97.3, 99.8),
                (97.6, 100.2),
                (97.9, 100.5),
                (98.2, 100.7),
                (98.4, 100.9),
                (98.7, 101.1),
            ],
        ),
        (
            "NIFTY AUTO",
            "Weakening",
            [
                (102.1, 100.8),
                (102.2, 100.4),
                (102.1, 100.0),
                (101.9, 99.7),
                (101.7, 99.4),
                (101.5, 99.1),
                (101.2, 98.9),
                (100.9, 98.6),
                (100.6, 98.4),
                (100.4, 98.2),
            ],
        ),
        (
            "NIFTY ENERGY",
            "Lagging",
            [
                (99.2, 99.3),
                (98.9, 99.0),
                (98.6, 98.7),
                (98.4, 98.5),
                (98.1, 98.3),
                (97.9, 98.1),
                (97.7, 98.0),
                (97.5, 97.9),
                (97.3, 97.8),
                (97.1, 97.7),
            ],
        ),
        (
            "NIFTY FMCG",
            "Lagging",
            [
                (98.5, 99.6),
                (98.2, 99.3),
                (97.9, 99.0),
                (97.6, 98.8),
                (97.3, 98.6),
                (97.0, 98.5),
                (96.8, 98.4),
                (96.6, 98.3),
                (96.4, 98.2),
                (96.2, 98.2),
            ],
        ),
    ]

    mock_n50_weights = {
        "NIFTY BANK": 32.8,
        "NIFTY IT": 13.7,
        "NIFTY PHARMA": 4.2,
        "NIFTY AUTO": 7.4,
        "NIFTY METAL": 4.0,
        "NIFTY FMCG": 7.6,
        "NIFTY ENERGY": 13.1,
        "NIFTY REALTY": 0.0,
    }

    sectors = [
        SectorRRGItem(
            sector=sector,
            quadrant=quadrant,  # type: ignore[arg-type]
            rs_ratio=coords[-1][0],
            rs_momentum=coords[-1][1],
            nifty_weight_pct=mock_n50_weights.get(sector, 0.0),
            tail=_build_tail(coords),
        )
        for sector, quadrant, coords in raw_sectors
    ]

    return SectorRRGResponse(
        market_date=MARKET_DATE,
        benchmark="NIFTY 50",
        nifty_coverage_pct=round(sum(mock_n50_weights.values()), 2),
        weights_basis="indicative",
        sectors=sectors,
    )


def get_sector_stocks_data(sector: str) -> SectorStocksResponse:
    """Return mock constituent stocks for a sector when SQLite is empty."""
    return SectorStocksResponse(
        market_date=MARKET_DATE,
        sector=sector,
        stocks=[
            SectorStockItem(
                symbol="INFY",
                ltp=1912.40,
                chg_pct=1.18,
                delivery_pct=71.2,
                vol_ratio=1.9,
                sector_weight_pct=27.7,
                nifty_weight_pct=6.1,
            ),
            SectorStockItem(
                symbol="TCS",
                ltp=4286.50,
                chg_pct=0.42,
                delivery_pct=68.4,
                vol_ratio=1.6,
                sector_weight_pct=23.8,
                nifty_weight_pct=3.8,
            ),
        ],
    )


def get_fii_history_data(days: int = 20) -> FIIHistoryResponse:
    """Return deterministic 20-day mock FII Index Futures vs Nifty 50 history."""
    sample_dates = [
        "2026-11-04", "2026-11-05", "2026-11-06", "2026-11-07", "2026-11-10",
        "2026-11-11", "2026-11-12", "2026-11-13", "2026-11-14", "2026-11-17",
        "2026-11-18", "2026-11-19", "2026-11-20", "2026-11-21", "2026-11-24",
        "2026-11-25", "2026-11-26", "2026-11-27", "2026-11-28", "2026-12-01",
    ][-days:]
    fii_nets = [
        -68400, -61200, -54800, -49100, -41500,
        -33900, -24200, -18400, -11200, -4600,
        3200, 9800, 14500, 19200, 23800,
        28400, 31900, 35940, 38800, 42180,
    ][-len(sample_dates):]
    nifty_closes = [
        24810.4, 24895.2, 24940.8, 25012.5, 25088.1,
        25164.0, 25210.5, 25295.3, 25342.8, 25410.0,
        25465.2, 25498.6, 25532.1, 25558.4, 25589.0,
        25612.5, 25635.8, 25648.9, 25659.1, 25672.4,
    ][-len(sample_dates):]

    points: list[FIIHistoryPoint] = []
    for idx, dt in enumerate(sample_dates):
        fii_net = fii_nets[idx]
        fii_chg = fii_net - fii_nets[idx - 1] if idx > 0 else 0
        client_net = int(-fii_net * 0.85)
        prev_client = int(-fii_nets[idx - 1] * 0.85) if idx > 0 else client_net
        client_chg = client_net - prev_client if idx > 0 else 0
        nifty_c = nifty_closes[idx]
        prev_n = nifty_closes[idx - 1] if idx > 0 else nifty_c
        n_chg = round(((nifty_c - prev_n) / prev_n) * 100.0, 2) if idx > 0 else 0.0
        points.append(
            FIIHistoryPoint(
                date=dt,
                fii_idx_fut_net=fii_net,
                fii_idx_fut_chg=fii_chg,
                client_idx_fut_net=client_net,
                client_idx_fut_chg=client_chg,
                nifty_close=nifty_c,
                nifty_chg_pct=n_chg,
            )
        )
    return FIIHistoryResponse(market_date=MARKET_DATE, days=len(points), points=points)


def get_fo_heatmap_data() -> FOHeatmapResponse:
    """Return mock F&O market heatmap items when SQLite is empty."""
    mock_rows = [
        ("HDFCBANK", "Banking", 1782.15, 0.88, 3420.5, 2.4, "Long Buildup", 81.6, "CHOPPY", 19.45, 0.62, 42.8),
        ("ICICIBANK", "Banking", 1318.60, 1.45, 2890.2, 4.1, "Long Buildup", 79.5, "TRENDING", 21.10, 0.85, 55.2),
        ("SBIN", "Banking", 842.75, 1.28, 2110.4, 3.2, "Long Buildup", 64.2, "TRENDING", 26.80, -0.45, 34.1),
        ("TCS", "IT", 4286.50, 0.42, 1850.0, -1.5, "Neutral", 68.4, "PINNING", 29.51, 1.15, 79.4),
        ("INFY", "IT", 1912.40, 1.64, 2410.8, 3.8, "Long Buildup", 71.2, "TRENDING", 24.30, -0.90, 18.6),
        ("RELIANCE", "Energy & Oil", 1298.40, -0.52, 3150.6, 2.1, "Short Buildup", 58.9, "CHOPPY", 22.15, 0.40, 48.0),
        ("TATAMOTORS", "Auto", 786.25, -2.15, 1980.3, 5.4, "Short Buildup", 41.2, "TRENDING", 34.60, 2.10, 86.5),
        ("TRENT", "Consumer & Retail", 6842.50, 3.84, 1640.0, 6.2, "Long Buildup", 78.4, "TRENDING", 37.20, 1.45, 62.3),
        ("BEL", "Capital Goods", 312.40, 2.95, 1420.1, 4.8, "Long Buildup", 74.6, "TRENDING", 41.15, -1.20, 19.2),
        ("SUNPHARMA", "Pharma", 1846.30, 1.92, 1180.4, -2.1, "Short Covering", 75.1, "TRENDING", 23.40, -0.75, 14.8),
        ("TATASTEEL", "Metals", 148.90, -1.62, 1290.7, -3.4, "Long Unwinding", 46.5, "CHOPPY", 31.85, 1.30, 82.1),
        ("BHARTIARTL", "Telecom & Tech", 1624.80, 0.91, 1740.2, 1.8, "Neutral", 66.1, "CHOPPY", 25.10, 0.15, 51.4),
    ]
    items = [
        HeatmapStockItem(
            symbol=sym,
            sector=sec,
            ltp=ltp,
            chg_pct=chg,
            turnover_cr=turn,
            futures_oi_chg_pct=oichg,
            futures_buildup=b,  # type: ignore[arg-type]
            delivery_pct=deliv,
            regime_label=reg,  # type: ignore[arg-type]
            atm_iv=iv,
            atm_iv_chg=iv_chg,
            iv_percentile=iv_pctl,
        )
        for sym, sec, ltp, chg, turn, oichg, b, deliv, reg, iv, iv_chg, iv_pctl in mock_rows
    ]
    sectors = sorted({i.sector for i in items})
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
        market_date=MARKET_DATE,
        sectors=sectors,
        thresholds=HeatmapThresholds(min_price_chg_pct=0.5, min_oi_chg_pct=2.0),
        summary=summary,
        items=items,
    )
