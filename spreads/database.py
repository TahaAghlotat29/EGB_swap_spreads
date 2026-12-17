"""SQLite database built from the raw files."""
import sqlite3
from pathlib import Path

import pandas as pd

from .data.bundesbank import load_bundesbank_prices
from .data.ecb import load_estr, load_euribor, load_lending, load_repo
from .data.eurex import load_deliverables, load_deliveries
from .data.investing import load_futures, load_rates

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "egb_spreads.db"
TABLES = ("rates", "bunds", "futures", "deliverables", "deliveries", "estr", "euribor", "repo", "lending")


def build(path: Path = DB_PATH) -> dict[str, int]:
    tables = {
        "rates": load_rates(),
        "bunds": load_bundesbank_prices(),
        "futures": load_futures(),
        "deliverables": load_deliverables(),
        "deliveries": load_deliveries(),
        "estr": load_estr(),
        "euribor": load_euribor(),
        "repo": load_repo(),
        "lending": load_lending(),
    }
    con = sqlite3.connect(path)
    for name, df in tables.items():
        df.to_sql(name, con, if_exists="replace", index=False)
    con.commit()
    con.close()
    return {name: len(df) for name, df in tables.items()}


def is_built(path: Path = DB_PATH) -> bool:
    if not path.exists():
        return False
    con = sqlite3.connect(path)
    names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    con.close()
    return set(TABLES) <= names


def ensure_built(path: Path = DB_PATH) -> None:
    if is_built(path):
        return
    tmp = path.with_suffix(".building")
    tmp.unlink(missing_ok=True)
    build(tmp)
    tmp.replace(path)


def query(sql: str, params: tuple = (), date_columns: tuple = ()) -> pd.DataFrame:
    con = sqlite3.connect(f"{DB_PATH.as_uri()}?mode=ro", uri=True)
    df = pd.read_sql(sql, con, params=params, parse_dates=list(date_columns))
    con.close()
    for col in date_columns:
        df[col] = df[col].dt.date
    return df
