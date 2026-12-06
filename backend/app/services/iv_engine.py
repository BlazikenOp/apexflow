"""Pure-Python Black-76 implied volatility engine and iv_history seed/prune utilities."""

import csv
import gzip
import math
from datetime import date, datetime
from typing import Iterable, Mapping

import pandas as pd

from app.db.database import IV_SEED_PATH, get_connection

RISK_FREE_RATE = 0.065
NSE_INDEX_SYMBOLS = {"NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCAPNIFTY"}
BSE_INDEX_SYMBOLS = {"SENSEX", "BANKEX"}


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def black76_price(
    f: float, k: float, t: float, r: float, sigma: float, is_call: bool
) -> float:
    """Price a European option under the Black-76 futures model."""
    disc = math.exp(-r * t)
    sqrt_t = math.sqrt(t)
    d1 = (math.log(f / k) + 0.5 * sigma * sigma * t) / (sigma * sqrt_t)
    d2 = d1 - sigma * sqrt_t
    if is_call:
        return disc * (f * _norm_cdf(d1) - k * _norm_cdf(d2))
    return disc * (k * _norm_cdf(-d2) - f * _norm_cdf(-d1))


def solve_black76_iv(
    price: float,
    f: float,
    k: float,
    t: float,
    r: float = RISK_FREE_RATE,
    is_call: bool = True,
) -> float | None:
    """Solve Black-76 implied volatility (%) using bisection. Returns 5.0..150.0 or None."""
    if price <= 0.05 or f <= 0 or k <= 0 or t <= 0:
        return None
    disc = math.exp(-r * t)
    intrinsic = disc * max(0.0, (f - k) if is_call else (k - f))
    if price <= intrinsic + 1e-6:
        return None

    lo, hi = 0.005, 3.0
    if black76_price(f, k, t, r, hi, is_call) < price:
        return None

    for _ in range(60):
        mid = 0.5 * (lo + hi)
        if black76_price(f, k, t, r, mid, is_call) > price:
            hi = mid
        else:
            lo = mid

    iv_pct = 0.5 * (lo + hi) * 100.0
    return iv_pct if 5.0 <= iv_pct <= 150.0 else None


def compute_black76_atm_iv(
    opt_rows: Iterable[Mapping[str, object]],
    futures_price: float,
    spot_price: float,
    atm_strike: float,
    trade_date_str: str,
    expiry_date_str: str,
) -> float | None:
    """Compute EOD ATM Implied Volatility (%) via Black-76 from ATM Call & Put rows."""
    if atm_strike <= 0 or (futures_price <= 0 and spot_price <= 0):
        return None

    try:
        trade_dt = datetime.strptime(trade_date_str, "%Y-%m-%d").date()
        exp_dt = datetime.strptime(expiry_date_str, "%Y-%m-%d").date()
    except ValueError:
        return None

    days_left = (exp_dt - trade_dt).days
    if days_left < 0:
        return None

    t = max(days_left, 0.5) / 365.0
    r = RISK_FREE_RATE

    ce_price = 0.0
    pe_price = 0.0
    ce_oi = 0
    pe_oi = 0
    for row in opt_rows:
        k = float(row["strike_price"])  # type: ignore[arg-type]
        if abs(k - atm_strike) > 1e-4:
            continue
        ot = str(row["option_type"]).upper()
        cp = float(row["close_price"])  # type: ignore[arg-type]
        oi = int(row["open_interest"])  # type: ignore[arg-type]
        if ot == "CE" and cp > 0.05 and oi > 0:
            ce_price = cp
            ce_oi += oi
        elif ot == "PE" and cp > 0.05 and oi > 0:
            pe_price = cp
            pe_oi += oi

    if ce_price <= 0.05 and pe_price <= 0.05:
        return None

    ref_anchor = futures_price if futures_price > 0 else spot_price
    forward = futures_price if futures_price > 0 else 0.0
    if forward <= 0 or (spot_price > 0 and not (0.92 * spot_price <= forward <= 1.08 * spot_price)):
        if ce_price > 0.05 and pe_price > 0.05:
            parity_f = atm_strike + math.exp(r * t) * (ce_price - pe_price)
            if ref_anchor <= 0 or (0.92 * ref_anchor <= parity_f <= 1.08 * ref_anchor):
                forward = parity_f
        if forward <= 0 and spot_price > 0:
            forward = spot_price * math.exp(r * t)

    if forward <= 0:
        return None

    ivs: list[float] = []
    if ce_price > 0.05 and ce_oi > 0:
        c_iv = solve_black76_iv(ce_price, forward, atm_strike, t, r, is_call=True)
        if c_iv is not None:
            ivs.append(c_iv)
    if pe_price > 0.05 and pe_oi > 0:
        p_iv = solve_black76_iv(pe_price, forward, atm_strike, t, r, is_call=False)
        if p_iv is not None:
            ivs.append(p_iv)

    if not ivs:
        return None
    return round(sum(ivs) / len(ivs), 2)


