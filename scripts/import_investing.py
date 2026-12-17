"""Merge Investing.com downloads into one file per series."""
from datetime import date, timedelta

import pandas as pd

from spreads.data.investing import FOLDERS, RAW, _files, absorb, identify, read
from spreads.markets import COUNTRIES, SWAP_TENORS, TENORS

START = {"swap": date(2018, 1, 5), "yield": date(2018, 1, 5), "futures": date(2022, 1, 5)}
GAP_DAYS = 10


def expected() -> list[tuple[str, str, int]]:
    return ([("swap", "EUR", t) for t in SWAP_TENORS]
            + [("yield", c, t) for c in COUNTRIES for t in TENORS]
            + [("futures", p, 0) for p in ("FGBS", "FGBM", "FGBL", "FGBX")])


def main() -> None:
    for path in sorted(RAW.glob("*.csv")):
        if identify(path) is None:
            print(f"not recognised, left in place: {path.name}")
            continue
        print(f"{path.name}  ->  {absorb(path).relative_to(RAW)}")

    have = {(kind, key, tenor) for kind in FOLDERS for _, key, tenor in _files(kind)}
    stale = date.today() - timedelta(days=7)
    print(f"\n{'series':<16}{'first':>12}{'last':>12}{'rows':>7}  issues")
    for kind, key, tenor in expected():
        name = key if kind == "futures" else f"{key} {tenor}Y"
        if (kind, key, tenor) not in have:
            print(f"{name:<16}{'':>31}  MISSING")
            continue
        path = next(p for p, k, t in _files(kind) if (k, t) == (key, tenor))
        d = read(path)["date"]
        gaps = pd.Series(d).diff().dt.days if len(d) else pd.Series(dtype=float)
        issues = []
        if d.min() > START[kind]:
            issues.append("starts late")
        if d.max() < stale:
            issues.append("stale")
        if (big := int((gaps > GAP_DAYS).sum())):
            issues.append(f"{big} gap(s) > {GAP_DAYS}d")
        print(f"{name:<16}{d.min()!s:>12}{d.max()!s:>12}{len(d):>7}  {', '.join(issues)}")


if __name__ == "__main__":
    main()
