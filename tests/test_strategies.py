"""Tests of the strategies and the bot.strategy registry. Numbers were computed by hand."""

import numpy as np
import pytest

from bot.strategy import compute_signals, strategy_label


def flat(closes, make_candles):
    return make_candles(closes, closes, closes, closes)


# ---------- ema_cross ----------

def test_ema_cross_hand_computed(make_candles):
    # fast=1 -> EMA = close; slow=2 -> alpha=2/3.
    # slow EMA: 10, 10, 11.333, 11.111, 9.704, 9.235, 11.078
    closes = [10, 10, 12, 11, 9, 9, 12]
    s = compute_signals("ema_cross", flat(closes, make_candles), {"fast": 1, "slow": 2})
    assert s.tolist() == [0, 0, 1, 0, 0, 0, 1]


def test_ema_cross_first_slow_candles_are_zero_even_if_fast_above(make_candles):
    # On candle 1 the fast EMA is above the slow one (12 > 11.33), but warm-up is on -> 0
    s = compute_signals("ema_cross", flat([10, 12, 14, 16], make_candles), {"fast": 1, "slow": 2})
    assert s.tolist() == [0, 0, 1, 1]


def test_ema_cross_equal_emas_is_zero(make_candles):
    # Flat price: the EMAs are equal, the strict "greater" does not hold
    s = compute_signals("ema_cross", flat([5.0] * 10, make_candles), {"fast": 2, "slow": 4})
    assert (s == 0).all()


def test_ema_cross_matches_pandas_ewm_on_random_data(make_random_candles):
    c = make_random_candles(120, seed=3)
    s = compute_signals("ema_cross", c, {"fast": 5, "slow": 20})
    f = c["close"].ewm(span=5, adjust=False).mean()
    sl = c["close"].ewm(span=20, adjust=False).mean()
    expected = (f > sl).astype(int)
    expected.iloc[:20] = 0
    assert s.tolist() == expected.tolist()


def test_output_is_int_zero_one_with_same_index(make_random_candles):
    c = make_random_candles(50, seed=1)
    for name, params in (("ema_cross", {"fast": 3, "slow": 9}),
                         ("donchian_breakout", {"entry_period": 5, "exit_period": 3})):
        s = compute_signals(name, c, params)
        assert s.index.equals(c.index)
        assert s.dtype.kind == "i"
        assert set(s.unique()) <= {0, 1}


def test_single_candle_gives_zero_signal(make_candles):
    c = flat([10.0], make_candles)
    assert compute_signals("ema_cross", c, {"fast": 2, "slow": 5}).tolist() == [0]
    assert compute_signals("donchian_breakout", c,
                           {"entry_period": 2, "exit_period": 2}).tolist() == [0]


@pytest.mark.parametrize("params", [
    {"fast": 5, "slow": 5},          # fast == slow
    {"fast": 10, "slow": 5},         # fast > slow
    {"fast": 0, "slow": 5},          # zero
    {"fast": -1, "slow": 5},         # negative
    {"fast": True, "slow": 5},       # bool is not accepted
    {"fast": 2.5, "slow": 5},        # not an integer
    {"fast": 2},                     # missing parameter
    {"fast": 2, "slow": 5, "x": 1},  # extra parameter
    {},
])
def test_ema_cross_invalid_params_raise_value_error(make_random_candles, params):
    with pytest.raises(ValueError):
        compute_signals("ema_cross", make_random_candles(30), params)


def test_unknown_strategy_raises_value_error(make_random_candles):
    with pytest.raises(ValueError):
        compute_signals("no_such_strategy", make_random_candles(10), {})


# ---------- donchian_breakout ----------

def test_donchian_hand_computed(make_candles):
    # entry=2, exit=2.
    # i=2: close 12 > max(high0,high1)=11 -> entry (the current candle's high =12 is not part of the channel)
    # i=3: 12.5 > min(low1,low2)=9 -> hold; i=4: 9 < min(low2,low3)=10 -> exit
    # i=5: close 9.2 < max(high3,high4)=13 -> stay out; i=6: 14 > max(high4,high5)=12 -> entry
    high = [10, 11, 12, 13, 12, 9.5, 14]
    low = [8, 9, 10, 11, 8.5, 8, 9]
    close = [9, 10, 12, 12.5, 9, 9.2, 14]
    c = make_candles(close, high, low, close)
    s = compute_signals("donchian_breakout", c, {"entry_period": 2, "exit_period": 2})
    assert s.tolist() == [0, 0, 1, 1, 0, 0, 1]


