"""Is there enough movement in the quiet hours (03-07 UTC) to trade a sideways market, and does price revert.

Run from the project root (1h candles needed: python -m bot download):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/quiet_hours_range.py
Conclusions are in docs/research/intraday_seasonality.md, section "Checking the idea".
"""

from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parents[2] / "data" / "binance" / "1h"
START = "2023-01-01"
QUIET = [3, 4, 5, 6]
BUSY = [13, 14, 15, 16]
COST = 0.3  # % per entry+exit: fee 0.1%×2 + slippage 0.05%×2


def report(symbol: str) -> None:
    df = pd.read_csv(DATA / f"{symbol}-USDT.csv")
    df.index = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    df = df.sort_index().loc[START:]
    ret = np.log(df["close"] / df["open"]) * 100
    rng = (df["high"] / df["low"] - 1) * 100
    hour = df.index.hour
    print(f"\n=== {symbol} 1h, from {START}; round-trip costs {COST}% ===")
    for name, hours in (("quiet 03-06", QUIET), ("busy 13-16", BUSY), ("all hours", list(range(24)))):
        m = np.isin(hour, hours)
        print(f"{name:13} hourly range: median {rng[m].median():.2f}%  "
              f"hours with range > {COST}%: {(rng[m] > COST).mean():.0%}  "
              f"|hourly result| median {ret[m].abs().median():.2f}%")

    # mean reversion: correlation of an hour's return with the next hour (both in the group)
    nxt = ret.shift(-1)
    next_hour = (df.index + pd.Timedelta(hours=1)).hour
    for name, hours in (("quiet", QUIET), ("busy", BUSY)):
        m = np.isin(hour, hours) & np.isin(next_hour, hours) & nxt.notna().to_numpy()
        c = np.corrcoef(ret[m], nxt[m])[0, 1]
        print(f"autocorrelation hour -> next hour ({name}): {c:+.3f}  (n={m.sum()})")

    # the whole quiet block 03:00-06:59: range and open-to-close result
    q = df[np.isin(hour, QUIET)]
    groups = q.groupby(q.index.date)
    full = groups.size() == len(QUIET)
    block_range = ((groups["high"].max() / groups["low"].min() - 1) * 100)[full]
    block_move = ((groups["close"].last() / groups["open"].first() - 1) * 100)[full]
    print(f"block 03-07 UTC: range median {block_range.median():.2f}%, "
          f"|result| median {block_move.abs().median():.2f}%")


if __name__ == "__main__":
    for sym in ("BTC", "ETH"):
        report(sym)
