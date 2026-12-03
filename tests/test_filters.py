"""Tests of the market regime filters (bot.filters), the always_in strategy and the backtest with a filter."""

import numpy as np
import pandas as pd
import pytest

from bot.backtest import run_backtest
from bot.filters import align_daily, compute_filter, filter_label
from bot.filters.halving_cycle import HALVINGS
from bot.strategy import compute_signals

UTC = "UTC"


def ts(s):
    return pd.Timestamp(s, tz=UTC)


def daily_close(closes, start="2024-01-01"):
    """Daily candles (close only), index = open time, UTC."""
    index = pd.date_range(start, periods=len(closes), freq="1D", tz=UTC, name="time")
    return pd.DataFrame({"close": np.asarray(closes, dtype=float)}, index=index)


class FakeDaily:
    """Fake load_daily: remembers which coin it was called with."""

    def __init__(self, df):
        self.df = df
        self.calls = []

    def __call__(self, symbol):
        self.calls.append(symbol)
        return self.df


def candles_at(times, freq_ms_open=None):
    """A minimal candles DataFrame with a given open-time index."""
    index = pd.DatetimeIndex(times)
    return pd.DataFrame({"open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0,
                         "volume": 1.0}, index=index)


# ---------- align_daily ----------

def test_align_daily_4h_candle_does_not_see_unclosed_day():
    daily = pd.Series([10.0, 20.0], index=pd.DatetimeIndex(["2024-01-01", "2024-01-02"], tz=UTC))
    idx = pd.DatetimeIndex(["2024-01-02 16:00", "2024-01-02 20:00"], tz=UTC)
    out = align_daily(idx, "4h", daily)
    # the 16:00 candle closes at 20:00: day 01-02 is not closed yet, 01-01 is known
    assert out.iloc[0] == 10.0
    # the 20:00 candle closes at 00:00 the next day: day 01-02 is already known
    assert out.iloc[1] == 20.0
    assert out.index.equals(idx)


def test_align_daily_first_candles_before_first_closed_day_are_nan():
    daily = pd.Series([10.0, 20.0], index=pd.DatetimeIndex(["2024-01-01", "2024-01-02"], tz=UTC))
    idx = pd.DatetimeIndex(["2024-01-01 00:00", "2024-01-01 16:00", "2024-01-01 20:00"], tz=UTC)
    out = align_daily(idx, "4h", daily)
    assert np.isnan(out.iloc[0]) and np.isnan(out.iloc[1])
    assert out.iloc[2] == 10.0  # close at 01-02 00:00 = close of day 01-01


def test_align_daily_1d_candle_sees_its_own_day():
    daily = pd.Series([10.0, 20.0, 30.0], index=pd.date_range("2024-01-01", periods=3, tz=UTC))
    idx = pd.DatetimeIndex(["2024-01-01", "2024-01-02", "2024-01-03"], tz=UTC)
    out = align_daily(idx, "1d", daily)
    assert out.tolist() == [10.0, 20.0, 30.0]


def test_align_daily_1h_candles_boundary():
    daily = pd.Series([10.0, 20.0], index=pd.DatetimeIndex(["2024-01-01", "2024-01-02"], tz=UTC))
    idx = pd.DatetimeIndex(["2024-01-02 22:00", "2024-01-02 23:00"], tz=UTC)
    out = align_daily(idx, "1h", daily)
    assert out.tolist() == [10.0, 20.0]


@pytest.mark.parametrize("idx_unit,daily_unit", [("ms", "ns"), ("ns", "ms"), ("ms", "ms"), ("us", "ns")])
def test_align_daily_works_with_different_datetime_resolutions(idx_unit, daily_unit):
    daily_index = pd.DatetimeIndex(["2024-01-01", "2024-01-02"], tz=UTC).as_unit(daily_unit)
    daily = pd.Series([10.0, 20.0], index=daily_index)
    idx = pd.DatetimeIndex(["2024-01-02 16:00", "2024-01-02 20:00"], tz=UTC).as_unit(idx_unit)
    out = align_daily(idx, "4h", daily)
    assert out.tolist() == [10.0, 20.0]


def test_align_daily_empty_candles():
    daily = pd.Series([10.0], index=pd.DatetimeIndex(["2024-01-01"], tz=UTC))
    idx = pd.DatetimeIndex([], tz=UTC)
    out = align_daily(idx, "4h", daily)
    assert len(out) == 0


# ---------- ma_regime ----------

