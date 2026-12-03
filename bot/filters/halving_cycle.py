"""BTC halving-cycle phase filter (a comparison experiment, decision #19).

Do not trade in the "bear phase": from `bear_start_months` to `bear_end_months` months
after the halving. Default 18-30 months (historically the peak is ~18 months later,
the bottom ~a year after the peak).

Halving dates are known in advance (computed from block height), so using
them in a backtest is not looking into the future.

WARNING: there are 3-4 full cycles in history, and two in our data since 2017.
The result of this filter means almost nothing statistically.
The 18-30 month window was picked "by eye" on the same history (peaks 2017-12 and 2021-11,
bottoms 2018-12 and 2022-11) on which the filter is tested. This is in-sample fitting:
the 2017-2023 result is knowingly optimistic and is not an independent check.
"""

import pandas as pd

HALVINGS = [
    pd.Timestamp("2012-11-28", tz="UTC"),
    pd.Timestamp("2016-07-09", tz="UTC"),
    pd.Timestamp("2020-05-11", tz="UTC"),
    pd.Timestamp("2024-04-20", tz="UTC"),
]


def bear_windows(bear_start_months: int, bear_end_months: int) -> list[tuple]:
    return [(h + pd.DateOffset(months=bear_start_months), h + pd.DateOffset(months=bear_end_months))
            for h in HALVINGS]


def mask(candles: pd.DataFrame, *, timeframe: str, load_daily=None,
         bear_start_months: int = 18, bear_end_months: int = 30) -> pd.Series:
    from bot.filters import decision_times

    for name, value in (("bear_start_months", bear_start_months),
                        ("bear_end_months", bear_end_months)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"halving_cycle: {name} must be an integer >= 0, got {value!r}")
    if bear_start_months >= bear_end_months:
        raise ValueError("halving_cycle: bear_start_months must be less than bear_end_months")

    t = decision_times(candles.index, timeframe)
    in_bear = pd.Series(False, index=candles.index)
    for start, end in bear_windows(bear_start_months, bear_end_months):
        in_bear |= (t >= start) & (t < end)
    return (~in_bear).astype(int)


def label(params: dict) -> str:
    return f"outside {params.get('bear_start_months', 18)}-{params.get('bear_end_months', 30)} mo."
