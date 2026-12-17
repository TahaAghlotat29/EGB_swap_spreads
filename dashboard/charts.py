from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from dashboard.theme import AMBER, BLUE, DIVERGING, GREEN, MUTED, SERIES, SURFACE, TEXT, range_buttons, style
from spreads.markets import COUNTRIES, FUTURES, TENORS

RING = {"color": SURFACE, "width": 2}
COUNTRY_COLOR = dict(zip(COUNTRIES, SERIES, strict=True))
TENOR_COLOR = dict(zip(TENORS, SERIES, strict=True))
BP = "bp"


def _zero(fig: go.Figure, **kw) -> None:
    fig.add_hline(y=0, line={"color": MUTED, "width": 1}, **kw)


def bond_label(coupon: float, maturity) -> str:
    return f"{coupon:.2f}% {maturity:%b-%y}"


def rich_cheap_map(board: pd.DataFrame) -> go.Figure:
    pct = board.pivot(index="country", columns="tenor", values="pct").reindex(list(COUNTRIES)[::-1])
    lvl = board.pivot(index="country", columns="tenor", values="level").reindex(pct.index)
    chg = board.pivot(index="country", columns="tenor", values="change").reindex(pct.index)
    text = [[f"{lv:+.0f}<br><span style='font-size:10px'>P{p * 100:.0f}</span>" if pd.notna(lv) else ""
             for lv, p in zip(lr, pr, strict=True)] for lr, pr in zip(lvl.to_numpy(), pct.to_numpy(), strict=True)]
    fig = go.Figure(go.Heatmap(
        z=pct.to_numpy() * 100, x=[f"{t}Y" for t in pct.columns], y=[COUNTRIES[c] for c in pct.index],
        zmin=0, zmax=100, colorscale=DIVERGING, xgap=3, ygap=3, text=text, texttemplate="%{text}",
        textfont={"size": 13, "color": TEXT},
        customdata=np.dstack([lvl.to_numpy(), chg.to_numpy()]),
        colorbar={"title": {"text": "Percentile", "font": {"size": 10, "color": MUTED}}, "thickness": 10,
                  "tickvals": [0, 50, 100], "ticktext": ["cheap", "median", "rich"], "tickfont": {"size": 10}},
        hovertemplate="%{y} %{x}<br>swap spread %{customdata[0]:+.1f} bp<br>1M %{customdata[1]:+.1f} bp"
                      "<br>P%{z:.0f}<extra></extra>",
    ))
    fig.update_xaxes(showspikes=False, side="top")
    fig.update_yaxes(showspikes=False)
    return style(fig, "SWAP SPREAD, BP, AND PERCENTILE SINCE 2018", 360, unified=False)


