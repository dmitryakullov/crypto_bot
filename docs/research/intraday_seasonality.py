"""Volatility, volume and mean return by UTC hour and day of week.

Run from the project root (needs 1h candles: python -m bot download):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/intraday_seasonality.py
Conclusions — in docs/research/intraday_seasonality.md.
"""

from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parents[2] / "data" / "binance" / "1h"
START = "2020-01-01"  # since 2020 Binance has no gaps in 1h
PERIODS = {"2020-22": ("2020", "2022"), "2023-24": ("2023", "2024"), "2025-26": ("2025", "2026")}
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def load(symbol: str) -> pd.DataFrame:
    df = pd.read_csv(DATA / f"{symbol}-USDT.csv")
    df.index = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    df = df.sort_index().loc[START:]
    df["logret"] = np.log(df["close"] / df["open"]) * 100  # move within the hour, %
    df["absret"] = df["logret"].abs()
    df["vol_usdt"] = df["volume"] * df["close"]
    return df


def report(symbol: str) -> None:
    df = load(symbol)
    hours = df.index.hour
    rel_vol = df.groupby(hours)["absret"].mean() / df["absret"].mean()
    rel_volume = df.groupby(hours)["vol_usdt"].median() / df["vol_usdt"].median()
    profiles = pd.DataFrame({
        name: (lambda p: p.groupby(p.index.hour)["absret"].mean() / p["absret"].mean())(df.loc[a:b])
        for name, (a, b) in PERIODS.items()})
    g = df.groupby(hours)["logret"]
    tstat = g.mean() / (g.std() / np.sqrt(g.count()))

    print(f"\n===== {symbol} (from {START}), relative to the average hour =====")
    print("hour UTC | volat. | volume | " + " | ".join(PERIODS) + " | mean ret.% | t")
    for h in range(24):
        cells = " | ".join(f"{profiles.loc[h, name]:5.2f}  " for name in PERIODS)
        print(f"  {h:02d}    | {rel_vol[h]:5.2f}  | {rel_volume[h]:5.2f} | {cells} | "
              f"{g.mean()[h]:+.4f}    | {tstat[h]:+.1f}")
    print("correlation of volatility profiles between periods:")
    print(profiles.corr().round(2).to_string())

    days = df.index.day_of_week
    dv = df.groupby(days)["absret"].mean() / df["absret"].mean()
    dq = df.groupby(days)["vol_usdt"].median() / df["vol_usdt"].median()
    print("days of the week (volat. / volume):",
          "  ".join(f"{DAY_NAMES[d]} {dv[d]:.2f}/{dq[d]:.2f}" for d in range(7)))


if __name__ == "__main__":
    for sym in ("BTC", "ETH"):
        report(sym)
