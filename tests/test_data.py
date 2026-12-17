"""Loaders, and the pricing checked against Eurex and the Bundesbank (needs the database)."""
from datetime import date
from pathlib import Path

import pytest

from spreads.bonds import Bond, conversion_factor, yield_from_clean
from spreads.data.eurex import load_issue_dates
from spreads.data.investing import identify, read
from spreads.database import ensure_built, query
from spreads.dates import delivery_date
from spreads.markets import FUTURES


@pytest.fixture(scope="module", autouse=True)
def database():
    ensure_built()


@pytest.mark.parametrize(("name", "expected"), [
    ("EUR 10 Years IRS Interest Rate Swap Historical Data.csv", ("swap", "EUR", 10)),
    ("EUR 2 Years IRS Interest Rate Swap Historical Data (1).csv", ("swap", "EUR", 2)),
    ("EURAB6E25Y Overview.csv", ("swap", "EUR", 25)),
    ("Euro BOBL Futures Historical Data (2).csv", ("futures", "FGBM", 0)),
    ("Euro-Buxl Futures Historical Data.csv", ("futures", "FGBX", 0)),
    ("Germany 10-Year Bond Yield Historical Data.csv", ("yield", "DE", 10)),
    ("Italy 30-Year Bond Yield Historical Data.csv", ("yield", "IT", 30)),
    ("Euro Bund Futures Historical Data.csv", ("futures", "FGBL", 0)),
    ("Euro Schatz Futures Historical Data.csv", ("futures", "FGBS", 0)),
    ("notes.csv", None),
])
def test_identify_investing_files(name, expected):
    assert identify(Path(name)) == expected


def test_read_investing_csv(tmp_path):
    f = tmp_path / "x.csv"
    f.write_text('"Date","Price","Open","High","Low","Change %"\n'
                 '"12/11/2026","2.715","2.700","2.730","2.690","0.50%"\n'
                 '"12/10/2026","2.701","2.690","2.710","2.680","-0.10%"\n', encoding="utf-8")
    df = read(f)
    assert list(df["date"]) == [date(2026, 12, 10), date(2026, 12, 11)]
    assert df["close"].iloc[-1] == pytest.approx(2.715)
    assert df["in_range"].all()


def test_every_conversion_factor_matches_eurex():
    issue = load_issue_dates()
    for r in query("SELECT * FROM deliverables", date_columns=("maturity",)).itertuples():
        bond = Bond(r.isin, r.coupon, r.maturity, issue.get(r.isin))
        cf = conversion_factor(bond, delivery_date(r.year, r.month), FUTURES[r.product]["notional_coupon"])
        assert cf == pytest.approx(r.eurex_cf, abs=1e-6), r.isin


def test_yields_match_the_bundesbank_beyond_one_year():
    issue = load_issue_dates()
    px = query("SELECT * FROM bunds", date_columns=("maturity", "settle"))
    px = px[[(m - s).days > 366 for m, s in zip(px["maturity"], px["settle"], strict=True)]]
    errors = [abs(yield_from_clean(Bond(r.isin, float(r.coupon), r.maturity, issue.get(r.isin)), r.settle, r.clean)
                  - r.yield_) * 100 for r in px.sample(2000, random_state=0).itertuples()]
    assert sorted(errors)[int(0.99 * len(errors))] < 1.0