def carry_vs_cheapness(board: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    for c in COUNTRIES:
        g = board[board["country"] == c]
        fig.add_trace(go.Scatter(
            x=g["pct"] * 100, y=g["carry"], mode="markers+text", name=COUNTRIES[c],
            text=[f"{t}Y" for t in g["tenor"]], textposition="top center", textfont={"size": 10, "color": TEXT},
            marker={"size": 13, "color": COUNTRY_COLOR[c], "line": RING},
            customdata=np.column_stack([g["tenor"], g["level"], g["euribor_repo"]]),
            hovertemplate=f"{COUNTRIES[c]} " + "%{customdata[0]}Y<br>carry %{y:+.0f} bp/yr"
                          "<br>swap spread %{customdata[1]:+.0f} bp, Euribor - repo %{customdata[2]:+.0f} bp"
                          "<br>P%{x:.0f}<extra></extra>",
        ))
    fig.add_vline(x=50, line={"color": MUTED, "width": 1, "dash": "dot"})
    fig.update_xaxes(title_text="Swap spread percentile (low = cheap)", range=[-5, 105], showspikes=False)
    fig.update_yaxes(title_text="Funded carry, bp/yr", showspikes=False)
    return style(fig, "ASSET SWAP CARRY VS CHEAPNESS", 360, unified=False)


def spreads_history(ss: pd.DataFrame, tenor: int) -> go.Figure:
    fig = go.Figure()
    for c in COUNTRIES:
        if (c, tenor) not in ss:
            continue
        s = ss[(c, tenor)].dropna()
        fig.add_trace(go.Scatter(x=s.index, y=s, name=COUNTRIES[c], line={"color": COUNTRY_COLOR[c], "width": 2},
                                 hovertemplate=f"{COUNTRIES[c]} " + "%{y:+.1f} bp<extra></extra>"))
    _zero(fig)
    fig.update_yaxes(title_text="Swap - yield, bp")
    return style(range_buttons(fig), f"{tenor}Y SWAP SPREADS", 380)


def country_history(ss: pd.DataFrame, country: str) -> go.Figure:
    fig = go.Figure()
    for t in TENORS:
        if (country, t) not in ss:
            continue
        s = ss[(country, t)].dropna()
        fig.add_trace(go.Scatter(x=s.index, y=s, name=f"{t}Y", line={"color": TENOR_COLOR[t], "width": 2},
                                 hovertemplate=f"{t}Y " + "%{y:+.1f} bp<extra></extra>"))
    _zero(fig)
    fig.update_yaxes(title_text="Swap - yield, bp")
    return style(range_buttons(fig), f"{COUNTRIES[country].upper()}: SWAP SPREADS BY TENOR", 400)


def spread_curve(curve: pd.DataFrame, country: str) -> go.Figure:
    fig = go.Figure()
    styles = {"today": (TEXT, 2.5, "solid"), "1M ago": (GREEN, 2, "dash"), "3M ago": (AMBER, 2, "dash"),
              "1Y ago": (BLUE, 2, "dot")}
    x = [f"{t}Y" for t in curve.index]
    for label, (color, width, dash) in styles.items():
        if label not in curve:
            continue
        fig.add_trace(go.Scatter(x=x, y=curve[label], name=label, mode="lines+markers",
                                 line={"color": color, "width": width, "dash": dash},
                                 marker={"size": 8, "color": color, "line": RING},
                                 hovertemplate=f"{label} " + "%{y:+.1f} bp<extra></extra>"))
    _zero(fig)
    fig.update_yaxes(title_text=BP)
    return style(fig, f"{COUNTRIES[country].upper()}: SWAP SPREAD CURVE", 400)


RICH, CHEAP = BLUE, AMBER


def _with_gaps(s: pd.DataFrame, days: int = 7) -> pd.DataFrame:
    idx = pd.to_datetime(pd.Series(s.index))
    breaks = idx[idx.diff().dt.days > days]
    filler = pd.DataFrame(index=[(b - pd.Timedelta(days=1)).date() for b in breaks], columns=s.columns, dtype=float)
    return pd.concat([s, filler]).sort_index()


def bund_curve(latest: pd.DataFrame, min_years: float) -> go.Figure:
    fig = go.Figure()
    curve = latest.sort_values("years")
    fig.add_trace(go.Scatter(x=curve["years"], y=curve["fitted"], mode="lines", name="Fitted curve",
                             line={"color": MUTED, "width": 2}, hoverinfo="skip"))
    for green, name, color in ((False, "Conventional", GREEN), (True, "Green Bund", BLUE)):
        g = latest[latest["green"] == green]
        short = g["years"] < min_years
        fig.add_trace(go.Scatter(
            x=g["years"], y=g["z_spread"], mode="markers", name=name,
            marker={"size": 9, "color": [MUTED if s else color for s in short], "line": RING},
            customdata=np.column_stack([g["bond"], g["rich_cheap"].fillna(np.nan), g["z"], g["asw"], g["matched"]]),
            hovertemplate="%{customdata[0]}<br>z-spread %{y:+.1f} bp, par-par %{customdata[3]:+.1f}, "
                          "matched %{customdata[4]:+.1f}<br>vs curve %{customdata[1]:+.1f} bp, z %{customdata[2]:+.1f}"
                          "<extra></extra>",
        ))
    _zero(fig)
    fig.update_xaxes(title_text="Years to maturity", showspikes=False)
    fig.update_yaxes(title_text="Z-spread to swaps, bp (positive = rich)", showspikes=False)
    return style(fig, "BUNDS AGAINST THE SWAP CURVE", 420, unified=False)


def rich_cheap_bars(ranked: pd.DataFrame) -> go.Figure:
    r = ranked.sort_values("years")
    fig = go.Figure(go.Bar(
        x=r["bond"], y=r["rich_cheap"],
        marker={"color": [RICH if v > 0 else CHEAP for v in r["rich_cheap"]], "line": RING, "cornerradius": 3},
        customdata=r["z"], hovertemplate="%{x}<br>%{y:+.1f} bp vs curve, z %{customdata:+.1f}<extra></extra>",
    ))
    _zero(fig)
    fig.update_xaxes(showspikes=False, tickangle=-60, tickfont={"size": 9})
    fig.update_yaxes(title_text="Z-spread - fitted curve, bp", showspikes=False)
    return style(fig, "RICH / CHEAP AGAINST THE CURVE", 420, unified=False)


def bond_history(h: pd.DataFrame, label: str) -> go.Figure:
    h = _with_gaps(h.set_index("date")[["z_spread", "fitted", "rich_cheap"]])
    rc = h["rich_cheap"]
    mean, sd = rc.mean(), rc.std()
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08, row_heights=[0.55, 0.45],
                        subplot_titles=[f"{label}: z-spread and fitted curve, bp", "Gap to the curve, bp"])
    fig.add_trace(go.Scatter(x=h.index, y=h["z_spread"], name="Bond", line={"color": GREEN, "width": 2},
                             hovertemplate="bond %{y:+.1f} bp<extra></extra>"), row=1, col=1)
    fig.add_trace(go.Scatter(x=h.index, y=h["fitted"], name="Curve", line={"color": MUTED, "width": 1.5},
                             hovertemplate="curve %{y:+.1f} bp<extra></extra>"), row=1, col=1)
    fig.add_trace(go.Scatter(x=h.index, y=rc, name="Gap", line={"color": TEXT, "width": 1.5}, showlegend=False,
                             hovertemplate="gap %{y:+.1f} bp<extra></extra>"), row=2, col=1)
    for k in (-2, 2):
        fig.add_hline(y=mean + k * sd, line={"color": RICH if k > 0 else CHEAP, "width": 1, "dash": "dot"},
                      row=2, col=1)
    fig.add_hline(y=mean, line={"color": MUTED, "width": 1}, row=2, col=1)
    fig.update_annotations(font={"color": MUTED, "size": 10})
    return style(fig, "BOND HISTORY", 480)


