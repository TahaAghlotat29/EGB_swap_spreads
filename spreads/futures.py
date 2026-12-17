"""German futures against swaps: invoice spreads."""
from datetime import date, timedelta
from functools import cache

import pandas as pd

from .bonds import Bond, accrued_interest, clean_price, conversion_factor, next_coupon_amount, next_coupon_date
from .bonds import yield_from_clean as bond_yield
from .curves import interpolate, percentile, rates_wide, swap_curve, swap_spreads
from .data.eurex import load_issue_dates
from .database import query
from .dates import delivery_date, is_exchange_day
from .funding import euribor_on
from .markets import FUTURES

YEAR = 365.25
MIN_IN_RANGE = 0.8


def settlement(d: date) -> date:
    steps = 0
    while steps < 2:
        d += timedelta(days=1)
        steps += is_exchange_day(d)
    return d


def _bond(isin: str, coupon: float, maturity: date) -> Bond:
    return Bond(isin, float(coupon), maturity, load_issue_dates().get(isin))


def implied_repo(bond: Bond, clean: float, settle: date, delivery: date, futures: float, cf: float) -> float:
    """ACT/360."""
    dirty = clean + accrued_interest(bond, settle)
    income = accrued_interest(bond, delivery) - accrued_interest(bond, settle)
    weight = dirty * (delivery - settle).days
    pay = next_coupon_date(bond, settle)
    if pay <= delivery:
        amount = next_coupon_amount(bond, settle)
        income += amount
        weight -= amount * (delivery - pay).days
    return (futures * cf + income - clean) / (weight / 360)


def _de_curve(row: pd.Series) -> pd.Series:
    return row["DE"].dropna() if "DE" in row.index.get_level_values(0) else pd.Series(dtype=float)


@cache
def ctd_table() -> pd.DataFrame:
    dl = query("SELECT * FROM deliveries", date_columns=("maturity",))
    def eligible(r) -> bool:
        low, high = FUTURES[r.product]["window"]
        return low - 0.01 <= (r.maturity - delivery_date(r.year, r.month)).days / YEAR <= high + 0.01

    dl = dl[[eligible(r) for r in dl.itertuples()]]
    top = dl.sort_values("nominal_eur").groupby(["product", "year", "month"]).tail(1)
    return top.set_index(["product", "year", "month"])[["isin", "coupon", "maturity"]]


@cache
def invoice_spreads() -> pd.DataFrame:
    fut = query("SELECT * FROM futures", date_columns=("date",))
    clean = fut.groupby(["product", "year", "month"])["in_range"].transform("mean") >= MIN_IN_RANGE
    fut = fut[clean & (fut["in_range"] == 1)]
    basket = query("SELECT * FROM deliverables", date_columns=("maturity",))
    wide = rates_wide()
    swaps = swap_curve(wide)
    euribor = euribor_on(swaps.index) * 100
    known = ctd_table()
    last = query("SELECT MAX(year * 100 + month) m FROM deliveries")["m"].iloc[0]
    last_delivered = divmod(int(last), 100)

    rows = []
    for (product, year, month), g in fut.groupby(["product", "year", "month"]):
        delivery = delivery_date(year, month)
        notional = FUTURES[product]["notional_coupon"]
        bonds = None
        if (product, year, month) in known.index:
            b = known.loc[(product, year, month)]
            bonds = [(_bond(b["isin"], b["coupon"], b["maturity"]), None)]
        elif (year, month) <= last_delivered:
            continue
        else:
            k = basket[(basket["product"] == product) & (basket["year"] == year) & (basket["month"] == month)]
            if k.empty:
                continue
            bonds = [(_bond(r.isin, r.coupon, r.maturity), r.eurex_cf) for r in k.itertuples()]
        for day, futures in zip(g["date"], g["close"], strict=True):
            if day not in swaps.index:
                continue
            bond, cf, source = _pick(bonds, day, delivery, futures, notional, wide.loc[day])
            if bond is None:
                continue
            fwd_years = (bond.maturity - delivery).days / YEAR
            spot = interpolate(swaps.loc[day], (bond.maturity - day).days / YEAR)
            fwd = spot + (spot - euribor.loc[day]) * (delivery - day).days / YEAR / fwd_years
            implied = bond_yield(bond, delivery, futures * cf)
            rows.append({"date": day, "product": product, "year": year, "month": month, "isin": bond.isin,
                         "coupon": bond.coupon, "maturity": bond.maturity, "source": source, "cf": cf,
                         "futures": futures, "implied_yield": implied, "fwd_swap": fwd,
                         "invoice_spread": (fwd - implied) * 100, "days_to_delivery": (delivery - day).days})
    return pd.DataFrame(rows).sort_values(["product", "date"]).reset_index(drop=True)


def _pick(bonds, day, delivery, futures, notional, row):
    def cf_of(bond, cf):
        return cf if cf is not None and pd.notna(cf) else conversion_factor(bond, delivery, notional)

    if len(bonds) == 1 and bonds[0][1] is None:
        bond = bonds[0][0]
        return bond, cf_of(bond, None), "delivered"
    curve = _de_curve(row)
    if len(curve) < 2:
        return None, None, None
    settle = settlement(day)
    best = None
    for bond, cf in bonds:
        cf = cf_of(bond, cf)
        y = interpolate(curve, (bond.maturity - day).days / YEAR)
        irr = implied_repo(bond, clean_price(bond, settle, y), settle, delivery, futures, cf)
        if best is None or irr > best[0]:
            best = (irr, bond, cf)
    return best[1], best[2], "model"


def board() -> pd.DataFrame:
    inv = invoice_spreads()
    ss = swap_spreads()
    rows = []
    for product, spec in FUTURES.items():
        g = inv[inv["product"] == product]
        if g.empty:
            continue
        last = g.iloc[-1]
        cash = ss[("DE", spec["cash"])].dropna() if ("DE", spec["cash"]) in ss else pd.Series(dtype=float)
        cash_now = float(cash[cash.index <= last["date"]].iloc[-1]) if len(cash) else float("nan")
        rows.append({**last.to_dict(), "name": spec["name"], "pct": percentile(g["invoice_spread"],
                     last["invoice_spread"]), "cash_tenor": spec["cash"], "cash_ss": cash_now,
                     "gap": last["invoice_spread"] - cash_now})
    return pd.DataFrame(rows)
