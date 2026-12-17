"""German bond math: accrued, price-yield, conversion factor, DV01."""
from dataclasses import dataclass
from datetime import date

from dateutil.relativedelta import relativedelta

ONE_YEAR = relativedelta(years=1)


@dataclass(frozen=True)
class Bond:
    isin: str
    coupon: float
    maturity: date
    interest_start: date | None = None


def previous_coupon_date(bond: Bond, d: date) -> date:
    years_left = bond.maturity.year - d.year
    c = bond.maturity - relativedelta(years=years_left)
    if c > d:
        c -= ONE_YEAR
    return c


def first_coupon_date(bond: Bond) -> date:
    one_year_after_issue = bond.interest_start + ONE_YEAR
    c = previous_coupon_date(bond, one_year_after_issue)
    return c if c == one_year_after_issue else c + ONE_YEAR


def in_first_period(bond: Bond, d: date) -> bool:
    return bond.interest_start is not None and d < first_coupon_date(bond)


def next_coupon_date(bond: Bond, d: date) -> date:
    if in_first_period(bond, d):
        return first_coupon_date(bond)
    return previous_coupon_date(bond, d) + ONE_YEAR


def accrual_start(bond: Bond, d: date) -> date:
    if in_first_period(bond, d):
        return bond.interest_start
    return previous_coupon_date(bond, d)


def year_fraction(bond: Bond, start: date, end: date) -> float:
    if end <= start:
        return 0.0
    frac = 0.0
    p = previous_coupon_date(bond, start)
    while p < end:
        q = p + ONE_YEAR
        frac += (min(end, q) - max(start, p)).days / (q - p).days
        p = q
    return frac


def accrued_interest(bond: Bond, settle: date) -> float:
    return bond.coupon * year_fraction(bond, accrual_start(bond, settle), settle)


def next_coupon_amount(bond: Bond, d: date) -> float:
    return bond.coupon * year_fraction(bond, accrual_start(bond, d), next_coupon_date(bond, d))


def dirty_price(bond: Bond, settle: date, yield_pct: float) -> float:
    """Annual compounding, ACT/ACT (ICMA)."""
    y = yield_pct / 100
    nc = next_coupon_date(bond, settle)
    f = year_fraction(bond, settle, nc)
    n_after = bond.maturity.year - nc.year

    pv = next_coupon_amount(bond, settle) / (1 + y) ** f
    pv += sum(bond.coupon / (1 + y) ** (f + k) for k in range(1, n_after + 1))
    pv += 100 / (1 + y) ** (f + n_after)
    return pv


def clean_price(bond: Bond, settle: date, yield_pct: float) -> float:
    return dirty_price(bond, settle, yield_pct) - accrued_interest(bond, settle)


def conversion_factor(bond: Bond, delivery: date, notional_coupon: float) -> float:
    return round(clean_price(bond, delivery, notional_coupon) / 100, 6)


def yield_from_clean(bond: Bond, settle: date, clean: float, guess: float = 3.0) -> float:
    target = clean + accrued_interest(bond, settle)
    y = guess
    for _ in range(50):
        p = dirty_price(bond, settle, y)
        slope = (dirty_price(bond, settle, y + 1e-4) - p) / 1e-4
        step = (p - target) / slope
        y -= step
        if abs(step) < 1e-10:
            break
    return y


def dv01(bond: Bond, settle: date, yield_pct: float) -> float:
    """Price gain per 100 for a 1 bp fall in yield."""
    return dirty_price(bond, settle, yield_pct - 0.005) - dirty_price(bond, settle, yield_pct + 0.005)
