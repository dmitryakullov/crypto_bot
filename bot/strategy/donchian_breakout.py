"""Donchian channel breakout.

Entry: close above the high of the previous `entry_period` candles (breakout upward).
Exit: close below the low of the previous `exit_period` candles (the trend broke).
The state is kept between signals. The current candle is not part of the channel (shift(1)).
"""

import numpy as np
import pandas as pd


def _check(entry_period, exit_period) -> None:
    for name, value in (("entry_period", entry_period), ("exit_period", exit_period)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(
                f"donchian_breakout: {name} must be an integer >= 1, got {value!r}")


def signals(candles: pd.DataFrame, *, entry_period: int, exit_period: int) -> pd.Series:
    _check(entry_period, exit_period)
    close = candles["close"].to_numpy(dtype=float)
    upper = candles["high"].rolling(entry_period).max().shift(1).to_numpy(dtype=float)
    lower = candles["low"].rolling(exit_period).min().shift(1).to_numpy(dtype=float)

    out = np.zeros(len(close), dtype=int)
    state = 0
    for i in range(len(close)):
        if state == 0 and not np.isnan(upper[i]) and close[i] > upper[i]:
            state = 1
        elif state == 1 and not np.isnan(lower[i]) and close[i] < lower[i]:
            state = 0
        out[i] = state
    return pd.Series(out, index=candles.index)


def label(params: dict) -> str:
    return f"{params['entry_period']}/{params['exit_period']}"