def test_ma_regime_1d_matches_hand_calculation():
    # SMA3 over daily candles: nan, nan, 2, 2.333, 2, 2.667
    # close > SMA: -, -, 3>2, 2>2.33 no, 1>2 no, 5>2.67
    daily = FakeDaily(daily_close([1, 2, 3, 2, 1, 5]))
    candles = candles_at(pd.date_range("2024-01-01", periods=6, freq="1D", tz=UTC))
    mask = compute_filter({"name": "ma_regime", "params": {"period": 3}}, candles, "1d", daily)
    assert mask.tolist() == [0, 0, 1, 0, 0, 1]
    assert mask.index.equals(candles.index)
    assert pd.api.types.is_integer_dtype(mask)


def test_ma_regime_4h_uses_only_closed_days():
    regime = [0, 0, 1, 0, 0, 1]  # the daily regime from the previous test
    daily = FakeDaily(daily_close([1, 2, 3, 2, 1, 5]))
    candles = candles_at(pd.date_range("2024-01-01", periods=36, freq="4h", tz=UTC))
    mask = compute_filter({"name": "ma_regime", "params": {"period": 3}}, candles, "4h", daily)
    expected = []
    for k in range(6):
        prev = regime[k - 1] if k > 0 else 0
        expected += [prev] * 5 + [regime[k]]  # candles 00..16 see yesterday, the 20:00 candle sees today
    assert mask.tolist() == expected


def test_ma_regime_calls_load_daily_with_reference_symbol():
    daily = FakeDaily(daily_close([1, 2, 3, 4]))
    candles = candles_at(pd.date_range("2024-01-01", periods=4, freq="1D", tz=UTC))
    compute_filter({"name": "ma_regime", "params": {"period": 2, "reference_symbol": "ETH/USDT"}},
                   candles, "1d", daily)
    assert daily.calls == ["ETH/USDT"]
    daily.calls.clear()
    compute_filter({"name": "ma_regime", "params": {"period": 2}}, candles, "1d", daily)
    assert daily.calls == ["BTC/USDT"]  # default value


def test_ma_regime_default_params_used_when_no_params_key():
    # 200 days not reached -> 0 everywhere, but no error
    daily = FakeDaily(daily_close(np.arange(1, 11)))
    candles = candles_at(pd.date_range("2024-01-01", periods=10, freq="1D", tz=UTC))
    mask = compute_filter({"name": "ma_regime"}, candles, "1d", daily)
    assert mask.tolist() == [0] * 10


def test_ma_regime_period_exactly_equal_to_history_gives_one_value():
    # exactly period days: the SMA appears only on the last day
    daily = FakeDaily(daily_close([1, 1, 1, 1, 9]))
    candles = candles_at(pd.date_range("2024-01-01", periods=5, freq="1D", tz=UTC))
    mask = compute_filter({"name": "ma_regime", "params": {"period": 5}}, candles, "1d", daily)
    assert mask.tolist() == [0, 0, 0, 0, 1]  # 9 > 13/5=2.6


def test_ma_regime_equal_close_and_ma_is_not_above():
    daily = FakeDaily(daily_close([2, 2, 2]))
    candles = candles_at(pd.date_range("2024-01-01", periods=3, freq="1D", tz=UTC))
    mask = compute_filter({"name": "ma_regime", "params": {"period": 2}}, candles, "1d", daily)
    assert mask.tolist() == [0, 0, 0]  # strictly greater


def test_ma_regime_no_lookahead_future_daily_changes_do_not_affect_past():
    base = [1, 2, 3, 2, 1, 5, 6, 7]
    changed = base[:5] + [100, 0.1, 50]  # change days 5..7
    candles = candles_at(pd.date_range("2024-01-01", periods=8, freq="1D", tz=UTC))
    spec = {"name": "ma_regime", "params": {"period": 3}}
    m1 = compute_filter(spec, candles, "1d", FakeDaily(daily_close(base)))
    m2 = compute_filter(spec, candles, "1d", FakeDaily(daily_close(changed)))
    assert m1.iloc[:5].tolist() == m2.iloc[:5].tolist()
    # same on 4h: candles before the close of day 5 (2024-01-06 00:00) must not change
    c4 = candles_at(pd.date_range("2024-01-01", periods=48, freq="4h", tz=UTC))
    a1 = compute_filter(spec, c4, "4h", FakeDaily(daily_close(base)))
    a2 = compute_filter(spec, c4, "4h", FakeDaily(daily_close(changed)))
    cut = 5 * 6 + 5  # the last candle of day 4 (indices 0..29) and the 5th day up to 20:00 inclusive
    assert a1.iloc[:cut].tolist() == a2.iloc[:cut].tolist()


@pytest.mark.parametrize("period", [1, 0, -5, True, 2.5, "200", None])
def test_ma_regime_bad_period_raises(period):
    candles = candles_at(pd.date_range("2024-01-01", periods=3, freq="1D", tz=UTC))
    with pytest.raises(ValueError):
        compute_filter({"name": "ma_regime", "params": {"period": period}}, candles, "1d",
                       FakeDaily(daily_close([1, 2, 3])))


