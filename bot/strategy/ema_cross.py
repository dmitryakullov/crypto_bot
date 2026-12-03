"""Exponential moving average (EMA) crossover.

We hold the coin while the fast EMA is above the slow one (uptrend), otherwise we sit in USDT.
The first `slow` candles are warm-up: the averages have not settled yet, signal 0.
"""

import pandas as pd


def _check(fast, slow) -> None:
    for name, value in (("fast", fast), ("slow", slow)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"ema_cross: {name} must be an integer >= 1, got {value!r}")
    if fast >= slow:
        raise ValueError(f"ema_cross: fast ({fast}) must be less than slow ({slow})")


def signals(candles: pd.DataFrame, *, fast: int, slow: int) -> pd.Series:
    _check(fast, slow)
    close = candles["close"]
    # adjust=False: EMA is computed recursively from past values only
    ema_fast = close.ewm(span=fast, adjust=False).mean()
    ema_slow = close.ewm(span=slow, adjust=False).mean()
    result = (ema_fast > ema_slow).astype(int)
    result.iloc[:slow] = 0  # warm-up
    return result


def label(params: dict) -> str:
    return f"{params['fast']}/{params['slow']}"
