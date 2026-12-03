"""Tests of the "position size" layer (decision #35): bot.sizing and bot.sizing.vol_target."""

import types

import numpy as np
import pandas as pd
import pytest
from conftest import build_candles

import bot.sizing as sizing_pkg
from bot.sizing import compute_sizing, sizing_label, vol_target


def flat_candles(closes, freq="1D"):
    c = np.asarray(closes, dtype=float)
    return build_candles(c, c, c, c, freq=freq)


# ---------- vol_target.weights: manual calculation ----------

def test_weights_hand_computed_1d_window_2():
    # closes 100, 110, 99, 99: returns (from candle 1) 0.1, -0.1, 0.0
    c = flat_candles([100, 110, 99, 99])
    w = vol_target.weights(c, timeframe="1d", target_vol=0.4, lookback_days=2)
    assert w.index.equals(c.index)
    assert w.iloc[:2].isna().all()  # a window of 2 returns fills only at candle 2
    # std(0.1, -0.1, ddof=1) = sqrt(0.02) ; annualized x sqrt(365)
    sigma2 = np.sqrt(0.02) * np.sqrt(365)
    assert w.iloc[2] == pytest.approx(0.4 / sigma2)
    # candle 3: window (-0.1, 0.0): std = sqrt(0.005)
    sigma3 = np.sqrt(0.005) * np.sqrt(365)
    assert w.iloc[3] == pytest.approx(0.4 / sigma3)


def test_weights_4h_window_is_lookback_times_6_and_annualized_by_6_per_day():
    n = 10
    # returns alternate +1% / -1% -> std is known: computed by hand with the sample std formula
    closes = [100.0]
    for k in range(n - 1):
        closes.append(closes[-1] * (1.01 if k % 2 == 0 else 0.99))
    c = flat_candles(closes, freq="4h")
    w = vol_target.weights(c, timeframe="4h", target_vol=0.4, lookback_days=1, max_weight=1.0)
    assert w.iloc[:6].isna().all()          # window = 1 day * 6 candles
    assert w.iloc[6:].notna().all()
    rets = np.array(closes[1:]) / np.array(closes[:-1]) - 1
    sigma = rets[:6].std(ddof=1) * np.sqrt(365 * 6)
    assert w.iloc[6] == pytest.approx(min(1.0, 0.4 / sigma))


def test_weights_capped_by_max_weight_when_volatility_is_low():
    c = flat_candles([100, 100.01, 100.0, 100.01, 100.0])
    w = vol_target.weights(c, timeframe="1d", target_vol=0.4, lookback_days=2, max_weight=0.6)
    assert w.dropna().tolist() == pytest.approx([0.6] * 3)


def test_weights_constant_price_gives_max_weight():
    c = flat_candles([100.0] * 6)
    w = vol_target.weights(c, timeframe="1d", lookback_days=3, max_weight=0.7)
    assert w.iloc[:3].isna().all()
    assert w.iloc[3:].tolist() == [0.7, 0.7, 0.7]


def test_weights_high_volatility_gives_small_weight():
    c = flat_candles([100, 150, 75, 150, 75, 150])
    w = vol_target.weights(c, timeframe="1d", target_vol=0.4, lookback_days=3).dropna()
    assert (w < 0.05).all() and (w > 0).all()


def test_weights_have_no_lookahead(make_random_candles):
    c = make_random_candles(60, seed=3)
    base = vol_target.weights(c, timeframe="1d", lookback_days=5)
    changed = c.copy()
    changed.iloc[40:, changed.columns.get_loc("close")] *= 3.0  # change the future after candle 39
    after = vol_target.weights(changed, timeframe="1d", lookback_days=5)
    pd.testing.assert_series_equal(base.iloc[:40], after.iloc[:40])
    assert not base.iloc[40:].equals(after.iloc[40:])  # and the future itself did change


def test_weights_shorter_than_window_are_all_nan():
    c = flat_candles([100, 101, 102])
    w = vol_target.weights(c, timeframe="1d", lookback_days=5)
    assert len(w) == 3 and w.isna().all()


def test_weights_empty_candles_ok_or_valueerror(make_random_candles):
    c = make_random_candles(5).iloc[:0]
    try:
        w = vol_target.weights(c, timeframe="1d", lookback_days=2)
    except ValueError:
        return
    assert len(w) == 0


@pytest.mark.parametrize("kwargs", [
    {"target_vol": 0}, {"target_vol": -0.1}, {"target_vol": 5.01}, {"target_vol": True},
    {"target_vol": "0.4"}, {"target_vol": float("nan")}, {"target_vol": None},
    {"max_weight": 0}, {"max_weight": -1}, {"max_weight": 1.01}, {"max_weight": 2},
    {"max_weight": True}, {"max_weight": float("nan")}, {"max_weight": "1"},
    {"lookback_days": 0}, {"lookback_days": -3}, {"lookback_days": 2.5},
    {"lookback_days": True}, {"lookback_days": "30"},
    {"lookback_days": 1},  # on 1d a window of one candle
])
def test_weights_invalid_params_raise(kwargs, make_random_candles):
    c = make_random_candles(40)
    with pytest.raises(ValueError):
        vol_target.weights(c, timeframe="1d", **{"lookback_days": 5, **kwargs})


def test_weights_timeframe_longer_than_day_raises(make_random_candles):
    c = make_random_candles(40, freq="7D")
    with pytest.raises(ValueError):
        vol_target.weights(c, timeframe="1w", lookback_days=30)