@pytest.mark.parametrize("symbol", ["BTC", "", None, 5])
def test_ma_regime_bad_reference_symbol_raises(symbol):
    candles = candles_at(pd.date_range("2024-01-01", periods=3, freq="1D", tz=UTC))
    with pytest.raises(ValueError):
        compute_filter({"name": "ma_regime", "params": {"reference_symbol": symbol}}, candles, "1d",
                       FakeDaily(daily_close([1, 2, 3])))


# ---------- halving_cycle ----------

def halving_mask(dates, timeframe="1d", params=None):
    candles = candles_at(pd.DatetimeIndex(dates, tz=UTC))
    spec = {"name": "halving_cycle"}
    if params is not None:
        spec["params"] = params
    return compute_filter(spec, candles, timeframe, None)


def test_halvings_constant_has_known_dates():
    assert HALVINGS == [ts("2012-11-28"), ts("2016-07-09"), ts("2020-05-11"), ts("2024-04-20")]


def test_halving_cycle_manual_dates():
    # default windows: 2016-07-09+18m..+30m = 2018-01-09..2019-01-09, and so on
    dates = ["2018-06-01", "2019-06-01", "2022-01-01", "2023-06-01", "2026-01-01"]
    assert halving_mask(dates).tolist() == [0, 1, 0, 1, 0]


def test_halving_cycle_window_start_boundary():
    # window 2020-05-11 + 18m = 2021-11-11 00:00. The decision is at the candle close (1d: open + 1 day).
    # A candle opened 11-09 -> closes 11-10 (before the window) -> 1; opened 11-10 -> closes exactly 11-11 -> 0
    m = halving_mask(["2021-11-09", "2021-11-10", "2021-11-11"])
    assert m.tolist() == [1, 0, 0]


def test_halving_cycle_window_end_boundary():
    # end of the window 2020-05-11 + 30m = 2022-11-11 (exclusive)
    # opened 11-09 -> closes 11-10 -> 0; opened 11-10 -> closes exactly 11-11 -> 1
    m = halving_mask(["2022-11-09", "2022-11-10", "2022-11-11"])
    assert m.tolist() == [0, 1, 1]


def test_halving_cycle_uses_candle_close_time_for_4h():
    # a 4h candle opened 2021-11-10 20:00 closes exactly 2021-11-11 00:00 -> already in the window
    candles = candles_at(pd.DatetimeIndex(["2021-11-10 16:00", "2021-11-10 20:00"], tz=UTC))
    m = compute_filter({"name": "halving_cycle"}, candles, "4h", None)
    assert m.tolist() == [1, 0]


def test_halving_cycle_custom_params():
    # window 0..6 months after the 2020-05-11 halving: [2020-05-11, 2020-11-11)
    dates = ["2020-05-09", "2020-06-01", "2020-11-20"]
    m = halving_mask(dates, params={"bear_start_months": 0, "bear_end_months": 6})
    # the 05-09 candle closes 05-10 (before the halving) -> 1; 06-01 inside the window -> 0; 11-20 after -> 1
    assert m.tolist() == [1, 0, 1]


def test_halving_cycle_empty_candles():
    candles = candles_at(pd.DatetimeIndex([], tz=UTC))
    m = compute_filter({"name": "halving_cycle"}, candles, "1d", None)
    assert len(m) == 0


@pytest.mark.parametrize("params", [
    {"bear_start_months": 30, "bear_end_months": 18},
    {"bear_start_months": 18, "bear_end_months": 18},
    {"bear_start_months": -1, "bear_end_months": 10},
    {"bear_start_months": 5, "bear_end_months": -2},
    {"bear_start_months": True, "bear_end_months": 10},
    {"bear_start_months": 1, "bear_end_months": True},
    {"bear_start_months": 1.5, "bear_end_months": 10},
])
def test_halving_cycle_bad_params_raise(params):
    with pytest.raises(ValueError):
        halving_mask(["2021-01-01"], params=params)


# ---------- compute_filter: common errors ----------

def test_unknown_filter_raises():
    candles = candles_at(pd.date_range("2024-01-01", periods=2, freq="1D", tz=UTC))
    with pytest.raises(ValueError):
        compute_filter({"name": "nope"}, candles, "1d", None)


def test_extra_filter_param_raises():
    candles = candles_at(pd.date_range("2024-01-01", periods=2, freq="1D", tz=UTC))
    with pytest.raises(ValueError):
        compute_filter({"name": "halving_cycle", "params": {"bogus": 1}}, candles, "1d", None)
    with pytest.raises(ValueError):
        compute_filter({"name": "ma_regime", "params": {"bogus": 1}}, candles, "1d",
                       FakeDaily(daily_close([1, 2])))


# ---------- filter_label ----------

