"""Download the aggressive-buy volume (taker buy base volume) from Binance spot 4h candles — public API, no keys.
Files: data/binance_taker/4h/<COIN>-USDT.csv (timestamp, volume, taker_buy); the data/ folder is not in git. Overwrites entirely.
Coins: BTC, ETH and the validation coins from the config. Only for the study docs/research/taker_share.md.

Run from the project root:
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/taker_fetch.py
"""

import json
from pathlib import Path

import ccxt
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "binance_taker" / "4h"
START_MS = 1502928000000          # 2017-08-17
STEP_MS = 4 * 3600 * 1000


def fetch(ex, market_id: str) -> pd.DataFrame:
    since, rows = START_MS, []
    while True:
        batch = ex.public_get_klines({"symbol": market_id, "interval": "4h", "startTime": since, "limit": 1000})
        if not batch:
            break
        rows += [(int(b[0]), float(b[5]), float(b[9])) for b in batch]
        nxt = int(batch[-1][0]) + STEP_MS
        if nxt <= since or len(batch) < 1000:
            break
        since = nxt
    return pd.DataFrame(rows, columns=["timestamp", "volume", "taker_buy"]).drop_duplicates("timestamp")


def main() -> None:
    cfg = json.loads((ROOT / "configs" / "default.json").read_text(encoding="utf-8"))
    coins = ["BTC", "ETH"] + [s.split("/")[0] for s in cfg["validation_symbols"]]
    ex = ccxt.binance({"enableRateLimit": True})
    OUT.mkdir(parents=True, exist_ok=True)
    for coin in coins:
        try:
            df = fetch(ex, f"{coin}USDT")
        except Exception as e:  # the pair was delisted and its history is unavailable
            print(f"{coin}: error ({type(e).__name__}: {str(e)[:80]})", flush=True)
            continue
        if df.empty:
            print(f"{coin}: empty", flush=True)
            continue
        df.to_csv(OUT / f"{coin}-USDT.csv", index=False)
        t = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
        share = df["taker_buy"].sum() / df["volume"].sum()
        print(f"{coin}: {len(df)} candles, {t.iloc[0]:%Y-%m-%d} → {t.iloc[-1]:%Y-%m-%d}, average aggressive-buy share {share:.3f}",
              flush=True)


if __name__ == "__main__":
    main()
