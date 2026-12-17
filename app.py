"""EGB swap spreads dashboard."""

from __future__ import annotations

import streamlit as st

from dashboard import charts, data
from dashboard.charts import bond_label
from dashboard.theme import CSS, kpi, kpi_row
from spreads import bunds
from spreads.markets import COUNTRIES, FUTURES, TENORS

st.set_page_config(page_title="EGB Swap Spreads", layout="wide")
st.markdown(CSS, unsafe_allow_html=True)

PLOT = {"config": {"displayModeBar": False, "scrollZoom": False}, "theme": None, "width": "stretch"}
FUTURE_AT = {spec["cash"]: code for code, spec in FUTURES.items()}


def show(fig) -> None:
    st.plotly_chart(fig, **PLOT)


def picker(title: str, key: str, options: dict) -> None:
    st.markdown(f"### {title}")
    for value, label in options.items():
        active = st.session_state[key] == value
        if st.button(label, key=f"{key}_{value}", type="primary" if active else "secondary", width="stretch"):
            st.session_state[key] = value
            st.rerun()


def tone(value: float) -> str:
    return "up" if value > 0 else "down" if value < 0 else ""


st.session_state.setdefault("country", "DE")
st.session_state.setdefault("tenor", 10)
with st.sidebar:
    picker("COUNTRY", "country", COUNTRIES)
    picker("TENOR", "tenor", {t: f"{t}Y" for t in TENORS})
country, tenor = st.session_state.country, st.session_state.tenor

data.database()
ss, board, F, inv = data.spreads(), data.board(), data.funding(), data.invoice()
row = board.query("country == @country and tenor == @tenor").iloc[0]
cb = board.query("country == @country").set_index("tenor")["level"]


st.markdown('<div class="hdr"><div class="brand">EGB <span>·</span> SWAP SPREADS</div></div>', unsafe_allow_html=True)

if country == "DE":
    fut = inv["board"].set_index("product").loc[FUTURE_AT[tenor]]
    third = kpi(f"{fut['name']} invoice spread", f"{fut['invoice_spread']:+.0f} bp",
                f"cash {fut['cash_ss']:+.0f}, P{fut['pct'] * 100:.0f}")
else:
    leg = data.cross(tenor)["legs"].query("country == @country and window == '1M'").iloc[0]
    third = kpi(f"{tenor}Y vs Bund", f"{leg['level']:+.0f} bp",
                f"1M {leg['total']:+.0f}: Bund {leg['bund_leg']:+.0f}, own {leg['country_leg']:+.0f}",
                tone(-leg["total"]))

st.markdown(kpi_row([
    kpi(f"{COUNTRIES[country]} {tenor}Y swap spread", f"{row['level']:+.1f} bp",
        f"1M {row['change']:+.1f}, P{row['pct'] * 100:.0f}", tone(row["change"])),
    kpi("Spread curve 2s30s", f"{cb[30] - cb[2]:+.0f} bp", f"2Y {cb[2]:+.0f}, 30Y {cb[30]:+.0f}"),
    third,
    kpi("Funded ASW carry", f"{row['carry']:+.0f} bp/yr", f"Euribor - repo {row['euribor_repo']:+.0f}",
        tone(row["carry"])),
    kpi("TRS breakeven", f"€STR {row['trs_breakeven']:+.0f} bp",
        f"{COUNTRIES[country]} repo, P{row['repo_pct'] * 100:.0f}"),
    kpi("Collateral", F["label"], f"DE repo - €STR {F['gc_now']:+.0f} bp, P{F['pct'] * 100:.0f}",
        {"SCARCE": "no", "ABUNDANT": "ok"}.get(F["label"], "")),
]), unsafe_allow_html=True)

tab_over, tab_curve, tab_bunds, tab_cross, tab_fut, tab_fund = st.tabs(
    ["OVERVIEW", "SWAP SPREADS", "BUNDS", "CROSS-COUNTRY", "FUTURES", "FUNDING"])


with tab_over:
    left, right = st.columns([1, 1])
    with left:
        show(charts.rich_cheap_map(board))
    with right:
        show(charts.carry_vs_cheapness(board))
    show(charts.spreads_history(ss, tenor))


with tab_curve:
    left, right = st.columns([3, 2])
    with left:
        show(charts.country_history(ss, country))
    with right:
        show(charts.spread_curve(data.curve(country), country))
    t = board.query("country == @country").sort_values("tenor")
    st.dataframe(t[["tenor", "level", "change", "pct", "low_1y", "high_1y", "asof"]], hide_index=True,
                 width="stretch", column_config={
                     "tenor": st.column_config.NumberColumn("Tenor", format="%dY"),
                     "level": st.column_config.NumberColumn("Swap spread, bp", format="%+.1f"),
                     "change": st.column_config.NumberColumn("1M change", format="%+.1f"),
                     "pct": st.column_config.NumberColumn("Percentile", format="percent"),
                     "low_1y": st.column_config.NumberColumn("1Y low", format="%+.1f"),
                     "high_1y": st.column_config.NumberColumn("1Y high", format="%+.1f"),
                     "asof": "As of",
                 })