def test_filter_label_empty_for_none():
    assert filter_label(None) == ""


def test_filter_label_contains_filter_name():
    assert "ma_regime" in filter_label({"name": "ma_regime", "params": {"period": 200}})
    assert "halving_cycle" in filter_label({"name": "halving_cycle"})
    assert "ma_regime" in filter_label({"name": "ma_regime"})  # without params


# ---------- always_in ----------

def test_always_in_is_all_ones(make_random_candles):
    c = make_random_candles(10, seed=3)
    s = compute_signals("always_in", c, {})
    assert s.tolist() == [1] * 10
    assert s.index.equals(c.index)


def test_always_in_extra_param_raises(make_random_candles):
    c = make_random_candles(5)
    with pytest.raises(ValueError):
        compute_signals("always_in", c, {"period": 3})


# ---------- run_backtest with a filter ----------

BT = dict(timeframe="1d", initial_capital=1000.0, fee_rate=0.001, slippage_rate=0.0005,
          train_ratio=0.7)


def test_backtest_always_in_with_filter_gives_exactly_the_mask(make_random_candles):
    candles = make_random_candles(12, seed=5)
    daily = FakeDaily(daily_close(candles["close"].to_numpy(), start="2021-01-01"))
    spec = {"name": "ma_regime", "params": {"period": 3}}
    mask = compute_filter(spec, candles, "1d", daily)
    assert 0 < mask.sum() < len(mask)  # the test is meaningful: the mask is neither all 0 nor all 1
    res = run_backtest(candles, "always_in", {}, filter=spec, load_daily=daily, **BT)
    assert res.signals.tolist() == mask.tolist()


def test_backtest_signals_are_product_of_strategy_and_mask(make_random_candles):
    candles = make_random_candles(60, seed=7)
    daily = FakeDaily(daily_close(candles["close"].to_numpy(), start="2021-01-01"))
    spec = {"name": "ma_regime", "params": {"period": 5}}
    params = {"fast": 3, "slow": 8}
    base = compute_signals("ema_cross", candles, params)
    mask = compute_filter(spec, candles, "1d", daily)
    res = run_backtest(candles, "ema_cross", params, filter=spec, load_daily=daily, **BT)
    assert res.signals.tolist() == (base * mask).tolist()
    assert (res.signals <= base).all()


def test_backtest_without_filter_unchanged(make_random_candles):
    candles = make_random_candles(40, seed=2)
    params = {"fast": 3, "slow": 8}
    res = run_backtest(candles, "ema_cross", params, **BT)
    assert res.signals.tolist() == compute_signals("ema_cross", candles, params).tolist()
    res2 = run_backtest(candles, "ema_cross", params, filter=None, load_daily=None, **BT)
    assert res2.simulation.equity.tolist() == res.simulation.equity.tolist()


def test_backtest_with_zero_mask_never_trades(make_candles):
    # a mask of all zeros (halving window): no trades, capital does not change
    closes = [100, 101, 102, 103, 104]
    c = make_candles(closes, closes, closes, closes, start="2021-12-01")  # inside the 2021-11..2022-11 window
    res = run_backtest(c, "always_in", {}, filter={"name": "halving_cycle"}, load_daily=None, **BT)
    assert res.signals.tolist() == [0] * 5
    assert res.simulation.equity.tolist() == [1000.0] * 5
    assert len(res.simulation.trades) == 0


def test_backtest_filter_uses_signal_then_next_open(make_candles):
    # Manual calculation: always_in + halving_cycle. 1d candles from 2021-11-08.
    # Close 11-08 -> 11-09, 11-09 -> 11-10: mask 1; the close of candle 11-10 -> exactly 11-11: mask 0.
    opens = [100, 100, 100, 100, 100]
    closes = [100, 100, 100, 100, 100]
    c = make_candles(opens, opens, opens, closes, start="2021-11-08")
    res = run_backtest(c, "always_in", {}, filter={"name": "halving_cycle"}, load_daily=None,
                       timeframe="1d", initial_capital=1000.0, fee_rate=0.001,
                       slippage_rate=0.0005, train_ratio=0.7)
    assert res.signals.tolist() == [1, 1, 0, 0, 0]
    t = res.simulation.trades
    assert len(t) == 1
    # entry at the open of the 2nd candle (signal on the closed 1st), exit at the open of the 4th
    assert t.iloc[0]["entry_time"] == ts("2021-11-09")
    assert t.iloc[0]["exit_time"] == ts("2021-11-11")
    # two fees and two slippages
    expected = 1000 * (1 - 0.001) / (100 * 1.0005) * (100 * 0.9995) * (1 - 0.001)
    assert t.iloc[0]["exit_value"] == pytest.approx(expected)
    assert res.simulation.equity.iloc[-1] == pytest.approx(expected)