def greenium_bars(now: pd.DataFrame, hist: pd.DataFrame) -> go.Figure:
    avg = hist.groupby("bond")["greenium"].mean()
    n = now.sort_values("maturity")
    fig = go.Figure()
    fig.add_trace(go.Bar(x=n["bond"], y=n["greenium"], name="Today", marker={"color": BLUE, "line": RING,
                         "cornerradius": 3}, hovertemplate="%{x}<br>today %{y:+.2f} bp<extra></extra>"))
    fig.add_trace(go.Scatter(x=n["bond"], y=avg.reindex(n["bond"]), mode="markers", name="Average since 2022",
                             marker={"symbol": "diamond", "size": 11, "color": TEXT, "line": RING},
                             hovertemplate="%{x}<br>average %{y:+.2f} bp<extra></extra>"))
    _zero(fig)
    fig.update_xaxes(showspikes=False)
    fig.update_yaxes(title_text="Green - twin z-spread, bp", showspikes=False)
    return style(fig, "GREENIUM: GREEN BUND VS CONVENTIONAL TWIN", 420, unified=False)


def spreads_to_bund(spreads: pd.DataFrame, tenor: int) -> go.Figure:
    fig = go.Figure()
    for c in spreads:
        s = spreads[c].dropna()
        fig.add_trace(go.Scatter(x=s.index, y=s, name=f"{COUNTRIES[c]} - Germany",
                                 line={"color": COUNTRY_COLOR[c], "width": 2},
                                 hovertemplate=f"{COUNTRIES[c]} " + "%{y:+.1f} bp<extra></extra>"))
    fig.update_yaxes(title_text="Yield spread to Germany, bp")
    return style(range_buttons(fig), f"{tenor}Y SPREAD TO BUNDS", 380)