def test_donchian_no_signal_until_channel_exists(make_candles):
    # Strong growth, but a 3-candle channel exists only from index 3
    closes = [1, 2, 3, 4, 5, 6]
    s = compute_signals("donchian_breakout", flat(closes, make_candles),
                        {"entry_period": 3, "exit_period": 3})
    assert s.tolist() == [0, 0, 0, 1, 1, 1]


def test_donchian_close_equal_to_channel_high_does_not_enter(make_candles):
    # Strict inequality: close == channel max -> no entry
    high = [10, 11, 11]
    close = [9, 10, 11]
    c = make_candles(close, high, [8, 9, 9], close)
    s = compute_signals("donchian_breakout", c, {"entry_period": 2, "exit_period": 2})
    assert s.tolist() == [0, 0, 0]


def test_donchian_close_equal_to_channel_low_does_not_exit(make_candles):
    # We enter at i=2 (12 > 11); at i=3 close == min(low1, low2)=9 -> we stay in position
    high = [10, 11, 12, 12]
    low = [8, 9, 10, 8]
    close = [9, 10, 12, 9]
    s = compute_signals("donchian_breakout", make_candles(close, high, low, close),
                        {"entry_period": 2, "exit_period": 2})
    assert s.tolist() == [0, 0, 1, 1]


@pytest.mark.parametrize("params", [
    {"entry_period": 0, "exit_period": 2},
    {"entry_period": 2, "exit_period": 0},
    {"entry_period": -3, "exit_period": 2},
    {"entry_period": True, "exit_period": 2},
    {"entry_period": 2.0, "exit_period": 2},
    {"entry_period": 2},
    {"entry_period": 2, "exit_period": 2, "x": 1},
])
def test_donchian_invalid_params_raise_value_error(make_random_candles, params):
    with pytest.raises(ValueError):
        compute_signals("donchian_breakout", make_random_candles(30), params)


# ---------- no lookahead ----------

CASES = [
    ("ema_cross", {"fast": 3, "slow": 8}),
    ("ema_cross", {"fast": 5, "slow": 20}),
    ("donchian_breakout", {"entry_period": 5, "exit_period": 3}),
    ("donchian_breakout", {"entry_period": 10, "exit_period": 10}),
]
KS = [1, 2, 5, 10, 25, 60, 100, 150, 199]


@pytest.mark.parametrize("name,params", CASES)
@pytest.mark.parametrize("seed", [0, 1])
def test_no_lookahead_truncating_future_does_not_change_past(make_random_candles, name, params, seed):
    c = make_random_candles(200, seed=seed)
    full = compute_signals(name, c, params)
    for k in KS:
        cut = compute_signals(name, c.iloc[:k], params)
        assert cut.tolist() == full.iloc[:k].tolist(), f"k={k}"


@pytest.mark.parametrize("name,params", CASES)
def test_no_lookahead_changing_future_prices_does_not_change_past(make_random_candles, name, params):
    c = make_random_candles(200, seed=7)
    full = compute_signals(name, c, params)
    rng = np.random.default_rng(99)
    cols = ["open", "high", "low", "close"]
    col_idx = [c.columns.get_loc(x) for x in cols]
    for k in KS:
        changed = c.copy()
        mult = rng.uniform(0.3, 3.0, size=(len(c) - k, 4))
        changed.iloc[k:, col_idx] = c.iloc[k:][cols].to_numpy() * mult
        again = compute_signals(name, changed, params)
        assert again.iloc[:k].tolist() == full.iloc[:k].tolist(), f"k={k}"


# ---------- labels ----------

def test_strategy_labels():
    assert strategy_label("ema_cross", {"fast": 20, "slow": 50}) == "20/50"
    assert strategy_label("donchian_breakout", {"entry_period": 20, "exit_period": 10}) == "20/10"


def test_strategy_label_unknown_raises():
    with pytest.raises(ValueError):
        strategy_label("nope", {})