def test_weights_boundary_values_are_allowed(make_random_candles):
    c = make_random_candles(40)
    vol_target.weights(c, timeframe="1d", target_vol=5, max_weight=1, lookback_days=2)
    vol_target.weights(c, timeframe="1d", target_vol=0.01, max_weight=0.01, lookback_days=2)


def test_label_is_string():
    assert isinstance(vol_target.label({}), str)
    assert isinstance(vol_target.label({"target_vol": 0.3, "lookback_days": 10,
                                        "max_weight": 0.5}), str)


# ---------- compute_sizing ----------

def test_compute_sizing_fills_nan_with_zero_and_stays_in_0_1(make_random_candles):
    c = make_random_candles(40, seed=2)
    w, thr = compute_sizing({"name": "vol_target", "params": {"lookback_days": 5}}, c, "1d")
    assert w.index.equals(c.index)
    assert w.dtype == float
    assert not w.isna().any()
    assert (w.iloc[:5] == 0).all()           # warm-up -> out of position
    assert (w.iloc[5:] > 0).all()
    assert ((w >= 0) & (w <= 1)).all()
    assert thr == 0.10


def test_compute_sizing_matches_module_weights(make_random_candles):
    c = make_random_candles(40, seed=2)
    w, _ = compute_sizing({"name": "vol_target", "params": {"lookback_days": 5, "target_vol": 0.3}},
                          c, "1d")
    expected = vol_target.weights(c, timeframe="1d", lookback_days=5, target_vol=0.3).fillna(0.0)
    pd.testing.assert_series_equal(w, expected)


def test_compute_sizing_threshold_taken_from_params(make_random_candles):
    c = make_random_candles(20)
    _, thr = compute_sizing({"name": "vol_target",
                             "params": {"lookback_days": 3, "rebalance_threshold": 0.25}}, c, "1d")
    assert thr == 0.25
    _, thr0 = compute_sizing({"name": "vol_target",
                              "params": {"lookback_days": 3, "rebalance_threshold": 0}}, c, "1d")
    assert thr0 == 0.0


def test_compute_sizing_without_params_key_uses_defaults(make_random_candles):
    c = make_random_candles(40)
    w, thr = compute_sizing({"name": "vol_target"}, c, "1d")
    assert thr == 0.10 and len(w) == 40


def test_rebalance_threshold_is_not_passed_to_layer_module(monkeypatch, make_random_candles):
    seen = {}

    def fake_weights(candles, *, timeframe, **params):
        seen.update(params)
        return pd.Series(0.5, index=candles.index)

    fake = types.SimpleNamespace(weights=fake_weights, label=lambda p: "x")
    monkeypatch.setitem(sizing_pkg.SIZINGS, "fake", fake)
    c = make_random_candles(5)
    w, thr = compute_sizing({"name": "fake", "params": {"a": 1, "rebalance_threshold": 0.2}}, c, "1d")
    assert seen == {"a": 1}
    assert thr == 0.2 and (w == 0.5).all()


@pytest.mark.parametrize("bad_output", [
    pd.Series([0.5, 1.2, 0.5, 0.5, 0.5]),     # above 1 - leverage
    pd.Series([0.5, -0.1, 0.5, 0.5, 0.5]),    # negative weight
    pd.Series([0.5, np.inf, 0.5, 0.5, 0.5]),
])
def test_compute_sizing_rejects_layer_output_outside_0_1(monkeypatch, make_random_candles, bad_output):
    c = make_random_candles(5)
    fake = types.SimpleNamespace(weights=lambda candles, *, timeframe: bad_output.set_axis(candles.index),
                                 label=lambda p: "x")
    monkeypatch.setitem(sizing_pkg.SIZINGS, "fake", fake)
    with pytest.raises(ValueError):
        compute_sizing({"name": "fake", "params": {}}, c, "1d")


def test_compute_sizing_unknown_layer_raises(make_random_candles):
    with pytest.raises(ValueError):
        compute_sizing({"name": "magic", "params": {}}, make_random_candles(10), "1d")


@pytest.mark.parametrize("params", [
    {"foo": 1},                                  # extra parameter
    {"lookback_days": 0},
    {"target_vol": -1},
    {"max_weight": 1.5},                         # leverage
])
def test_compute_sizing_bad_layer_params_raise(params, make_random_candles):
    with pytest.raises(ValueError):
        compute_sizing({"name": "vol_target", "params": params}, make_random_candles(40), "1d")


@pytest.mark.parametrize("bad", [-0.01, 1, 1.5, True, False, "0.1", None, float("nan")])
def test_compute_sizing_bad_threshold_raises(bad, make_random_candles):
    spec = {"name": "vol_target", "params": {"lookback_days": 3, "rebalance_threshold": bad}}
    with pytest.raises(ValueError):
        compute_sizing(spec, make_random_candles(20), "1d")


def test_compute_sizing_threshold_just_below_one_ok(make_random_candles):
    spec = {"name": "vol_target", "params": {"lookback_days": 3, "rebalance_threshold": 0.999}}
    assert compute_sizing(spec, make_random_candles(20), "1d")[1] == 0.999


def test_sizing_label():
    spec = {"name": "vol_target", "params": {"target_vol": 0.4, "lookback_days": 30}}
    text = sizing_label(spec)
    assert isinstance(text, str) and "vol_target" in text
    assert sizing_label(None) == ""
    assert sizing_label({}) == ""
