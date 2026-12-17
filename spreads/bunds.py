"""German bonds against swaps, bond by bond."""
from datetime import date
from functools import cache

import numpy as np
import pandas as pd

from .bonds import Bond, in_first_period, next_coupon_amount, next_coupon_date, year_fraction
from .curves import rates_wide, swap_curve
from .data.eurex import load_issue_dates
from .database import query
from .funding import euribor_on

YEAR = 365.25
TAU = 5.0
MIN_FIT_YEARS = 2.0
MIN_HISTORY = 40
CONSTANT = (2, 5, 10, 30)


def discount_curve(par: pd.Series, euribor6m: float) -> tuple[np.ndarray, np.ndarray]:
    knots = pd.concat([pd.Series({0.5: euribor6m}), par.dropna()]).sort_index()
    years = np.arange(1, 31)
    s = np.interp(years, knots.index.astype(float), knots.to_numpy()) / 100
    df = np.empty(len(years))
    annuity = 0.0
    for i, rate in enumerate(s):
        df[i] = (1 - rate * annuity) / (1 + rate)
        annuity += df[i]
    t = np.concatenate([[0.0, 0.5], years])
    return t, np.concatenate([[1.0, 1 / (1 + euribor6m / 100 * 0.5)], df])


def discount(t_grid: np.ndarray, df_grid: np.ndarray, t: np.ndarray) -> np.ndarray:
    log_df = np.log(df_grid)
    out = np.interp(t, t_grid, log_df)
    beyond = t > t_grid[-1]
    if beyond.any():
        rate = (log_df[-1] - log_df[-2]) / (t_grid[-1] - t_grid[-2])
        out[beyond] = log_df[-1] + rate * (t[beyond] - t_grid[-1])
    return np.exp(out)


def cash_flows(bond: Bond, settle: date) -> tuple[np.ndarray, np.ndarray, float]:
    first = next_coupon_date(bond, settle)
    years = [(first - settle).days / YEAR]
    amounts = [next_coupon_amount(bond, settle)]
    y = first.year + 1
    while y <= bond.maturity.year:
        pay = date(y, bond.maturity.month, bond.maturity.day)
        years.append((pay - settle).days / YEAR)
        amounts.append(bond.coupon)
        y += 1
    amounts[-1] += 100
    start = bond.interest_start if in_first_period(bond, settle) else None
    frac = year_fraction(bond, settle, first) if start is None else (first - settle).days / YEAR
    return np.array(years), np.array(amounts), frac


def par_par(bond: Bond, settle: date, dirty: float, t_grid, df_grid) -> float:
    """Par-par asset swap, bp, positive = rich."""
    t, cf, frac = cash_flows(bond, settle)
    d = discount(t_grid, df_grid, t)
    annuity = frac * d[0] + d[1:].sum()
    return (dirty - (cf * d).sum()) / (100 * annuity) * 1e4


def z_spread(bond: Bond, settle: date, dirty: float, t_grid, df_grid) -> float:
    """Z-spread to the swap curve, bp, positive = rich."""
    t, cf, _ = cash_flows(bond, settle)
    base = cf * discount(t_grid, df_grid, t)
    s = 0.0
    for _ in range(30):
        pv = base * np.exp(-s * t)
        step = (pv.sum() - dirty) / (pv * t).sum()
        s += step
        if abs(step) < 1e-10:
            break
    return -s * 1e4


def ns_basis(years: np.ndarray) -> np.ndarray:
    x = np.asarray(years, dtype=float) / TAU
    slope = (1 - np.exp(-x)) / x
    return np.column_stack([np.ones_like(x), slope, slope - np.exp(-x)])


def fit(years: np.ndarray, spread: np.ndarray) -> np.ndarray:
    basis = ns_basis(years)
    beta = np.linalg.lstsq(basis, spread, rcond=None)[0]
    resid = spread - basis @ beta
    mad = 1.4826 * np.median(np.abs(resid - np.median(resid)))
    keep = np.abs(resid) <= 3 * max(mad, 0.5)
    if keep.sum() >= 6 and not keep.all():
        beta = np.linalg.lstsq(basis[keep], spread[keep], rcond=None)[0]
    return beta


