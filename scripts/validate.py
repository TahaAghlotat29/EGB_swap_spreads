"""Data and pricing checks."""
from datetime import date

import pandas as pd

from spreads.bonds import Bond, conversion_factor
from spreads.bunds import constant_maturity
from spreads.curves import rates_wide, swap_curve, swap_spreads
from spreads.data.eurex import load_issue_dates
from spreads.database import ensure_built, query
from spreads.dates import delivery_date
from spreads.futures import invoice_spreads
from spreads.markets import FUTURES

JUMP_SIGMA = 5


def coverage() -> None:
    print("1. Coverage")
    df = query("SELECT curve, tenor, MIN(date) first, MAX(date) last, COUNT(*) n FROM rates GROUP BY 1, 2")
    print(df.to_string(index=False))


def benchmark_switches() -> None:
    print(f"\n2. Swap spread jumps beyond {JUMP_SIGMA} sigma with the swap moving less than 2 bp")
    ss = swap_spreads()
    swaps = swap_curve(rates_wide()) * 100
    for (c, t), s in ss.items():
        d = s.dropna().diff()
        sw = swaps[t].reindex(d.index).diff().abs()
        hits = d[(d.abs() > JUMP_SIGMA * d.std()) & (sw < 2)]
        if len(hits):
            print(f"  {c} {t}Y: {', '.join(f'{i} {v:+.1f}' for i, v in hits.items())}")


def conversion_factors() -> None:
    print("\n3. Conversion factors vs Eurex")
    k = query("SELECT * FROM deliverables", date_columns=("maturity",))
    issue = load_issue_dates()
    ok = 0
    for r in k.itertuples():
        cf = conversion_factor(Bond(r.isin, r.coupon, r.maturity, issue.get(r.isin)), delivery_date(r.year, r.month),
                               FUTURES[r.product]["notional_coupon"])
        ok += abs(cf - r.eurex_cf) < 1e-6
        if abs(cf - r.eurex_cf) >= 1e-6:
            print(f"  {r.product} {r.year}-{r.month:02d} {r.isin}: {cf:.6f} vs {r.eurex_cf:.6f}")
    print(f"  {ok} / {len(k)} match")


def ctd_sources() -> None:
    print("\n4. CTD source per contract")
    inv = invoice_spreads()
    c = inv.groupby(["product", "year", "month"]).agg(source=("source", "first"), ctd=("isin", "last"),
                                                      switches=("isin", "nunique"), days=("date", "size"))
    print(f"  delivered: {(c['source'] == 'delivered').sum()} contracts, model: {(c['source'] == 'model').sum()}")
    print(c[c["source"] == "model"].to_string())
    stale = inv["date"].max() < date.today() - pd.Timedelta(days=10)
    print(f"  last futures day {inv['date'].max()}" + ("  <- refresh the futures files" if stale else ""))


def benchmark_bias() -> None:
    print("\n5. German fitted z-spread minus Investing benchmark swap spread, bp")
    cm, ss = constant_maturity(), swap_spreads()["DE"]
    for t in cm:
        x = pd.concat([cm[t], ss[t]], axis=1, keys=["fit", "inv"]).dropna()
        gap = x["fit"] - x["inv"]
        noise = f"daily change std fit {x['fit'].diff().std():.1f} vs benchmark {x['inv'].diff().std():.1f}"
        print(f"  {t:>2}Y: mean {gap.mean():+.1f}, std {gap.std():.1f}; {noise}  (n={len(x)})")


def main() -> None:
    ensure_built()
    coverage()
    benchmark_switches()
    conversion_factors()
    ctd_sources()
    benchmark_bias()


if __name__ == "__main__":
    main()