def leg_bars(legs: pd.DataFrame) -> go.Figure:
    fig = make_subplots(rows=1, cols=legs["window"].nunique(), subplot_titles=list(legs["window"].unique()),
                        shared_yaxes=True, horizontal_spacing=0.04)
    for i, (w, g) in enumerate(legs.groupby("window", sort=False), start=1):
        names = [COUNTRIES[c] for c in g["country"]]
        fig.add_trace(go.Bar(x=names, y=g["bund_leg"], name="Bund leg", marker={"color": GREEN, "line": RING},
                             showlegend=i == 1, legendgroup="b",
                             hovertemplate="%{x} " + w + "<br>Bund leg %{y:+.1f} bp<extra></extra>"), row=1, col=i)
        fig.add_trace(go.Bar(x=names, y=g["country_leg"], name="Country leg", marker={"color": AMBER, "line": RING},
                             showlegend=i == 1, legendgroup="c",
                             hovertemplate="%{x} " + w + "<br>Country leg %{y:+.1f} bp<extra></extra>"), row=1, col=i)
        fig.add_trace(go.Scatter(x=names, y=g["total"], mode="markers", name="Spread change",
                                 marker={"symbol": "diamond", "size": 11, "color": TEXT, "line": RING},
                                 showlegend=i == 1, legendgroup="t",
                                 hovertemplate="%{x} " + w + "<br>spread %{y:+.1f} bp<extra></extra>"), row=1, col=i)
        fig.add_hline(y=0, line={"color": MUTED, "width": 1}, row=1, col=i)
    fig.update_layout(barmode="relative")
    fig.update_xaxes(showspikes=False)
    fig.update_yaxes(showspikes=False)
    fig.update_yaxes(title_text="Change in spread to Germany, bp", row=1, col=1)
    fig.update_annotations(font={"color": MUTED, "size": 10})
    fig = style(fig, "WHO MOVED THE SPREAD: BUND LEG AND COUNTRY LEG", 400, unified=False)
    return fig.update_layout(legend_y=1.1, margin_t=84)


def legs_history(detail: pd.DataFrame, country: str, tenor: int) -> go.Figure:
    fig = go.Figure()
    for col, name, color in (("bund_ss", "Germany", COUNTRY_COLOR["DE"]),
                             ("country_ss", COUNTRIES[country], COUNTRY_COLOR[country])):
        fig.add_trace(go.Scatter(x=detail.index, y=detail[col], name=name, line={"color": color, "width": 2},
                                 hovertemplate=f"{name} " + "%{y:+.1f} bp<extra></extra>"))
    _zero(fig)
    fig.update_yaxes(title_text="Swap - yield, bp")
    return style(range_buttons(fig), f"{tenor}Y: {COUNTRIES[country].upper()} AND GERMANY AGAINST SWAPS", 380)


def invoice_history(inv: pd.DataFrame, ss: pd.DataFrame) -> go.Figure:
    names = [f"{v['name']} vs {v['cash']}Y cash" for v in FUTURES.values()]
    fig = make_subplots(rows=2, cols=2, subplot_titles=names, vertical_spacing=0.14, horizontal_spacing=0.07)
    for i, (product, spec) in enumerate(FUTURES.items()):
        r, c = divmod(i, 2)
        g = inv[inv["product"] == product].set_index("date")
        if g.empty:
            continue
        start = g.index.min()
        cash = ss[("DE", spec["cash"])].dropna() if ("DE", spec["cash"]) in ss else pd.Series(dtype=float)
        cash = cash[cash.index >= start]
        fig.add_trace(go.Scatter(x=cash.index, y=cash, name="Cash, same tenor",
                                 line={"color": MUTED, "width": 1.5},
                                 showlegend=i == 0, legendgroup="cash",
                                 hovertemplate="cash %{y:+.1f} bp<extra></extra>"), row=r + 1, col=c + 1)
        for k, (_, seg) in enumerate(g.groupby(["year", "month"])):
            fig.add_trace(go.Scatter(x=seg.index, y=seg["invoice_spread"], mode="lines", name="Invoice spread",
                                     line={"color": GREEN, "width": 2}, showlegend=i == 0 and k == 0,
                                     legendgroup="inv", customdata=np.column_stack(
                                         [[bond_label(a, b) for a, b in zip(seg["coupon"], seg["maturity"],
                                                                             strict=True)], seg["source"]]),
                                     hovertemplate="invoice %{y:+.1f} bp<br>CTD %{customdata[0]}, %{customdata[1]}"
                                                   "<extra></extra>"), row=r + 1, col=c + 1)
        fig.add_hline(y=0, line={"color": MUTED, "width": 1}, row=r + 1, col=c + 1)
    fig.update_yaxes(title_text=BP, col=1)
    fig.update_annotations(font={"color": MUTED, "size": 10})
    fig = style(fig, "INVOICE SPREADS: FORWARD SWAP - FUTURES-IMPLIED YIELD", 640)
    return fig.update_layout(legend_y=1.06, margin_t=84)


