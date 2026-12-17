"""ECB: €STR, 6M Euribor, repo per country, securities lending."""
from io import StringIO
from pathlib import Path

import pandas as pd
import requests

from ..markets import COUNTRIES

RAW = Path(__file__).resolve().parents[2] / "data" / "raw" / "ecb"
API = "https://data-api.ecb.europa.eu/service/data"
SERIES = {
    "estr": "EST/B.EU000A2X2A25.WT",
    "euribor6m": "FM/M.U2.EUR.RT.MM.EURIBOR6MD_.HSTA",
    "repo": f"MMSR/B.U2._X.{'+'.join(COUNTRIES)}.S1ZV._Z.T.BO+LE.WR._X.KS._Z._Z.EUR._Z",
}
LENDING_URL = "https://www.ecb.europa.eu/mopo/pdf/SL_daily_history.csv"


def download(name: str, start: str = "2018-01-01") -> Path:
    if name == "lending":
        response = requests.get(LENDING_URL, timeout=60)
    else:
        response = requests.get(f"{API}/{SERIES[name]}", params={"format": "csvdata", "startPeriod": start},
                                timeout=60)
    response.raise_for_status()
    path = RAW / f"{name}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(response.text, encoding="utf-8")
    return path


def load_estr() -> pd.DataFrame:
    raw = pd.read_csv(RAW / "estr.csv")
    return pd.DataFrame({"date": pd.to_datetime(raw["TIME_PERIOD"]).dt.date, "estr": raw["OBS_VALUE"] / 100})


def load_euribor() -> pd.DataFrame:
    raw = pd.read_csv(RAW / "euribor6m.csv")
    return pd.DataFrame({"month": pd.to_datetime(raw["TIME_PERIOD"]).dt.date, "euribor6m": raw["OBS_VALUE"] / 100})


def load_repo() -> pd.DataFrame:
    raw = pd.read_csv(RAW / "repo.csv")
    df = pd.DataFrame({
        "period_end": pd.to_datetime(raw["TIME_PERIOD"]).dt.date,
        "country": raw["COLL_ISSUER_AREA"],
        "rate": raw["OBS_VALUE"] / 100,
    })
    return df.groupby(["period_end", "country"], as_index=False)["rate"].mean()


def load_lending() -> pd.DataFrame:
    text = (RAW / "lending.csv").read_text(encoding="utf-8-sig")
    raw = pd.read_csv(StringIO(text), skiprows=1, header=0)
    raw = raw[raw.iloc[:, 0].astype(str).str.match(r"\d{2}/\d{2}/\d{4}")]
    return pd.DataFrame({
        "date": pd.to_datetime(raw.iloc[:, 0], format="%d/%m/%Y").dt.date,
        "on_loan_bn": raw.iloc[:, 1].astype(float),
        "vs_bonds_bn": raw.iloc[:, 2].astype(float),
        "vs_cash_bn": raw.iloc[:, 3].astype(float),
    }).reset_index(drop=True)
