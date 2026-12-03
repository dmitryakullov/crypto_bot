"""Tests of the bb_reversion strategy (Bollinger mean reversion)."""


import numpy as np
import pytest

from bot.config import load_config
from bot.strategy import bb_reversion, compute_signals

# Manual example, period=3, num_std=1 (std with ddof=0). Closes and calculation:
# i  close  mid      lower    action
# 2  10     10       10       10<10 no -> 0
# 3  9      9.6667   9.1953   9<lower -> ENTRY
# 4  8.5    9.1667   8.543    close<mid -> hold
# 5  9      8.8333   -        9>=mid -> EXIT
# 6  9      8.8333   8.5976   9>=lower, out of position -> 0
# 7  8      8.6667   8.1953   8<lower -> ENTRY
# 8  8.5    8.5      -        close == mid exactly -> EXIT
# 9  6      7.5      6.42     6<lower -> repeated ENTRY
# 10 7      7.1667   -        7<mid -> hold
# 11 7.5    6.8333   -        7.5>=mid -> EXIT
CLOSES = [10, 10, 10, 9, 8.5, 9, 9, 8, 8.5, 6, 7, 7.5]
EXPECTED = [0, 0, 0, 1, 1, 0, 0, 1, 0, 1, 1, 0]


def candles_from_closes(make_candles, closes):
    c = np.asarray(closes, dtype=float)
    return make_candles(c, c, c, c)


def test_manual_example_entry_hold_exit_reentry(make_candles):
    s = bb_reversion.signals(candles_from_closes(make_candles, CLOSES), period=3, num_std=1.0)
    assert s.tolist() == EXPECTED


def test_exit_when_close_equals_mid_exactly(make_candles):
    # candle 8: close 8.5 == mid 8.5, the exit is required (>=)
    s = bb_reversion.signals(candles_from_closes(make_candles, CLOSES), period=3, num_std=1.0)
    assert s.iloc[7] == 1 and s.iloc[8] == 0


def test_nan_in_close_exits_and_needs_new_entry(make_candles):
    # Example from the review: entry on candle 3, a gap (NaN) on candle 5. Previously after the window the signal "came alive"
    # as 1 without a new entry; now a gap = exit, and then prices rise toward the average - no entry.
    closes = [10, 10, 10, 9, 8.5, np.nan, 9, 9.5, 9.6, 9.7]
    s = bb_reversion.signals(candles_from_closes(make_candles, closes), period=3, num_std=1.0)
    assert s.tolist() == [0, 0, 0, 1, 1, 0, 0, 0, 0, 0]


def test_after_nan_gap_new_entry_is_possible(make_candles):
    # after the gap and a new window, a sharp drop gives an entry again
    closes = [10, 10, 10, 9, np.nan, 10, 10, 10, 8]
    s = bb_reversion.signals(candles_from_closes(make_candles, closes), period=3, num_std=1.0)
    assert s.iloc[3] == 1                      # entry before the gap
    assert s.iloc[4:8].tolist() == [0, 0, 0, 0]  # the gap and the window after it
    assert s.iloc[8] == 1                      # new entry: 8 < lower band


def test_index_and_values_are_zero_one(make_random_candles):
    c = make_random_candles(300, seed=3)
    s = bb_reversion.signals(c, period=10, num_std=1.0)
    assert s.index.equals(c.index)
    assert set(s.unique()) <= {0, 1}
    assert s.sum() > 0  # on a random walk there must be an entry at least once


def test_warmup_is_zero_even_with_deep_drop(make_candles):
    # a sharp drop before the window fills: there must be no signal
    closes = [100, 50, 10, 10, 10]
    s = bb_reversion.signals(candles_from_closes(make_candles, closes), period=4, num_std=1.0)
    assert s.iloc[:3].tolist() == [0, 0, 0]


def test_entry_on_first_possible_candle(make_candles):
    # the window fills at i=period-1; an entry is possible there: 10,10,5 -> mid 8.33, std 2.36, lower 5.97
    s = bb_reversion.signals(candles_from_closes(make_candles, [10, 10, 5]), period=3, num_std=1.0)
    assert s.tolist() == [0, 0, 1]


def test_constant_price_never_enters(make_candles):
    s = bb_reversion.signals(candles_from_closes(make_candles, [100.0] * 30), period=5, num_std=0.5)
    assert (s == 0).all()


