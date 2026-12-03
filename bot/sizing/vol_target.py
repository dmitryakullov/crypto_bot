"""Position size by volatility (vol targeting).

Share of capital in the coin at candle i = min(max_weight, target_vol / σ_i), where σ_i is the annualized
volatility of close returns over the last lookback_days days (candles 0..i, no future data).
While σ is not computed (warm-up) - NaN, which the registry turns into 0 (out of position).
"""

import numpy as np
import pandas as pd

from bot.data import timeframe_to_ms

DAY_MS = 86_400_000
YEAR_MS = 365 * DAY_MS  # crypto trades 24/7


def _check(target_vol, lookback_days, max_weight, timeframe) -> int:
    """Validates the parameters; returns the window length in candles."""
    for name, value in (("target_vol", target_vol), ("max_weight", max_weight)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not np.isfinite(value):
            raise ValueError(f"vol_target: {name} must be a number, got {value!r}")
    if not 0 < target_vol <= 5:
        raise ValueError(f"vol_target: target_vol must be in (0, 5], got {target_vol!r}")
    if not 0 < max_weight <= 1:
        # more than 1 is leverage, forbidden (decision #3)
        raise ValueError(f"vol_target: max_weight must be in (0, 1], got {max_weight!r}")
    if isinstance(lookback_days, bool) or not isinstance(lookback_days, int) or lookback_days < 1:
        raise ValueError(f"vol_target: lookback_days must be an integer >= 1, got {lookback_days!r}")
    step = timeframe_to_ms(timeframe)
    if step > DAY_MS:
        raise ValueError(f"vol_target: timeframe {timeframe} longer than a day is not supported")
    window = lookback_days * DAY_MS // step
    if window < 2:
        raise ValueError("vol_target: the window has fewer than 2 candles, increase lookback_days")
    return window


def weights(candles: pd.DataFrame, *, timeframe: str, target_vol: float = 0.40,
            lookback_days: int = 30, max_weight: float = 1.0) -> pd.Series:
    window = _check(target_vol, lookback_days, max_weight, timeframe)
    returns = candles["close"].pct_change()
    # annualized volatility: std of candle returns x sqrt(candles per year)
    sigma = returns.rolling(window, min_periods=window).std(ddof=1) * np.sqrt(
        YEAR_MS / timeframe_to_ms(timeframe))
    with np.errstate(divide="ignore"):
        w = target_vol / sigma            # σ = 0 -> inf -> clipped to max_weight
    return w.clip(upper=max_weight)       # NaN (warm-up) stays NaN


def label(params: dict) -> str:
    target = params.get("target_vol", 0.40)
    days = params.get("lookback_days", 30)
    text = f"σ-target {target:.0%}, {days}d"
    if params.get("max_weight", 1.0) != 1.0:
        text += f", max {params['max_weight']:.0%}"
    return text
