"""Eurex baskets, deliveries and issue dates."""
from datetime import date
from functools import cache
from pathlib import Path

import pandas as pd

from ..markets import CONTRACT_SIZE, DELIVERY_MONTHS, FUTURES

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "eurex"
REFERENCE = ROOT / "data" / "reference"
ISIN_FIXES = {"DE00BU25034": "DE000BU25034"}


def load_deliverables(path: Path = RAW / "deliverable-bonds-and-conversion-factors.csv") -> pd.DataFrame:
    df = pd.read_csv(path, sep=";")
    df.columns = ["contract", "isin", "coupon", "maturity", "eurex_cf"]
    parts = df["contract"].str.split()
    df["product"] = parts.str[0]
    last_trading = pd.to_datetime(parts.str[2], format="%Y%m%d")
    df["year"], df["month"] = last_trading.dt.year, last_trading.dt.month
    df["maturity"] = pd.to_datetime(df["maturity"], format="%d.%m.%Y").dt.date
    df = df[df["product"].isin(FUTURES)]
    return df[["product", "year", "month", "isin", "coupon", "maturity", "eurex_cf"]].reset_index(drop=True)


def load_deliveries(path: Path = RAW / "notified-bonds.xlsx") -> pd.DataFrame:
    rows = []
    for sheet, table in pd.read_excel(path, sheet_name=None, header=None).items():
        if not sheet.isdigit():
            continue
        product = None
        for _, r in table.iterrows():
            if r[1] == "ISIN":
                product = r[0]
                continue
            if product is None or not isinstance(r[1], str) or r[1] == "Total":
                continue
            for col, month in zip(range(5, 9), DELIVERY_MONTHS, strict=True):
                contracts = pd.to_numeric(r[col], errors="coerce")
                rows.append({
                    "year": int(sheet), "product": product, "month": month,
                    "isin": ISIN_FIXES.get(r[1].strip(), r[1].strip()),
                    "coupon": pd.to_numeric(r[2], errors="coerce"),
                    "maturity": pd.to_datetime(r[3], errors="coerce"),
                    "contracts": 0 if pd.isna(contracts) else int(contracts),
                })
    df = pd.DataFrame(rows)
    df = df[df["product"].isin(FUTURES) & (df["contracts"] > 0)].copy()
    for col in ("coupon", "maturity"):
        df[col] = df.groupby("isin")[col].transform("first")
    df["maturity"] = df["maturity"].dt.date
    df["nominal_eur"] = df["contracts"] * CONTRACT_SIZE
    return df.drop(columns="contracts").sort_values(["product", "year", "month", "isin"]).reset_index(drop=True)


@cache
def load_issue_dates(path: Path = REFERENCE / "issue_dates.csv") -> dict[str, date]:
    ref = pd.read_csv(path, parse_dates=["interest_start"])
    return dict(zip(ref["isin"], ref["interest_start"].dt.date, strict=True))
