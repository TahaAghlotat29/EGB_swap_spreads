"""Investing.com daily closes."""
import re
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from ..dates import is_exchange_day, last_trading_date
from ..markets import COUNTRIES, DELIVERY_MONTHS, FUTURES

RAW = Path(__file__).resolve().parents[2] / "data" / "raw" / "investing"
FOLDERS = {"swap": "swaps", "yield": "yields", "futures": "futures"}
ROLL_BUFFER = 6

_SWAP = re.compile(r"EUR (\d+) Years? IRS|EURAB6E(\d+)Y", re.I)
_YIELD = re.compile(rf"({'|'.join(COUNTRIES.values())}) (\d+)[- ]Years? Bond Yield", re.I)
_FUTURES = re.compile(r"Euro[ -](Schatz|Bobl|Bund|Buxl)", re.I)
_NAMES = {spec["name"].lower(): code for code, spec in FUTURES.items()}
_COUNTRY = {name.lower(): code for code, name in COUNTRIES.items()}


def identify(path: Path) -> tuple[str, str, int] | None:
    if m := _SWAP.search(path.stem):
        return "swap", "EUR", int(m[1] or m[2])
    if m := _YIELD.search(path.stem):
        return "yield", _COUNTRY[m[1].lower()], int(m[2])
    if m := _FUTURES.search(path.stem):
        return "futures", _NAMES[m[1].lower()], 0
    return None


def series_path(kind: str, key: str, tenor: int) -> Path:
    name = key if kind == "futures" else f"{key}_{tenor}Y"
    return RAW / FOLDERS[kind] / f"{name}.csv"


def absorb(path: Path) -> Path:
    target = series_path(*identify(path))
    new = pd.read_csv(path, encoding="utf-8-sig", dtype=str)
    if target.exists():
        old = pd.read_csv(target, encoding="utf-8-sig", dtype=str)
        new = pd.concat([new, old[~old["Date"].isin(new["Date"])]], ignore_index=True)
    order = pd.to_datetime(new["Date"], format="%m/%d/%Y").sort_values(ascending=False).index
    target.parent.mkdir(parents=True, exist_ok=True)
    new.loc[order].to_csv(target, index=False, quoting=1)
    path.unlink()
    return target


def read(path: Path) -> pd.DataFrame:
    raw = pd.read_csv(path, encoding="utf-8-sig", thousands=",")
    df = pd.DataFrame({
        "date": pd.to_datetime(raw["Date"], format="%m/%d/%Y").dt.date,
        "close": pd.to_numeric(raw["Price"], errors="coerce"),
        "high": pd.to_numeric(raw["High"], errors="coerce"),
        "low": pd.to_numeric(raw["Low"], errors="coerce"),
    }).dropna(subset=["close"])
    df["in_range"] = df["close"].between(df["low"] - 1e-9, df["high"] + 1e-9)
    return df.drop(columns=["high", "low"]).drop_duplicates("date").sort_values("date").reset_index(drop=True)


def _files(kind: str) -> list[tuple[Path, str, int]]:
    out = []
    for path in sorted((RAW / FOLDERS[kind]).glob("*.csv")):
        key, _, tenor = path.stem.partition("_")
        out.append((path, key, int(tenor.rstrip("Y")) if tenor else 0))
    return out


def _weekdays(df: pd.DataFrame) -> pd.DataFrame:
    return df[pd.to_datetime(df["date"]).dt.weekday < 5]


def load_rates() -> pd.DataFrame:
    frames = [_weekdays(read(p))[["date", "close"]].assign(curve=key, tenor=tenor)
              for kind in ("swap", "yield") for p, key, tenor in _files(kind)]
    if not frames:
        return pd.DataFrame(columns=["date", "curve", "tenor", "rate"])
    df = pd.concat(frames, ignore_index=True).rename(columns={"close": "rate"})
    return df[["date", "curve", "tenor", "rate"]].sort_values(["curve", "tenor", "date"]).reset_index(drop=True)


def first_safe_day(year: int, month: int) -> date:
    prev_year, prev_month = (year, month - 3) if month > 3 else (year - 1, month + 9)
    d = last_trading_date(prev_year, prev_month) + timedelta(days=1)
    while not is_exchange_day(d):
        d += timedelta(days=1)
    return d


def last_safe_day(year: int, month: int) -> date:
    d, steps = last_trading_date(year, month), 0
    while steps < ROLL_BUFFER:
        d -= timedelta(days=1)
        steps += is_exchange_day(d)
    return d


def load_futures() -> pd.DataFrame:
    parts = []
    for path, product, _ in _files("futures"):
        df = read(path)
        df = df[df["date"].map(is_exchange_day)]
        for year in range(df["date"].min().year, df["date"].max().year + 2):
            for month in DELIVERY_MONTHS:
                window = df["date"].between(first_safe_day(year, month), last_safe_day(year, month))
                if window.any():
                    parts.append(df[window].assign(product=product, year=year, month=month))
    if not parts:
        return pd.DataFrame(columns=["date", "product", "year", "month", "close", "in_range"])
    df = pd.concat(parts, ignore_index=True)
    return df[["date", "product", "year", "month", "close", "in_range"]]
