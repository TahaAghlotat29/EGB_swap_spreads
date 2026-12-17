"""Swap spreads and the cross-country split."""
from datetime import timedelta
from functools import cache

import numpy as np
import pandas as pd

from .database import query
from .markets import COUNTRIES, TENORS


@cache
def rates_wide() -> pd.DataFrame:
    df = query("SELECT * FROM rates", date_columns=("date",))
    wide = df.pivot_table(index="date", columns=["curve", "tenor"], values="rate")
    return wide[wide["EUR"].notna().any(axis=1)].sort_index()


def swap_curve(wide: pd.DataFrame) -> pd.DataFrame:
    s = wide["EUR"]
    return s.interpolate(axis=1, limit_area="inside").ffill(axis=1).bfill(axis=1)


def interpolate(curve: pd.Series, years: float) -> float:
    c = curve.dropna()
    return float(np.interp(years, c.index.astype(float), c.to_numpy()))


@cache
def swap_spreads() -> pd.DataFrame:
    """bp, columns (country, tenor)."""
    wide = rates_wide()
    swaps = swap_curve(wide)
    out = {}
    for c in COUNTRIES:
        if c not in wide.columns.get_level_values(0):
            continue
        for t in TENORS:
            if t in wide[c].columns and t in swaps.columns:
                out[(c, t)] = (swaps[t] - wide[c][t]) * 100
    return pd.DataFrame(out).sort_index(axis=1)


def percentile(history: pd.Series, value: float) -> float:
    h = history.dropna()
    return float((h <= value).mean()) if len(h) else np.nan


def change(series: pd.Series, days: int) -> float:
    s = series.dropna()
    if s.empty:
        return np.nan
    before = s[s.index <= s.index[-1] - timedelta(days=days)]
    return float(s.iloc[-1] - before.iloc[-1]) if len(before) else np.nan


def snapshot(ss: pd.DataFrame, days: int = 30) -> pd.DataFrame:
    rows = []
    for (c, t), s in ss.items():
        s = s.dropna()
        if s.empty:
            continue
        year = s[s.index > s.index[-1] - timedelta(days=365)]
        rows.append({"country": c, "tenor": t, "asof": s.index[-1], "level": s.iloc[-1],
                     "change": change(s, days), "pct": percentile(s, s.iloc[-1]),
                     "low_1y": year.min(), "high_1y": year.max()})
    return pd.DataFrame(rows)


def curve_shapes(ss: pd.DataFrame, country: str, lags: dict[str, int]) -> pd.DataFrame:
    s = ss[country].dropna(how="all")
    last = s.index[-1]
    return pd.DataFrame({label: s[s.index <= last - timedelta(days=d)].iloc[-1] for label, d in lags.items()})


def vs_bund(ss: pd.DataFrame, country: str, tenor: int) -> pd.DataFrame:
    """Spread to Bunds = Bund leg + country leg."""
    d = pd.DataFrame({"de": ss[("DE", tenor)], "cc": ss[(country, tenor)]}).dropna()
    return pd.DataFrame({"spread": d["de"] - d["cc"], "bund_ss": d["de"], "country_ss": d["cc"]})


def leg_split(ss: pd.DataFrame, tenor: int, days: int) -> pd.DataFrame:
    rows = []
    for c in COUNTRIES:
        if c == "DE" or (c, tenor) not in ss:
            continue
        v = vs_bund(ss, c, tenor)
        bund, country = change(v["bund_ss"], days), -change(v["country_ss"], days)
        rows.append({"country": c, "bund_leg": bund, "country_leg": country, "total": bund + country,
                     "level": v["spread"].iloc[-1]})
    return pd.DataFrame(rows)
