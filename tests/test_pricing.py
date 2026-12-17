from datetime import date

import numpy as np
import pandas as pd
import pytest

from spreads.bonds import Bond, accrued_interest, clean_price, yield_from_clean
from spreads.curves import interpolate, leg_split, percentile, vs_bund
from spreads.funding import collateral_regime, spearman
from spreads.futures import implied_repo


def test_interpolate_is_linear_and_flat_outside():
    curve = pd.Series([2.0, 3.0], index=[2, 10])
    assert interpolate(curve, 6) == pytest.approx(2.5)
    assert interpolate(curve, 1) == pytest.approx(2.0)
    assert interpolate(curve, 40) == pytest.approx(3.0)


def test_spread_to_bund_splits_into_two_legs():
    idx = [date(2026, 1, 1) + pd.Timedelta(days=i) for i in range(40)]
    rng = np.random.default_rng(1)
    ss = pd.DataFrame({("DE", 10): rng.normal(0, 5, 40).cumsum(), ("IT", 10): rng.normal(-80, 5, 40)}, index=idx)
    v = vs_bund(ss, "IT", 10)
    assert v["spread"].iloc[-1] == pytest.approx(ss[("DE", 10)].iloc[-1] - ss[("IT", 10)].iloc[-1])
    leg = leg_split(ss, 10, 30).iloc[0]
    assert leg["bund_leg"] + leg["country_leg"] == pytest.approx(leg["total"])
    assert leg["total"] == pytest.approx(v["spread"].iloc[-1] - v["spread"].iloc[-31])


def test_yield_round_trip():
    bond = Bond("DE000TEST", 2.6, date(2035, 8, 15))
    clean = clean_price(bond, date(2026, 12, 10), 3.1)
    assert yield_from_clean(bond, date(2026, 12, 10), clean) == pytest.approx(3.1, abs=1e-8)


def test_implied_repo_recovers_the_financing_rate():
    bond = Bond("DE000TEST", 2.5, date(2036, 8, 15))
    settle, delivery, cf = date(2026, 12, 15), date(2027, 3, 10), 0.75
    clean = clean_price(bond, settle, 3.0)
    dirty = clean + accrued_interest(bond, settle)
    forward_dirty = dirty * (1 + 0.02 * (delivery - settle).days / 360)
    futures = (forward_dirty - accrued_interest(bond, delivery)) / cf
    assert implied_repo(bond, clean, settle, delivery, futures, cf) == pytest.approx(0.02, abs=1e-10)


def test_collateral_regime_bands():
    hist = pd.Series(np.arange(100) / 1e4)
    assert collateral_regime(hist)[0] == "ABUNDANT"
    assert collateral_regime(pd.concat([hist, pd.Series([-1.0])]))[0] == "SCARCE"
    assert percentile(hist, 0.0049) == pytest.approx(0.5)


def test_spearman_threshold():
    rho, crit, n = spearman(pd.Series(range(26)), pd.Series(range(26)))
    assert (rho, n) == (pytest.approx(1.0), 26)
    assert crit == pytest.approx(1.96 / 5)


def test_bootstrap_reprices_par_swaps():
    from spreads.bunds import discount, discount_curve
    par = pd.Series([2.5, 2.7, 2.9, 3.0, 3.2], index=[2, 5, 10, 20, 30])
    t, df = discount_curve(par, 2.2)
    for tenor, rate in par.items():
        d = discount(t, df, np.arange(1, tenor + 1, dtype=float))
        assert (1 - d[-1]) / d.sum() * 100 == pytest.approx(rate, abs=1e-9)


def test_bond_on_the_swap_curve_has_zero_spreads():
    from spreads.bunds import cash_flows, discount, discount_curve, par_par, z_spread
    t_grid, df_grid = discount_curve(pd.Series([2.5, 2.8, 3.0, 3.2], index=[2, 5, 10, 30]), 2.2)
    bond, settle = Bond("DE000TEST", 2.6, date(2035, 8, 15)), date(2026, 12, 15)
    t, cf, _ = cash_flows(bond, settle)
    dirty = float((cf * discount(t_grid, df_grid, t)).sum())
    assert z_spread(bond, settle, dirty, t_grid, df_grid) == pytest.approx(0.0, abs=1e-6)
    assert par_par(bond, settle, dirty, t_grid, df_grid) == pytest.approx(0.0, abs=1e-6)
    assert z_spread(bond, settle, dirty + 1, t_grid, df_grid) > 0


def test_green_bund_labels_across_file_formats():
    from spreads.bunds import is_green
    assert is_green("DBR 2.6 05/15/41 G") and is_green("Bund 26 Green") and is_green("BO Green")
    assert not is_green("DBR 2.6 05/15/41 TWIN")
