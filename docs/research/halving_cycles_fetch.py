"""Download daily BTC/USD history from Bitstamp (from 2011-08-18) in the bot's cache format:
data/bitstamp/1d/BTC-USD.csv (the data/ folder is not in git). Overwrites the whole file.
Needed for docs/research/halving_cycles.md: Binance history starts only in 2017-08,
while the halving cycles need the 2013 peak and the 2015 bottom.

Run from the project root:
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/halving_cycles_fetch.py
"""

from pathlib import Path

import ccxt
import pandas as pd

OUT = Path(__file__).resolve().parents[2] / "data" / "bitstamp" / "1d" / "BTC-USD.csv"
DAY_MS = 24 * 60 * 60 * 1000


def main() -> None:
    ex = ccxt.bitstamp({"enableRateLimit": True})
    since = ex.parse8601("2011-08-01T00:00:00Z")
    rows: list[list] = []
    while True:
        batch = ex.fetch_ohlcv("BTC/USD", "1d", since=since, limit=1000)
        if not batch:
            break
        rows.extend(batch)
        nxt = batch[-1][0] + DAY_MS
        if nxt <= since or len(batch) < 2:
            break
        since = nxt
    df = pd.DataFrame(rows, columns=["timestamp", "open", "high", "low", "close", "volume"])
    df = df.drop_duplicates("timestamp").sort_values("timestamp")
    # the last candle may not be closed yet — drop today's
    today_ms = (pd.Timestamp.now(tz="UTC").normalize() - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(milliseconds=1)
    df = df[df["timestamp"] < today_ms]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False)
    first = pd.to_datetime(df["timestamp"].iloc[0], unit="ms").date()
    last = pd.to_datetime(df["timestamp"].iloc[-1], unit="ms").date()
    gaps = (df["timestamp"].diff().dropna() != DAY_MS).sum()
    print(f"{OUT}: {len(df)} candles, {first} → {last}, gaps: {gaps}")


if __name__ == "__main__":
    main()
