"""Download ECB data and rebuild the database."""
import argparse

from spreads.data.ecb import SERIES, download
from spreads.data.investing import RAW, identify
from spreads.database import DB_PATH, build


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ecb", action="store_true", help="download the ECB datasets first")
    args = parser.parse_args()

    if args.ecb:
        for name in (*SERIES, "lending"):
            print(f"{name} saved to {download(name)}")

    unknown = [p.name for p in RAW.glob("*.csv") if identify(p) is None]
    for name in unknown:
        print(f"  not recognised, ignored: {name}")

    DB_PATH.unlink(missing_ok=True)
    for table, n in build().items():
        print(f"  {table:<13}{n:>7} rows")
    print(f"Database written to {DB_PATH}")


if __name__ == "__main__":
    main()
