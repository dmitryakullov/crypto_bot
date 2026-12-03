"""Shared helpers for tests."""

import numpy as np
import pandas as pd
import pytest


def build_candles(opens, highs, lows, closes, start="2021-01-01", freq="1D"):
    """A small DataFrame of candles in the bot.data.load_candles format (UTC index)."""
    index = pd.date_range(start, periods=len(closes), freq=freq, tz="UTC", name="time")
    df = pd.DataFrame({
        "timestamp": ((index - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta("1ms")).to_numpy(),
        "open": np.asarray(opens, dtype=float),
        "high": np.asarray(highs, dtype=float),
        "low": np.asarray(lows, dtype=float),
        "close": np.asarray(closes, dtype=float),
        "volume": 1.0,
    }, index=index)
    return df


def random_candles(n, seed=0, start="2021-01-01", freq="1D"):
    """A random walk with correct open/high/low/close."""
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.02, n)))
    open_ = np.concatenate([[100.0], close[:-1]]) * np.exp(rng.normal(0, 0.005, n))
    high = np.maximum(open_, close) * (1 + rng.uniform(0, 0.01, n))
    low = np.minimum(open_, close) * (1 - rng.uniform(0, 0.01, n))
    return build_candles(open_, high, low, close, start=start, freq=freq)


@pytest.fixture
def make_candles():
    return build_candles


@pytest.fixture
def make_random_candles():
    return random_candles