with tab_bunds:
    B = data.bund_view()
    ranked, disp = B["ranked"], B["dispersion"]
    rich, cheap = ranked.loc[ranked["z"].idxmax()], ranked.loc[ranked["z"].idxmin()]
    gn = B["greenium_now"]["greenium"]
    st.markdown(kpi_row([
        kpi("Prices as of", f"{B['asof']:%d %b %Y}", f"{len(B['latest'])} Bunds, Bundesbank noon fixing"),
        kpi("Richest vs history", rich["bond"], f"{rich['rich_cheap']:+.1f} bp vs curve, z {rich['z']:+.1f}", "up"),
        kpi("Cheapest vs history", cheap["bond"], f"{cheap['rich_cheap']:+.1f} bp vs curve, z {cheap['z']:+.1f}",
            "down"),
        kpi("Curve dispersion", f"{disp.iloc[-1]:.1f} bp", f"std of gaps, P{(disp <= disp.iloc[-1]).mean() * 100:.0f}"),
        kpi("Greenium", f"{gn.mean():+.2f} bp", f"average of {len(gn)} green-twin pairs"),
    ]), unsafe_allow_html=True)
    left, right = st.columns(2)
    with left:
        show(charts.bund_curve(B["latest"], bunds.MIN_FIT_YEARS))
    with right:
        show(charts.rich_cheap_bars(ranked))
    options = ranked.sort_values("years")
    default = int(options.reset_index(drop=True)["z"].abs().idxmax())
    pick = st.selectbox("Bond", options["isin"], index=default,
                        format_func=dict(zip(options["isin"], options["bond"], strict=True)).get)
    left, right = st.columns([3, 2])
    with left:
        h = data.bund_spreads().query("isin == @pick")
        show(charts.bond_history(h, options.set_index("isin").loc[pick, "bond"]))
    with right:
        show(charts.greenium_bars(B["greenium_now"], B["greenium"]))
    t = B["latest"].sort_values("years")
    st.dataframe(t[["bond", "isin", "years", "issue_bn", "yield", "matched", "asw", "z_spread", "rich_cheap", "z"]],
                 hide_index=True, width="stretch", column_config={
                     "bond": "Bond", "isin": "ISIN",
                     "years": st.column_config.NumberColumn("Years", format="%.2f"),
                     "issue_bn": st.column_config.NumberColumn("Issue, €bn", format="%.1f"),
                     "yield": st.column_config.NumberColumn("Yield", format="%.3f%%"),
                     "matched": st.column_config.NumberColumn("Matched swap, bp", format="%+.1f"),
                     "asw": st.column_config.NumberColumn("Par-par, bp", format="%+.1f"),
                     "z_spread": st.column_config.NumberColumn("Z-spread, bp", format="%+.1f"),
                     "rich_cheap": st.column_config.NumberColumn("Vs curve, bp", format="%+.1f"),
                     "z": st.column_config.NumberColumn("Z-score", format="%+.1f"),
                 })


with tab_cross:
    X = data.cross(tenor)
    left, right = st.columns([3, 2])
    with left:
        show(charts.spreads_to_bund(X["spreads"], tenor))
    with right:
        show(charts.leg_bars(X["legs"]))
    other = country if country != "DE" else "FR"
    show(charts.legs_history(X["detail"][other], other, tenor))


with tab_fut:
    fb = inv["board"]
    st.markdown(kpi_row([
        kpi(f"{r['name']} invoice spread", f"{r['invoice_spread']:+.1f} bp",
            f"vs cash {r['gap']:+.1f}, P{r['pct'] * 100:.0f}", tone(r["gap"]))
        for _, r in fb.iterrows()
    ]), unsafe_allow_html=True)
    show(charts.invoice_history(inv["history"], ss))
    left, right = st.columns([2, 3])
    with left:
        show(charts.invoice_bars(fb))
    with right:
        t = fb.assign(ctd=[bond_label(c, m) for c, m in zip(fb["coupon"], fb["maturity"], strict=True)],
                      contract=[f"{m:02d}/{y}" for y, m in zip(fb["year"], fb["month"], strict=True)])
        st.dataframe(t[["name", "contract", "ctd", "source", "futures", "cf", "implied_yield", "fwd_swap",
                        "invoice_spread", "cash_ss", "gap"]], hide_index=True, width="stretch", column_config={
            "name": "Future", "contract": "Contract", "ctd": "CTD", "source": "CTD from",
            "futures": st.column_config.NumberColumn("Price", format="%.3f"),
            "cf": st.column_config.NumberColumn("CF", format="%.6f"),
            "implied_yield": st.column_config.NumberColumn("Implied yield", format="%.3f%%"),
            "fwd_swap": st.column_config.NumberColumn("Fwd swap", format="%.3f%%"),
            "invoice_spread": st.column_config.NumberColumn("Invoice, bp", format="%+.1f"),
            "cash_ss": st.column_config.NumberColumn("Cash, bp", format="%+.1f"),
            "gap": st.column_config.NumberColumn("Gap, bp", format="%+.1f"),
        })


with tab_fund:
    stats = []
    for kind, label in (("levels", "levels"), ("changes", "period changes")):
        for name, (rho, crit, n) in F[kind].items():
            stats.append(kpi(f"{name} vs Bund 10Y, {label}", f"{rho:+.2f}",
                             f"significant above ±{crit:.2f}, n={n}", "ok" if abs(rho) > crit else "no"))
    st.markdown(kpi_row(stats), unsafe_allow_html=True)
    left, right = st.columns(2)
    with left:
        show(charts.repo_spreads(F["repo"]))
    with right:
        show(charts.carry_bars(board, country))
    show(charts.regime_panels(F["regime"]))
