"""Download the funding history of Binance USDT-M perpetual futures (public data, no keys) for BTC and ETH:
data/funding/binance/<COIN>-USDT.csv (the data/ folder is not in git). Overwrites the files completely.

Research data only (docs/research/funding.md); the bot does not trade futures (decision #3).
Run from the project root:
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/funding_fetch.py
"""

from pathlib import Path

import ccxt
import pandas as pd

OUT = Path(__file__).resolve().parents[2] / "data" / "funding" / "binance"
START = "2019-09-01"


def fetch(ex, symbol: str) -> pd.DataFrame:
    since = ex.parse8601(f"{START}T00:00:00Z")
    rows = []
    while True:
        batch = ex.fetch_funding_rate_history(symbol, since=since, limit=1000)
        if not batch:
            break
        rows += [(b["timestamp"], b["fundingRate"]) for b in batch]
        nxt = batch[-1]["timestamp"] + 1
        if nxt <= since or len(batch) < 2:
            break
        since = nxt
    df = pd.DataFrame(rows, columns=["timestamp", "funding_rate"]).drop_duplicates("timestamp").sort_values("timestamp")
    return df


def main() -> None:
    # no arguments — BTC and ETH; with arguments — those coins (e.g. ADA SOL XRP); --validation — validation coins from the config
    import json
    import sys
    args = sys.argv[1:]
    if args == ["--validation"]:
        cfg = json.loads((OUT.parents[2] / "configs" / "default.json").read_text(encoding="utf-8"))
        coins = [s.split("/")[0] for s in cfg["validation_symbols"]]
    else:
        coins = args or ["BTC", "ETH"]
    ex = ccxt.binanceusdm({"enableRateLimit": True})
    ex.load_markets()
    OUT.mkdir(parents=True, exist_ok=True)
    for coin in coins:
        try:
            df = fetch(ex, f"{coin}/USDT:USDT")
        except Exception as e:  # no futures contract or it was delisted
            print(f"{coin}: no funding history ({type(e).__name__}: {str(e)[:80]})", flush=True)
            continue
        if df.empty:
            print(f"{coin}: funding history is empty", flush=True)
            continue
        df.to_csv(OUT / f"{coin}-USDT.csv", index=False)
        t = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
        gaps = (t.diff() > pd.Timedelta(hours=9)).sum()
        print(f"{coin}: {len(df)} records, {t.iloc[0]:%Y-%m-%d %H:%M} → {t.iloc[-1]:%Y-%m-%d %H:%M}, gaps longer than 9 h: {gaps}",
              flush=True)


if __name__ == "__main__":
    main()
