# EGB Swap Spreads

Analytics on euro government bonds against swaps. It tracks the German, French, Italian and Spanish curves against the EUR swap curve, measures every Bund against swaps bond by bond, prices Bund futures against swaps, and computes what it costs to hold a bond against a swap, financed in repo or through a total return swap. Everything comes from free public data, with an interactive Streamlit dashboard. It is the companion of [Bund Basis](https://github.com/TahaAghlotat29/Bund_basis), which looks at futures against repo.

The core metric is the **swap spread** = swap rate − government yield at the same tenor, in bp. Positive: the bond yields less than swaps and trades rich.

## Method

Each spread is read as a percentile of its own history since 2018, so a 10Y BTP at −60 bp and a 10Y Bund at +5 bp sit on the same rich/cheap scale. Between two countries the swap leg cancels: the OAT-Bund spread is exactly the Bund swap spread minus the French one, so every move splits into a Bund leg and a country leg. For Bunds, the swap curve is bootstrapped daily from par swaps and 6M Euribor, and each bond gets its matched-maturity spread, par-par asset swap and z-spread. A Nelson-Siegel curve of z-spreads gives each bond's rich/cheap against its neighbours, read as a z-score against its own history. Green Bunds are compared with their conventional twin. For futures, the yield of the CTD at the futures price is set against the forward swap to its maturity: the invoice spread. A funded asset swap earns −swap spread + (6M Euribor − repo), and a TRS beats repo financing as long as its spread is below repo − €STR.

## Findings

**The Bund swap spread tells the story of German collateral.** The 10Y spread peaked at +106 bp in October 2022, when Bunds were scarce, and fell to −22 bp in March 2025 as quantitative tightening and heavy issuance returned bonds to the market. It stands at +9 bp, in the bottom quarter of its history, with German repo at +5 bp over €STR, the 98th percentile. In levels the two move together (rank correlation −0.83 over 56 maintenance periods), but period to period the link is not significant (−0.14 against ±0.27): a shared slow trend, not a short-term driver.

**France is the outlier.** Its 10Y swap spread reached −162 bp in October 2026, the cheapest since 2018, and is −121 bp today, at the 2nd percentile on every tenor. The OAT has traded wider to Bunds than the BTP since October 2025, by 27 bp today. Over the past year the OAT-Bund spread widened by 58 bp, 54 of them from the French leg: a French repricing, not a Bund move. Italy went the other way, from −270 bp in November 2018 to −94 bp.

**The German curve is smooth to about 3 bp.** Some gaps are structural, which is why rich/cheap is ranked on the z-score: the 2.20% Oct-30 traded 1.7 bp cheap for most of its life and is now flat to the curve, a z-score of +3.2. Bonds in the Bund delivery basket trade 1.6 bp rich on average, the Bobl basket 1.3 bp cheap: a futures-demand premium for the Bund only. Every Green Bund trades rich to its twin, but the greenium has shrunk from 2 to 3 bp in 2022-2023 to under 1 bp since 2024.

**Futures price their CTD in line with cash.** The invoice spread differs from the cash swap spread by 1 bp on average for the Bobl, 2 bp for the Schatz and Bund, and 7 bp for the Buxl, whose CTD is shorter than the 30Y benchmark. Today the Schatz trades 8 bp rich to cash, at the 93rd percentile of that gap.

**Funding ranks countries through repo, not Euribor.** The Euribor − repo leg is worth about 50 bp in every country, but it mostly prices expected ECB moves. Repo over €STR, also the TRS breakeven, is 5 bp for Germany, 6 bp for Spain and 8 bp for France and Italy.

## Data

Free public sources only: Investing.com daily swap rates, benchmark yields and German futures, Bundesbank daily prices of listed Federal securities (noon fixing, one Excel file per month), Eurex deliverables, conversion factors and delivery history, and the ECB for €STR, monthly 6M Euribor, MMSR repo per country and Eurosystem securities lending. Bunds are priced at noon and swaps at the close, so bond analysis rests on gaps to the curve rather than levels. Bobl contracts before mid-2025 mix two contracts on Investing.com and are left out. The swap curve has no quote between 6M Euribor and 2Y, so short bonds get spreads but no rich/cheap.

## Project layout

```
spreads/               core library
├── markets.py         countries, tenors, Eurex futures specs
├── dates.py           delivery and last trading days
├── bonds.py           accrued interest, price-yield, conversion factor, DV01
├── curves.py          swap spreads, percentiles, Bund and country legs
├── bunds.py           swap bootstrap, asset swap, z-spread, Nelson-Siegel rich/cheap, greenium
├── futures.py         CTD, implied repo, invoice spreads
├── funding.py         repo per country, carry, TRS breakeven, collateral regime
├── database.py        SQLite build and query
└── data/              Investing, Bundesbank, ECB and Eurex loaders
dashboard/
├── theme.py           palette, Plotly layout, CSS
├── charts.py          Plotly figures
└── data.py            cached computations
scripts/
├── import_investing.py  merge Investing downloads into one file per series
├── update_data.py     ECB download and database rebuild
└── validate.py        every check behind the numbers
tests/                 pricing (pure), data validation against Eurex and the Bundesbank
app.py                 Streamlit entry point
```

## Dashboard

Link: https://egbswapspreads.streamlit.app/

```bash
uv run streamlit run app.py
```