def compute_forward_and_atm_iv(
    opt_rows: Iterable[Mapping[str, object]],
    futures_price: float,
    spot_price: float,
    trade_date_str: str,
    expiry_date_str: str,
) -> float | None:
    """Select the Forward-ATM strike from opt_rows and solve Black-76 ATM IV (%)."""
    rows = list(opt_rows)
    if not rows:
        return None

    try:
        trade_dt = date.fromisoformat(trade_date_str)
        exp_dt = date.fromisoformat(expiry_date_str)
    except ValueError:
        return None

    dte = (exp_dt - trade_dt).days
    if dte < 0:
        return None
    t = max(dte, 0.5) / 365.0

    by_strike: dict[float, dict[str, tuple[float, int]]] = {}
    for item in rows:
        k = float(item["strike_price"])  # type: ignore[arg-type]
        ot = str(item["option_type"]).upper()
        cp = float(item["close_price"])  # type: ignore[arg-type]
        oi = int(item["open_interest"])  # type: ignore[arg-type]
        if ot in ("CE", "PE") and cp > 0.05 and oi > 0:
            by_strike.setdefault(k, {})[ot] = (cp, oi)

    strikes_avail = sorted(by_strike.keys())
    if not strikes_avail:
        return None

    two_sided = [k for k in strikes_avail if "CE" in by_strike[k] and "PE" in by_strike[k]]

    f_est = futures_price if futures_price > 0 else 0.0
    if f_est <= 0 and two_sided:
        # Weekly expiries lack futures contracts: compute Put-Call Parity synthetic forward first
        anchor_k = min(two_sided, key=lambda k: abs(k - spot_price)) if spot_price > 0 else two_sided[len(two_sided) // 2]
        sides = by_strike[anchor_k]
        parity_f = anchor_k + math.exp(RISK_FREE_RATE * t) * (
            sides["CE"][0] - sides["PE"][0]
        )
        if spot_price <= 0 or (0.92 * spot_price <= parity_f <= 1.08 * spot_price):
            f_est = parity_f
    if f_est <= 0 and spot_price > 0:
        f_est = spot_price * math.exp(RISK_FREE_RATE * t)
    if f_est <= 0:
        return None

    # Prefer a two-sided (CE + PE) strike close to forward F
    nearest_any = min(strikes_avail, key=lambda k: abs(k - f_est))
    if two_sided:
        nearest_two = min(two_sided, key=lambda k: abs(k - f_est))
        atm_strike = (
            nearest_two
            if abs(nearest_two - f_est) <= abs(nearest_any - f_est) * 2.2
            else nearest_any
        )
    else:
        atm_strike = nearest_any

    return compute_black76_atm_iv(
        opt_rows=rows,
        futures_price=futures_price,
        spot_price=spot_price,
        atm_strike=atm_strike,
        trade_date_str=trade_date_str,
        expiry_date_str=expiry_date_str,
    )


def compute_benchmark_atm_ivs_from_db(
    symbols: Iterable[str], fo_date: str | None = None
) -> dict[str, float]:
    """Compute settled DTE >= 5 monthly/futures Black-76 ATM IVs directly from fo_contracts."""
    target_syms = sorted({str(s).strip().upper() for s in symbols if str(s).strip()})
    if not target_syms:
        return {}

    placeholders = ", ".join("?" for _ in target_syms)
    with get_connection() as conn:
        if not fo_date:
            row = conn.execute("SELECT MAX(trade_date) AS d FROM fo_contracts").fetchone()
            fo_date = str(row["d"]) if row and row["d"] else None
        if not fo_date:
            return {}

        try:
            trade_dt = date.fromisoformat(fo_date)
        except ValueError:
            return {}

        fut_rows = conn.execute(
            f"""
            SELECT symbol, expiry_date, close_price, underlying_price
            FROM fo_contracts
            WHERE trade_date = ? AND symbol IN ({placeholders}) AND instrument IN ('IDF', 'STF')
            ORDER BY expiry_date ASC
            """,
            (fo_date, *target_syms),
        ).fetchall()

        opt_rows = conn.execute(
            f"""
            SELECT symbol, expiry_date, strike_price, option_type, close_price, underlying_price, open_interest
            FROM fo_contracts
            WHERE trade_date = ? AND symbol IN ({placeholders})
              AND instrument IN ('IDO', 'STO')
              AND close_price > 0.05 AND open_interest > 0
            ORDER BY symbol ASC, expiry_date ASC, strike_price ASC
            """,
            (fo_date, *target_syms),
        ).fetchall()

    fut_map: dict[tuple[str, str], tuple[float, float]] = {}
    for fr in fut_rows:
        cp = float(fr["close_price"] or 0.0)
        up = float(fr["underlying_price"] or 0.0)
        if cp > 0:
            fut_map[(str(fr["symbol"]).upper(), str(fr["expiry_date"]))] = (cp, up)

    opt_by_sym_exp: dict[str, dict[str, list[Mapping[str, object]]]] = {}
    spot_by_sym: dict[str, float] = {}
    for orow in opt_rows:
        sym = str(orow["symbol"]).upper()
        exp_str = str(orow["expiry_date"])
        try:
            if (date.fromisoformat(exp_str) - trade_dt).days < 5:
                continue
        except ValueError:
            continue
        up = float(orow["underlying_price"] or 0.0)
        if up > 0 and sym not in spot_by_sym:
            spot_by_sym[sym] = up
        opt_by_sym_exp.setdefault(sym, {}).setdefault(exp_str, []).append(orow)

    result: dict[str, float] = {}
    for sym, exp_dict in opt_by_sym_exp.items():
        expiries = sorted(exp_dict.keys())
        if not expiries:
            continue
        fut_exps = [e for e in expiries if (sym, e) in fut_map]
        chosen_exp = fut_exps[0] if fut_exps else expiries[0]
        fut_price, fut_spot = fut_map.get((sym, chosen_exp), (0.0, 0.0))
        spot = fut_spot if fut_spot > 0 else spot_by_sym.get(sym, 0.0)
        iv = compute_forward_and_atm_iv(
            opt_rows=exp_dict[chosen_exp],
            futures_price=fut_price,
            spot_price=spot,
            trade_date_str=fo_date,
            expiry_date_str=chosen_exp,
        )
        if iv is not None:
            result[sym] = iv
    return result


def _clean_udiff_df(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    for col in df.select_dtypes(include="object").columns:
        df[col] = df[col].astype(str).str.strip()
    return df


def extract_daily_benchmark_ivs(
    df_fo: pd.DataFrame, trade_date_str: str, exchange: str = "NSE"
) -> list[tuple[str, str, float]]:
    """Extract one benchmark Black-76 ATM IV per active F&O symbol from a UDiFF Bhavcopy DataFrame."""
    df = _clean_udiff_df(df_fo)
    required = {
        "TckrSymb",
        "FinInstrmTp",
        "XpryDt",
        "StrkPric",
        "OptnTp",
        "ClsPric",
        "UndrlygPric",
        "OpnIntrst",
    }
    if not required.issubset(set(df.columns)):
        return []

    df = df[df["FinInstrmTp"].isin(["IDF", "IDO", "STF", "STO"])].copy()
    df["TckrSymb"] = df["TckrSymb"].replace({"MIDCPNIFTY": "MIDCAPNIFTY"})

    if exchange == "NSE":
        keep_mask = df["FinInstrmTp"].isin(["STF", "STO"]) | (
            df["FinInstrmTp"].isin(["IDF", "IDO"])
            & df["TckrSymb"].isin(NSE_INDEX_SYMBOLS)
        )
        df = df[keep_mask].copy()
    elif exchange == "BSE":
        df = df[
            df["FinInstrmTp"].isin(["IDF", "IDO"])
            & df["TckrSymb"].isin(BSE_INDEX_SYMBOLS)
        ].copy()

    if df.empty:
        return []

    try:
        trade_dt = date.fromisoformat(trade_date_str)
    except ValueError:
        return []

    for col in ["StrkPric", "ClsPric", "UndrlygPric"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    df["OpnIntrst"] = pd.to_numeric(df["OpnIntrst"], errors="coerce").fillna(0).astype(int)

    # Futures lookup: (symbol, expiry_date) -> (futures_close, underlying_price)
    fut_map: dict[tuple[str, str], tuple[float, float]] = {}
    opt_by_sym_exp: dict[str, dict[str, list[dict[str, object]]]] = {}
    spot_by_sym: dict[str, float] = {}

    for _, r in df.iterrows():
        sym = str(r["TckrSymb"])
        inst = str(r["FinInstrmTp"])
        exp_str = str(r["XpryDt"])[:10]
        try:
            exp_dt = date.fromisoformat(exp_str)
        except ValueError:
            continue
        if (exp_dt - trade_dt).days < 5:
            continue

        cp = float(r["ClsPric"])
        up = float(r["UndrlygPric"])
        oi = int(r["OpnIntrst"])
        if up > 0 and sym not in spot_by_sym:
            spot_by_sym[sym] = up

        if inst in ("IDF", "STF"):
            if cp > 0:
                fut_map[(sym, exp_str)] = (cp, up)
        else:
            if cp > 0.05 and oi > 0:
                ot = str(r["OptnTp"]).upper()
                if ot in ("CE", "PE"):
                    opt_by_sym_exp.setdefault(sym, {}).setdefault(exp_str, []).append(
                        {
                            "strike_price": float(r["StrkPric"]),
                            "option_type": ot,
                            "close_price": cp,
                            "open_interest": oi,
                        }
                    )

    results: list[tuple[str, str, float]] = []
    for sym in sorted(opt_by_sym_exp.keys()):
        exp_dict = opt_by_sym_exp[sym]
        expiries = sorted(exp_dict.keys())
        if not expiries:
            continue

        # Prefer nearest DTE >= 5 expiry that has a matching Futures contract
        fut_expiries = [e for e in expiries if (sym, e) in fut_map]
        chosen_exp = fut_expiries[0] if fut_expiries else expiries[0]
        rows = exp_dict[chosen_exp]

        fut_price, fut_spot = fut_map.get((sym, chosen_exp), (0.0, 0.0))
        spot = fut_spot if fut_spot > 0 else spot_by_sym.get(sym, 0.0)

        atm_iv = compute_forward_and_atm_iv(
            opt_rows=rows,
            futures_price=fut_price,
            spot_price=spot,
            trade_date_str=trade_date_str,
            expiry_date_str=chosen_exp,
        )
        if atm_iv is not None:
            results.append((trade_date_str, sym, atm_iv))

    return results


def prune_and_export_iv_history(keep_days: int = 260) -> int:
    """Keep the most recent keep_days trading days in iv_history and export to compressed seed CSV."""
    with get_connection() as conn:
        conn.execute(
            """
            DELETE FROM iv_history
            WHERE trade_date NOT IN (
                SELECT DISTINCT trade_date
                FROM iv_history
                ORDER BY trade_date DESC
                LIMIT ?
            )
            """,
            (keep_days,),
        )
        rows = conn.execute(
            """
            SELECT trade_date, symbol, atm_iv
            FROM iv_history
            ORDER BY trade_date ASC, symbol ASC
            """
        ).fetchall()

    IV_SEED_PATH.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(IV_SEED_PATH, "wt", encoding="utf-8", newline="") as gz_f:
        writer = csv.writer(gz_f)
        writer.writerow(["trade_date", "symbol", "atm_iv"])
        for r in rows:
            writer.writerow([r["trade_date"], r["symbol"], r["atm_iv"]])

    return len(rows)