def test_empty_and_short_input(make_candles):
    empty = make_candles([], [], [], [])
    assert len(bb_reversion.signals(empty, period=3)) == 0
    one = candles_from_closes(make_candles, [5])
    assert bb_reversion.signals(one, period=3).tolist() == [0]


def test_strict_less_than_lower_boundary(make_candles):
    # window 10,10,x: with num_std=1 the lower bound is known; close exactly on the bound gives no entry.
    # period=2: closes a,b -> mid=(a+b)/2, std=|a-b|/2, lower=b-|..| -> lower = (a+b)/2 - |a-b|/2 = min(a,b).
    # close=b, if b<a then lower=b: b<b is false -> no entry (the bound is strict)
    s = bb_reversion.signals(candles_from_closes(make_candles, [10, 8]), period=2, num_std=1.0)
    assert s.tolist() == [0, 0]


def test_no_lookahead_future_changes_do_not_affect_past(make_random_candles):
    c = make_random_candles(120, seed=7)
    base = bb_reversion.signals(c, period=10, num_std=1.0)
    k = 60
    mod = c.copy()
    mod.loc[mod.index[k + 1:], ["open", "high", "low", "close"]] *= 3.0
    mod.loc[mod.index[k + 1:], "close"] = mod["close"].iloc[k + 1:].to_numpy()[::-1]
    new = bb_reversion.signals(mod, period=10, num_std=1.0)
    assert new.iloc[:k + 1].tolist() == base.iloc[:k + 1].tolist()


def test_prefix_equals_full_run(make_random_candles):
    c = make_random_candles(150, seed=11)
    full = bb_reversion.signals(c, period=8, num_std=1.5)
    part = bb_reversion.signals(c.iloc[:90], period=8, num_std=1.5)
    assert part.tolist() == full.iloc[:90].tolist()


def test_wider_band_enters_less_often(make_random_candles):
    c = make_random_candles(500, seed=5)
    narrow = bb_reversion.signals(c, period=10, num_std=0.5)
    wide = bb_reversion.signals(c, period=10, num_std=3.0)
    assert wide.sum() <= narrow.sum()


@pytest.mark.parametrize("period", [1, 0, -5, 3.0, 5.5, "20", None, True, False])
def test_invalid_period_raises(make_candles, period):
    with pytest.raises(ValueError):
        bb_reversion.signals(candles_from_closes(make_candles, CLOSES), period=period)


@pytest.mark.parametrize("num_std", [0, 0.0, -1, 10.01, 11, True, False, "2", None,
                                     float("nan"), float("inf"), float("-inf")])
def test_invalid_num_std_raises(make_candles, num_std):
    with pytest.raises(ValueError):
        bb_reversion.signals(candles_from_closes(make_candles, CLOSES), period=3, num_std=num_std)


def test_num_std_upper_bound_and_int_accepted(make_candles):
    c = candles_from_closes(make_candles, CLOSES)
    bb_reversion.signals(c, period=3, num_std=10)
    bb_reversion.signals(c, period=3, num_std=1)
    bb_reversion.signals(c, period=2, num_std=0.001)


def test_label_contains_period():
    assert "20" in bb_reversion.label({"period": 20, "num_std": 2.0})
    assert "7" in bb_reversion.label({"period": 7, "num_std": 1.5})
    assert isinstance(bb_reversion.label({"period": 20, "num_std": 2.0}), str)


def test_registered_in_registry(make_candles):
    c = candles_from_closes(make_candles, CLOSES)
    s = compute_signals("bb_reversion", c, {"period": 3, "num_std": 1.0})
    assert set(s.unique()) <= {0, 1}
    assert s.tolist() == EXPECTED


def test_config_has_disabled_bb_entries_and_loads():
    cfg = load_config()
    by_id = {s.get("id", s["name"]): s for s in cfg["strategies"]}
    assert "bb_reversion" in by_id and "bb_reversion_ma200" in by_id
    for key in ("bb_reversion", "bb_reversion_ma200"):
        assert by_id[key]["name"] == "bb_reversion"
        assert by_id[key]["enabled"] is False
    assert by_id["bb_reversion_ma200"]["filter"]["name"] == "ma_regime"
    assert "filter" not in by_id["bb_reversion"]
