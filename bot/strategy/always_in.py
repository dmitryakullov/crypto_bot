"""'Always in position' - essentially buy & hold expressed as a strategy.

On its own it is useless, but together with a regime filter it shows the pure effect of the filter:
for example, always_in + ma_regime = "hold while BTC is above its 200-day average".
"""

import pandas as pd


def signals(candles: pd.DataFrame) -> pd.Series:
    return pd.Series(1, index=candles.index, dtype=int)


def label(params: dict) -> str:
    return "—"
