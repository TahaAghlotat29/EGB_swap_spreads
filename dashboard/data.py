from __future__ import annotations

import pandas as pd
import streamlit as st

from spreads import bunds, futures
from spreads.curves import curve_shapes, leg_split, snapshot, swap_spreads, vs_bund
from spreads.database import ensure_built
from spreads.funding import carry_table, collateral_regime, regime_table, repo_periods, spearman
from spreads.markets import COUNTRIES

LAGS = {"today": 0, "1M ago": 30, "3M ago": 91, "1Y ago": 365}
WINDOWS = {"1M": 30, "3M": 91, "1Y": 365}


@st.cache_resource(show_spinner="First run: building the database from the raw files")
def database() -> None:
    ensure_built()


@st.cache_data
def spreads() -> pd.DataFrame:
    return swap_spreads()


@st.cache_data
def board() -> pd.DataFrame:
    snap = snapshot(spreads())
    carry = carry_table(spreads())[["country", "tenor", "carry", "euribor_repo", "trs_breakeven", "repo_pct"]]
    return snap.merge(carry, on=["country", "tenor"], how="left")


@st.cache_data
def curve(country: str) -> pd.DataFrame:
    return curve_shapes(spreads(), country, LAGS)


@st.cache_data
def cross(tenor: int) -> dict:
    ss = spreads()
    others = [c for c in COUNTRIES if c != "DE" and (c, tenor) in ss]
    return {
        "spreads": pd.DataFrame({c: vs_bund(ss, c, tenor)["spread"] for c in others}),
        "legs": pd.concat([leg_split(ss, tenor, d).assign(window=w) for w, d in WINDOWS.items()]),
        "detail": {c: vs_bund(ss, c, tenor) for c in others},
    }


@st.cache_data
def invoice() -> dict:
    return {"history": futures.invoice_spreads(), "board": futures.board()}


@st.cache_data
def funding() -> dict:
    p = repo_periods()
    reg = regime_table(spreads())
    label, pct = collateral_regime(p["spread_DE"])
    d = reg.diff()
    return {
        "repo": p[[f"spread_{c}" for c in COUNTRIES if f"spread_{c}" in p]].rename(columns=lambda x: x[-2:]) * 1e4,
        "regime": reg, "label": label, "pct": pct, "gc_now": p["spread_DE"].iloc[-1] * 1e4,
        "levels": {"Lending": spearman(reg["lending_bn"], reg["swap_spread"]),
                   "DE repo": spearman(reg["gc_spread"], reg["swap_spread"])},
        "changes": {"Lending": spearman(d["lending_bn"], d["swap_spread"]),
                    "DE repo": spearman(d["gc_spread"], d["swap_spread"])},
    }


@st.cache_data
def bund_spreads() -> pd.DataFrame:
    return bunds.bond_spreads()


@st.cache_data
def bund_view() -> dict:
    df = bund_spreads()
    last = df[df["date"] == df["date"].max()]
    ranked = last[(last["years"] >= bunds.MIN_FIT_YEARS) & ~last["green"]].dropna(subset=["z"])
    dispersion = df.groupby("date")["rich_cheap"].std()
    g = bunds.greenium()
    return {"latest": last, "ranked": ranked, "asof": last["date"].iloc[0],
            "dispersion": dispersion, "greenium": g, "greenium_now": g[g["date"] == g["date"].max()]}