def invoice_bars(board: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Bar(x=board["name"], y=board["invoice_spread"], name="Invoice spread",
                         marker={"color": GREEN, "line": RING, "cornerradius": 4},
                         hovertemplate="%{x} invoice %{y:+.1f} bp<extra></extra>"))
    fig.add_trace(go.Bar(x=board["name"], y=board["cash_ss"], name="Cash swap spread",
                         marker={"color": MUTED, "line": RING, "cornerradius": 4},
                         hovertemplate="%{x} cash %{y:+.1f} bp<extra></extra>"))
    _zero(fig)
    fig.update_xaxes(showspikes=False)
    fig.update_yaxes(title_text=BP, showspikes=False)
    return style(fig, "FUTURES VS CASH AGAINST SWAPS, TODAY", 380, unified=False)


def repo_spreads(repo: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    for c in repo:
        fig.add_trace(go.Scatter(x=repo.index, y=repo[c], name=COUNTRIES[c], line_shape="vh",
                                 line={"color": COUNTRY_COLOR[c], "width": 2},
                                 hovertemplate=f"{COUNTRIES[c]} " + "%{y:+.1f} bp<extra></extra>"))
    _zero(fig)
    fig.update_yaxes(title_text="Repo S/N - €STR, bp")
    return style(range_buttons(fig), "REPO VS €STR BY COLLATERAL", 380)


def carry_bars(board: pd.DataFrame, country: str) -> go.Figure:
    g = board[board["country"] == country].sort_values("tenor")
    x = [f"{t}Y" for t in g["tenor"]]
    fig = go.Figure()
    fig.add_trace(go.Bar(x=x, y=-g["level"], name="Yield - swap", marker={"color": BLUE, "line": RING},
                         hovertemplate="%{x} yield - swap %{y:+.1f} bp<extra></extra>"))
    fig.add_trace(go.Bar(x=x, y=g["euribor_repo"], name="Euribor 6M - repo (prices expected hikes)",
                         marker={"color": AMBER, "line": RING},
                         hovertemplate="%{x} Euribor - repo %{y:+.1f} bp<extra></extra>"))
    fig.add_trace(go.Scatter(x=x, y=g["carry"], mode="markers", name="Carry",
                             marker={"symbol": "diamond", "size": 12, "color": TEXT, "line": RING},
                             hovertemplate="%{x} carry %{y:+.1f} bp/yr<extra></extra>"))
    fig.update_layout(barmode="relative")
    _zero(fig)
    fig.update_xaxes(showspikes=False)
    fig.update_yaxes(title_text="bp per year", showspikes=False)
    return style(fig, f"{COUNTRIES[country].upper()}: FUNDED ASSET SWAP CARRY", 380, unified=False)


def regime_panels(reg: pd.DataFrame) -> go.Figure:
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.06,
                        subplot_titles=["10Y Bund swap spread, bp", "German repo - €STR, bp",
                                        "Eurosystem bonds on loan, EUR bn"])
    rows = (("swap_spread", GREEN, "%{y:+.1f} bp"), ("gc_spread", AMBER, "%{y:+.1f} bp"),
            ("lending_bn", BLUE, "€%{y:.1f}bn"))
    for i, (col, color, fmt) in enumerate(rows, start=1):
        s = reg[col].dropna()
        fig.add_trace(go.Scatter(x=s.index, y=s, mode="lines+markers", line={"color": color, "width": 2},
                                 line_shape="vh", marker={"size": 4}, showlegend=False,
                                 hovertemplate=fmt + "<extra></extra>"), row=i, col=1)
    fig.update_annotations(font={"color": MUTED, "size": 10})
    return style(fig, "COLLATERAL REGIME, PER MAINTENANCE PERIOD", 560)

