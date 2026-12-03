"""Registry of strategies.

Each strategy is a module in this folder with two functions:
  signals(candles, **params) -> pd.Series of 0/1 with the same index as candles.
      1 = after this candle closes we want to hold the coin, 0 = we want to be in USDT.
      The value for candle i may be computed ONLY from candles 0..i (no future data).
  label(params) -> short description of the parameters for reports, for example "20/50".
Invalid parameters -> ValueError with a clear text.

The same signals function is used both in the backtest and (later) in the live bot.
"""

import pandas as pd

from bot.strategy import always_in, bb_reversion, donchian_breakout, ema_cross

STRATEGIES = {
    "ema_cross": ema_cross,
    "donchian_breakout": donchian_breakout,
    "always_in": always_in,
    "bb_reversion": bb_reversion,
}


def get_strategy(name: str):
    if name not in STRATEGIES:
        raise ValueError(f"Unknown strategy {name!r}. Available: {sorted(STRATEGIES)}")
    return STRATEGIES[name]


def compute_signals(name: str, candles: pd.DataFrame, params: dict) -> pd.Series:
    """Computes the strategy signals and checks that they are valid."""
    strategy = get_strategy(name)
    try:
        result = strategy.signals(candles, **params)
    except TypeError as e:  # extra or missing parameter
        raise ValueError(f"Invalid parameters of strategy {name}: {e}") from e

    if not isinstance(result, pd.Series) or not result.index.equals(candles.index):
        raise ValueError(f"Strategy {name} returned signals with a different index")
    result = result.fillna(0)  # NaN = "no data for a decision yet" (warm-up) -> out of position
    if not result.isin([0, 1]).all():
        raise ValueError(f"Strategy {name} returned values other than 0 and 1")
    return result.astype(int)


def strategy_label(name: str, params: dict) -> str:
    return get_strategy(name).label(params)
