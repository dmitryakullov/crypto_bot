"""Market regime filters (decision #19).

A filter is applied on top of the strategy signals: final signal = signal AND filter.
Each filter is a module with these functions:
  mask(candles, *, timeframe, load_daily, **params) -> pd.Series of 0/1 indexed like candles.
      1 = trading allowed. The value for candle i may use only information
      known at the moment candle i CLOSES.
  label(params) -> short description for reports.
load_daily(symbol) -> daily candles of a coin (like bot.data.load_candles) - for filters
that need a daily chart, for example of another coin.
"""

import pandas as pd

from bot.data import timeframe_to_ms
from bot.filters import halving_cycle, ma_regime

FILTERS = {
    "ma_regime": ma_regime,
    "halving_cycle": halving_cycle,
}

DAY = pd.Timedelta(days=1)


def get_filter(name: str):
    if name not in FILTERS:
        raise ValueError(f"Unknown filter {name!r}. Available: {sorted(FILTERS)}")
    return FILTERS[name]


def decision_times(index: pd.DatetimeIndex, timeframe: str) -> pd.DatetimeIndex:
    """The decision moment for a candle = its close = open + duration."""
    return index + pd.Timedelta(milliseconds=timeframe_to_ms(timeframe))


def align_daily(index: pd.DatetimeIndex, timeframe: str, daily_values: pd.Series) -> pd.Series:
    """Maps a daily series onto timeframe candles without looking into the future.

    A daily candle with open d is known only after it closes (d + 1 day).
    For candle i, the latest daily candle closed no later than the close of candle i is used.
    If there is none, NaN.
    """
    left = pd.DataFrame({"t": decision_times(index, timeframe).astype("datetime64[ns, UTC]")})
    right = pd.DataFrame({
        "t": (daily_values.index + DAY).astype("datetime64[ns, UTC]"),
        "v": daily_values.to_numpy(dtype=float),
    }).sort_values("t")
    merged = pd.merge_asof(left, right, on="t", direction="backward")
    return pd.Series(merged["v"].to_numpy(), index=index)


def compute_filter(spec: dict, candles: pd.DataFrame, timeframe: str, load_daily) -> pd.Series:
    """spec = {"name": ..., "params": {...}} -> Series of 0/1 indexed like candles."""
    module = get_filter(spec["name"])
    try:
        result = module.mask(candles, timeframe=timeframe, load_daily=load_daily,
                             **spec.get("params", {}))
    except TypeError as e:
        raise ValueError(f"Invalid parameters of filter {spec['name']}: {e}") from e
    if not isinstance(result, pd.Series) or not result.index.equals(candles.index):
        raise ValueError(f"Filter {spec['name']} returned a mask with a different index")
    result = result.fillna(0)  # no data for a decision -> do not trade
    if not result.isin([0, 1]).all():
        raise ValueError(f"Filter {spec['name']} returned values other than 0 and 1")
    return result.astype(int)


def filter_label(spec: dict | None) -> str:
    if not spec:
        return ""
    return f"{spec['name']}({get_filter(spec['name']).label(spec.get('params', {}))})"
