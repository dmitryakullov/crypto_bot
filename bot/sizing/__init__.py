"""Registry of "position size" layers (decision #35).

A layer answers "how much to hold", while the strategy and the filter answer "whether to hold".
Final target share of capital in the coin = signal (0/1) x filter (0/1) x layer weight (0..1).

Each layer is a module in this folder with these functions:
  weights(candles, *, timeframe, **params) -> pd.Series of weights from 0 to 1 indexed like candles.
      The value for candle i uses only candles 0..i (no future data). NaN = "no data yet".
  label(params) -> short description for reports.

Config spec: {"name": "vol_target", "params": {...}}. The parameter
`rebalance_threshold` (default 0.10) is common to all layers: the registry takes it and
passes it to the backtester, not to the layer module.

Backtest only: the live bot cannot do partial positions yet (config.py forbids it).
"""

import numpy as np
import pandas as pd

from bot.sizing import vol_target

SIZINGS = {
    "vol_target": vol_target,
}

DEFAULT_REBALANCE_THRESHOLD = 0.10


def get_sizing(name: str):
    if name not in SIZINGS:
        raise ValueError(f"Unknown position size layer {name!r}. Available: {sorted(SIZINGS)}")
    return SIZINGS[name]


def rebalance_threshold(spec: dict) -> float:
    value = spec.get("params", {}).get("rebalance_threshold", DEFAULT_REBALANCE_THRESHOLD)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value < 1:
        raise ValueError(f"sizing.params.rebalance_threshold must be a number in [0, 1), "
                         f"got {value!r}")
    return float(value)


def compute_sizing(spec: dict, candles: pd.DataFrame, timeframe: str) -> tuple[pd.Series, float]:
    """spec = {"name": ..., "params": {...}} -> (weights 0..1 indexed like candles, rebalance threshold)."""
    module = get_sizing(spec["name"])
    params = {k: v for k, v in spec.get("params", {}).items() if k != "rebalance_threshold"}
    threshold = rebalance_threshold(spec)
    try:
        result = module.weights(candles, timeframe=timeframe, **params)
    except TypeError as e:  # extra or missing parameter
        raise ValueError(f"Invalid parameters of layer {spec['name']}: {e}") from e
    if not isinstance(result, pd.Series) or not result.index.equals(candles.index):
        raise ValueError(f"Layer {spec['name']} returned weights with a different index")
    result = result.fillna(0.0).astype(float)  # NaN = no data yet -> out of position
    values = result.to_numpy()
    if not np.isfinite(values).all() or (values < 0).any() or (values > 1).any():
        raise ValueError(f"Layer {spec['name']} returned weights outside [0, 1]")
    return result, threshold


def sizing_label(spec: dict | None) -> str:
    if not spec:
        return ""
    params = spec.get("params", {})
    text = f"{spec['name']}({get_sizing(spec['name']).label(params)}"
    text += f", threshold {rebalance_threshold(spec):.0%})"
    return text
