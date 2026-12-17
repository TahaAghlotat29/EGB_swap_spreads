"""Asset swap funding: repo, TRS breakeven, carry, collateral regime."""
from datetime import date, timedelta
from functools import cache

import numpy as np
import pandas as pd

from .curves import percentile
from .database import query
from .markets import COUNTRIES

ESTR_START = date(2019, 10, 1)


def _estr() -> pd.Series:
    return query("SELECT * FROM estr ORDER BY date", date_columns=("date",)).set_index("date")["estr"]


@cache
def repo_periods() -> pd.DataFrame:
    r = query("SELECT * FROM repo", date_columns=("period_end",))
    p = r.pivot_table(index="period_end", columns="country", values="rate").sort_index()
    p.columns = [f"repo_{c}" for c in p.columns]
    ends = list(p.index)
    p.insert(0, "start", [None, *(e + timedelta(days=1) for e in ends[:-1])])
    p = p.iloc[1:]
    estr = _estr()
    p["estr"] = [estr[(estr.index >= s) & (estr.index <= e)].mean() for s, e in zip(p["start"], p.index, strict=True)]
    p = p[p["start"] >= ESTR_START].dropna(subset=["estr"])
    for c in COUNTRIES:
        if f"repo_{c}" in p:
            p[f"spread_{c}"] = p[f"repo_{c}"] - p["estr"]
    return p


def repo_spread(country: str, periods: pd.DataFrame | None = None) -> dict:
    p = repo_periods() if periods is None else periods
    s = p[f"spread_{country}"].dropna()
    return {"spread": float(s.iloc[-1]), "pct": percentile(s, s.iloc[-1]), "period_end": s.index[-1]}


def euribor_on(dates) -> pd.Series:
    e = query("SELECT * FROM euribor ORDER BY month", date_columns=("month",)).set_index("month")["euribor6m"]
    idx = pd.Index(dates)
    months = pd.Index([date(d.year, d.month, 1) for d in idx])
    return pd.Series(e.reindex(e.index.union(months)).ffill().reindex(months).to_numpy(), index=idx)


def carry_table(ss: pd.DataFrame) -> pd.DataFrame:
    """Funded asset swap carry and TRS breakeven, bp."""
    estr = _estr()
    rows = []
    for (c, t), s in ss.items():
        s = s.dropna()
        if s.empty:
            continue
        d = s.index[-1]
        e6 = float(euribor_on([d]).iloc[0])
        e_str = float(estr[estr.index <= d].iloc[-1])
        rs = repo_spread(c)
        repo = e_str + rs["spread"]
        rows.append({"country": c, "tenor": t, "asof": d, "swap_spread": s.iloc[-1],
                     "euribor_repo": (e6 - repo) * 1e4, "carry": -s.iloc[-1] + (e6 - repo) * 1e4,
                     "repo": repo, "trs_breakeven": rs["spread"] * 1e4, "repo_pct": rs["pct"]})
    return pd.DataFrame(rows)


def lending() -> pd.Series:
    return query("SELECT date, on_loan_bn FROM lending ORDER BY date", date_columns=("date",)).set_index(
        "date")["on_loan_bn"]


def collateral_regime(spread: pd.Series, low: float = 0.2, high: float = 0.8) -> tuple[str, float]:
    pct = percentile(spread, spread.iloc[-1])
    return ("SCARCE" if pct < low else "ABUNDANT" if pct > high else "NORMAL"), pct


def regime_table(ss: pd.DataFrame, tenor: int = 10) -> pd.DataFrame:
    p = repo_periods()
    s, lend = ss[("DE", tenor)].dropna(), lending()
    rows = []
    for end, row in p.iterrows():
        window = (s.index >= row["start"]) & (s.index <= end)
        lw = (lend.index >= row["start"]) & (lend.index <= end)
        rows.append({"period_end": end, "swap_spread": s[window].mean() if window.any() else np.nan,
                     "lending_bn": lend[lw].mean() if lw.any() else np.nan, "gc_spread": row["spread_DE"] * 1e4})
    return pd.DataFrame(rows).set_index("period_end")


def spearman(x: pd.Series, y: pd.Series) -> tuple[float, float, int]:
    """Rank correlation, 5% threshold, n."""
    d = pd.concat([x, y], axis=1).dropna()
    n = len(d)
    if n < 4:
        return np.nan, np.nan, n
    return float(d.rank().corr().iloc[0, 1]), 1.96 / np.sqrt(n - 1), n