def is_green(description: str) -> bool:
    return description.endswith(" G") or "Green" in description


def bond_label(coupon: float, maturity: date, green: bool = False) -> str:
    return f"{coupon:.2f}% {maturity:%b-%y}" + (" G" if green else "")


@cache
def bond_spreads() -> pd.DataFrame:
    px = query("SELECT * FROM bunds", date_columns=("date", "maturity", "settle"))
    swaps = swap_curve(rates_wide())
    euribor = euribor_on(swaps.index) * 100
    issue = load_issue_dates()
    bonds = {r.isin: Bond(r.isin, float(r.coupon), r.maturity, issue.get(r.isin))
             for r in px.drop_duplicates("isin").itertuples()}

    rows = []
    for day, g in px.groupby("date"):
        if day not in swaps.index:
            continue
        par = swaps.loc[day]
        t_grid, df_grid = discount_curve(par, euribor.loc[day])
        for r in g.itertuples():
            years = (r.maturity - r.settle).days / YEAR
            if years <= 0.05:
                continue
            swap = float(np.interp(years, [0.5, *par.index.astype(float)], [euribor.loc[day], *par.to_numpy()]))
            green = is_green(r.description)
            rows.append({"date": day, "isin": r.isin, "bond": bond_label(r.coupon, r.maturity, green),
                         "green": green, "coupon": r.coupon, "maturity": r.maturity,
                         "years": years, "issue_bn": r.issue_volume_bn, "yield": r.yield_,
                         "matched": (swap - r.yield_) * 100,
                         "asw": par_par(bonds[r.isin], r.settle, r.dirty, t_grid, df_grid),
                         "z_spread": z_spread(bonds[r.isin], r.settle, r.dirty, t_grid, df_grid)})
    df = pd.DataFrame(rows)

    fits, parts = {}, []
    for day, g in df.groupby("date"):
        base = g[~g["green"] & (g["years"] >= MIN_FIT_YEARS)]
        if len(base) < 8:
            continue
        beta = fit(base["years"].to_numpy(), base["z_spread"].to_numpy())
        fits[day] = beta
        parts.append(g.assign(fitted=ns_basis(g["years"].to_numpy()) @ beta))
    df = pd.concat(parts, ignore_index=True)
    df["rich_cheap"] = (df["z_spread"] - df["fitted"]).where(df["years"] >= MIN_FIT_YEARS)
    stats = df.groupby("isin")["rich_cheap"].agg(["mean", "std", "count"])
    df = df.join(stats, on="isin")
    df["z"] = np.where(df["count"] >= MIN_HISTORY, (df["rich_cheap"] - df["mean"]) / df["std"], np.nan)
    return df.drop(columns=["mean", "std", "count"]).sort_values(["date", "years"]).reset_index(drop=True)


@cache
def fitted_params() -> pd.DataFrame:
    df = bond_spreads()
    rows = {}
    for day, g in df.groupby("date"):
        rows[day] = np.linalg.lstsq(ns_basis(g["years"].to_numpy()), g["fitted"].to_numpy(), rcond=None)[0]
    return pd.DataFrame.from_dict(rows, orient="index", columns=["level", "slope", "curvature"])


def constant_maturity(tenors=CONSTANT) -> pd.DataFrame:
    p = fitted_params()
    return pd.DataFrame({t: p.to_numpy() @ ns_basis(np.array([float(t)]))[0] for t in tenors}, index=p.index)


def greenium() -> pd.DataFrame:
    df = bond_spreads()
    key = ["date", "coupon", "maturity"]
    df = df[df["years"] >= MIN_FIT_YEARS]
    green = df[df["green"]][[*key, "z_spread", "bond"]]
    twin = df[~df["green"]][[*key, "z_spread"]]
    m = green.merge(twin, on=key, suffixes=("_green", "_twin"))
    m["greenium"] = m["z_spread_green"] - m["z_spread_twin"]
    return m[["date", "bond", "maturity", "greenium"]]


def latest() -> pd.DataFrame:
    df = bond_spreads()
    return df[df["date"] == df["date"].max()].reset_index(drop=True)
