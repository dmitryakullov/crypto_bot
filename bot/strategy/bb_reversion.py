"""Mean reversion with Bollinger bands (long only, spot).

Average: SMA of closes over `period` candles. Bands: average ± `num_std` × standard deviation
of closes over the same candles (ddof=0, as in Bollinger). All from candles 0..i, no future data.

Entry: close below the lower band (the price "went too far down").
Exit: close at or above the average (the price came back).
The state is kept between signals. For the first `period` candles there are no bands - out of position.
"""

import math

import numpy as np
import pandas as pd


def _check(period, num_std) -> None:
    if isinstance(period, bool) or not isinstance(period, int) or period < 2:
        raise ValueError(f"bb_reversion: period must be an integer >= 2, got {period!r}")
    if (isinstance(num_std, bool) or not isinstance(num_std, (int, float))
            or not math.isfinite(num_std) or not 0 < num_std <= 10):
        raise ValueError(f"bb_reversion: num_std must be a number in (0, 10], got {num_std!r}")


def signals(candles: pd.DataFrame, *, period: int = 20, num_std: float = 2.0) -> pd.Series:
    _check(period, num_std)
    close_s = candles["close"].astype(float)
    mid_s = close_s.rolling(period, min_periods=period).mean()
    std_s = close_s.rolling(period, min_periods=period).std(ddof=0)
    close = close_s.to_numpy()
    mid = mid_s.to_numpy()
    lower = (mid_s - num_std * std_s).to_numpy()

    out = np.zeros(len(close), dtype=int)
    state = 0
    for i in range(len(close)):
        if np.isnan(mid[i]) or np.isnan(close[i]):
            # warm-up or a gap in the data: no bands -> out of position; after a gap we wait for a new entry
            state = 0
            out[i] = 0
            continue
        if state == 0 and close[i] < lower[i]:
            state = 1
        elif state == 1 and close[i] >= mid[i]:
            state = 0
        out[i] = state
    return pd.Series(out, index=candles.index)


def label(params: dict) -> str:
    return f"BB{params.get('period', 20)}/{params.get('num_std', 2.0):g}σ"
