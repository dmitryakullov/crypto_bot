"""Price regime filter: trade only when the daily price of the reference coin
is above its moving average over `period` days (BTC and 200 days by default).

While the average is not computed (less than `period` days of history) - do not trade.
"""

import pandas as pd


def mask(candles: pd.DataFrame, *, timeframe: str, load_daily, period: int = 200,
         reference_symbol: str = "BTC/USDT") -> pd.Series:
    from bot.filters import align_daily

    if isinstance(period, bool) or not isinstance(period, int) or period < 2:
        raise ValueError(f"ma_regime: period must be an integer >= 2, got {period!r}")
    if not isinstance(reference_symbol, str) or "/" not in reference_symbol:
        raise ValueError("ma_regime: reference_symbol must look like 'BTC/USDT'")

    daily = load_daily(reference_symbol)
    close = daily["close"]
    ma = close.rolling(period).mean()
    regime = (close > ma).astype(float)
    regime[ma.isna()] = float("nan")
    return align_daily(candles.index, timeframe, regime)


def label(params: dict) -> str:
    symbol = params.get("reference_symbol", "BTC/USDT").split("/")[0]
    return f"{symbol} > MA{params.get('period', 200)}d"
