"""Download the full history of the Crypto Fear & Greed Index (alternative.me, public API, no key)
into data/feargreed/fng.csv (the data/ folder is not in git). A repeat run overwrites the whole file.

Run from the project root:
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/fear_greed_fetch.py
"""

import json
import urllib.request
from pathlib import Path

import pandas as pd

URL = "https://api.alternative.me/fng/?limit=0&format=json"
OUT = Path(__file__).resolve().parents[2] / "data" / "feargreed" / "fng.csv"


def main() -> None:
    req = urllib.request.Request(URL, headers={"User-Agent": "python-research-client"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        rows = json.load(resp)["data"]
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["timestamp"].astype(int), unit="s", utc=True)
    df["value"] = df["value"].astype(int)
    df = df[["date", "value", "value_classification"]].sort_values("date").drop_duplicates("date")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False)
    gaps = df["date"].diff().dt.days
    print(f"{OUT}: rows {len(df)}, from {df.date.min():%Y-%m-%d} to {df.date.max():%Y-%m-%d}, "
          f"day gaps {int((gaps > 1).sum())}")


if __name__ == "__main__":
    main()
