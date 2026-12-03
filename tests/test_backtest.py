"""Tests of the bot.backtest backtester. Numbers were computed by hand on small data."""

import numpy as np
import pandas as pd
import pytest

from bot.backtest import (
    TRADE_COLUMNS,
    Simulation,
    max_drawdown_pct,
    run_backtest,
    segment_metrics,
    sharpe_ratio,
    simulate,
    split_index,
    year_ranges,
)

CAP = 1000.0


def sig(values, candles):
    return pd.Series(values, index=candles.index)


def sim_args(fee=0.0, slip=0.0):
    return dict(initial_capital=CAP, fee_rate=fee, slippage_rate=slip)


def cycle_candles(make_candles):
    # candles 0..4: buy at open[2]=110, sell at open[4]=120
    opens = [100, 100, 110, 120, 120]
    closes = [100, 105, 115, 118, 119]
    return make_candles(opens, closes, opens, closes)


# ---------- simulate: full cycle by hand ----------

def test_full_cycle_with_fee_and_slippage_hand_computed(make_candles):
    c = cycle_candles(make_candles)
    # signal on candle 1 -> buy at the open of candle 2; signal 0 on candle 3 -> sell at the open of candle 4
    s = simulate(c, sig([0, 1, 1, 0, 0], c), **sim_args(0.001, 0.0005))

    buy_price = 110 * 1.0005                 # 110.055
    qty = (1000 - 1000 * 0.001) / buy_price  # 999 / 110.055
    sell_price = 120 * 0.9995                # 119.94
    exit_value = qty * sell_price * 0.999

    assert qty == pytest.approx(9.07728, rel=1e-5)
    assert exit_value == pytest.approx(1087.64, abs=0.01)  # 9.07728 * 119.94 * 0.999

    expected_equity = [1000, 1000, qty * 115, qty * 118, exit_value]
    assert s.equity.tolist() == pytest.approx(expected_equity)
    assert s.in_position.tolist() == [0, 0, 1, 1, 0]

    assert len(s.trades) == 1
    t = s.trades.iloc[0]
    assert list(s.trades.columns) == TRADE_COLUMNS
    assert t["entry_time"] == c.index[2]
    assert t["exit_time"] == c.index[4]
    assert t["entry_price"] == pytest.approx(110.055)
    assert t["entry_value"] == pytest.approx(1000)
    assert t["exit_price"] == pytest.approx(119.94)
    assert t["exit_value"] == pytest.approx(exit_value)
    assert t["pnl_pct"] == pytest.approx((exit_value / 1000 - 1) * 100)
    assert s.open_trade is None


def test_buy_hold_hand_computed(make_candles):
    c = cycle_candles(make_candles)
    s = simulate(c, sig([0] * 5, c), **sim_args(0.001, 0.0005))
    qty_bh = 1000 * 0.999 / (100 * 1.0005)
    assert s.buy_hold.tolist() == pytest.approx([qty_bh * x for x in [100, 105, 115, 118, 119]])


def test_fee_is_charged_on_entry_and_exit(make_candles):
    # Flat price 100, fee 1%, no slippage.
    # Entry: 1000 - 10 = 990 -> 9.9 coins. Exit: 9.9*100=990, minus 1% = 980.1.
    c = make_candles([100] * 4, [100] * 4, [100] * 4, [100] * 4)
    s = simulate(c, sig([1, 0, 0, 0], c), **sim_args(fee=0.01))
    assert s.equity.tolist() == pytest.approx([1000, 990, 980.1, 980.1])
    t = s.trades.iloc[0]
    assert t["exit_value"] == pytest.approx(980.1)
    assert t["pnl_pct"] == pytest.approx(-1.99)


def test_slippage_hurts_both_entry_and_exit(make_candles):
    # fee=0, slip=1%, price 100: buy at 101, sell at 99
    c = make_candles([100] * 4, [100] * 4, [100] * 4, [100] * 4)
    s = simulate(c, sig([1, 0, 0, 0], c), **sim_args(slip=0.01))
    t = s.trades.iloc[0]
    assert t["entry_price"] == pytest.approx(101)
    assert t["exit_price"] == pytest.approx(99)
    assert t["exit_value"] == pytest.approx(1000 / 101 * 99)


# ---------- simulate: no lookahead and edge cases ----------

def test_signal_on_candle_executes_at_next_open_not_same_candle(make_candles):
    # The signal of candle 0 is executed at the open of candle 1 (50), not at the open/close of candle 0
    opens = [10, 50, 50, 50]
    closes = [10, 50, 60, 60]
    c = make_candles(opens, closes, opens, closes)
    s = simulate(c, sig([1, 1, 1, 1], c), **sim_args())
    assert s.in_position.tolist() == [0, 1, 1, 1]
    assert s.trades.empty
    assert s.open_trade["entry_time"] == c.index[1]
    assert s.open_trade["entry_price"] == pytest.approx(50)
    assert s.equity.tolist() == pytest.approx([1000, 1000, 1200, 1200])


def test_no_trade_on_first_candle_ever(make_candles):
    c = make_candles([5, 6], [5, 6], [5, 6], [5, 6])
    s = simulate(c, sig([1, 1], c), **sim_args())
    assert s.in_position.iloc[0] == 0
    assert s.open_trade["entry_time"] == c.index[1]


def test_last_candle_signal_is_not_executed(make_candles):
    c = make_candles([10] * 4, [10] * 4, [10] * 4, [10] * 4)
    s = simulate(c, sig([0, 0, 0, 1], c), **sim_args())
    assert s.trades.empty and s.open_trade is None
    assert s.in_position.tolist() == [0, 0, 0, 0]
    assert s.equity.tolist() == pytest.approx([1000] * 4)


def test_exit_signal_on_last_candle_is_not_executed(make_candles):
    c = make_candles([10] * 4, [10] * 4, [10] * 4, [10] * 4)
    s = simulate(c, sig([1, 1, 1, 0], c), **sim_args())
    assert s.in_position.tolist() == [0, 1, 1, 1]
    assert s.trades.empty
    assert s.open_trade is not None


def test_open_trade_is_not_in_trades(make_candles):
    c = make_candles([10] * 4, [10] * 4, [10] * 4, [10] * 4)
    s = simulate(c, sig([0, 1, 1, 1], c), **sim_args())
    assert len(s.trades) == 0
    assert s.open_trade["entry_time"] == c.index[2]
    assert s.open_trade["entry_value"] == pytest.approx(1000)


def test_always_zero_keeps_capital_and_makes_no_trades(make_random_candles):
    c = make_random_candles(50, seed=2)
    s = simulate(c, sig([0] * 50, c), **sim_args(0.001, 0.0005))
    assert s.equity.tolist() == pytest.approx([1000] * 50)
    assert s.trades.empty and s.open_trade is None
    assert (s.in_position == 0).all()


def test_zero_fee_zero_slippage_flat_price_keeps_equity(make_candles):
    # Constant buys and sells at one price without costs change nothing
    c = make_candles([100] * 8, [100] * 8, [100] * 8, [100] * 8)
    s = simulate(c, sig([1, 0, 1, 0, 1, 0, 1, 0], c), **sim_args())
    assert s.equity.tolist() == pytest.approx([1000] * 8)
    assert len(s.trades) >= 2
    assert (s.trades["pnl_pct"].abs() < 1e-9).all()


def test_always_one_is_buy_hold_when_open_is_flat(make_candles):
    # The entry price equals the open price of candle 0 -> "always 1" matches buy & hold from candle 1
    opens = [100, 100, 100, 100, 100]
    closes = [100, 110, 90, 120, 130]
    c = make_candles(opens, closes, opens, closes)
    s = simulate(c, sig([1] * 5, c), **sim_args(0.001, 0.0005))
    assert s.equity.iloc[0] == pytest.approx(1000)
    assert s.equity.iloc[1:].tolist() == pytest.approx(s.buy_hold.iloc[1:].tolist())


def test_always_one_differs_from_buy_hold_only_by_entry_candle(make_random_candles):
    c = make_random_candles(40, seed=5)
    fee, slip = 0.001, 0.0005
    s = simulate(c, sig([1] * 40, c), **sim_args(fee, slip))
    # entry at open[1], buy & hold at open[0]: the ratio is constant and equals open0/open1
    ratio = (s.equity.iloc[1:] / s.buy_hold.iloc[1:]).to_numpy()
    assert ratio == pytest.approx(c["open"].iloc[0] / c["open"].iloc[1])


def test_equity_never_negative_with_heavy_costs(make_random_candles):
    c = make_random_candles(200, seed=11)
    rng = np.random.default_rng(1)
    s = simulate(c, sig(rng.integers(0, 2, 200), c), **sim_args(0.05, 0.02))
    assert (s.equity >= 0).all()
    assert (s.buy_hold >= 0).all()


def test_single_candle_has_no_trades(make_candles):
    c = make_candles([10], [10], [10], [10])
    s = simulate(c, sig([1], c), **sim_args(0.001, 0.0005))
    assert s.equity.tolist() == [1000]
    assert s.trades.empty


def test_empty_candles_raise(make_candles):
    c = make_candles([], [], [], [])
    with pytest.raises(ValueError):
        simulate(c, pd.Series([], index=c.index, dtype=int), **sim_args())


def test_mismatched_signal_index_raises(make_candles):
    c = make_candles([10] * 3, [10] * 3, [10] * 3, [10] * 3)
    with pytest.raises(ValueError):
        simulate(c, pd.Series([0, 0, 0], index=[0, 1, 2]), **sim_args())
    with pytest.raises(ValueError):
        simulate(c, sig([0, 0], c.iloc[:2]), **sim_args())


# ---------- metrics ----------

def test_max_drawdown_examples():
    assert max_drawdown_pct(np.array([100, 120, 90, 130.0])) == pytest.approx(-25.0)
    assert max_drawdown_pct(np.array([100, 110, 120.0])) == 0.0
    assert max_drawdown_pct(np.array([100.0])) == 0.0
    # the drawdown is measured from the LAST peak before the drop, and the deepest one is chosen among all
    assert max_drawdown_pct(np.array([100, 50, 200, 150, 180.0])) == pytest.approx(-50.0)


def test_sharpe_hand_computed():
    # returns: +0.1, -0.1, +0.1 -> mean 1/30, std(ddof=1) = sqrt(0.0133333)
    curve = np.array([100, 110, 99, 108.9])
    expected = (0.1 / 3) / np.sqrt(0.04 / 3) * 2
    assert sharpe_ratio(curve, 4) == pytest.approx(expected)
    assert expected == pytest.approx(0.57735, rel=1e-4)


def test_sharpe_zero_for_flat_curve_and_short_curves():
    assert sharpe_ratio(np.array([100.0, 100, 100, 100]), 365) == 0.0
    assert sharpe_ratio(np.array([100.0, 110.0]), 365) == 0.0
    assert sharpe_ratio(np.array([100.0]), 365) == 0.0
    assert sharpe_ratio(np.array([]), 365) == 0.0


def test_sharpe_scales_with_sqrt_periods():
    curve = np.array([100, 103, 101, 106, 104.0])
    assert sharpe_ratio(curve, 400) == pytest.approx(sharpe_ratio(curve, 100) * 2)


# ---------- segment_metrics ----------

def make_sim(candles):
    """Manual run: capital 100, 4 candles, 2 trades (win +10%, loss -5%)."""
    idx = candles.index
    trades = pd.DataFrame({
        "entry_time": [idx[0], idx[2]], "entry_price": [1.0, 1.0], "entry_value": [100.0, 100.0],
        "exit_time": [idx[1], idx[3]], "exit_price": [1.0, 1.0], "exit_value": [110.0, 95.0],
        "pnl_pct": [10.0, -5.0],
    })
    return Simulation(
        equity=pd.Series([110, 121, 60.5, 66.55], index=idx),
        buy_hold=pd.Series([100, 150, 120, 180.0], index=idx),
        in_position=pd.Series([1, 1, 0, 0], index=idx),
        trades=trades, open_trade=None, initial_capital=100.0)


@pytest.fixture
def manual_sim(make_candles):
    c = make_candles([1] * 4, [1] * 4, [1] * 4, [1] * 4)
    return make_sim(c), c


def test_segment_metrics_full_hand_computed(manual_sim):
    sim, c = manual_sim
    m = segment_metrics(sim, 0, 4, "1d")
    assert m["start"] == c.index[0] and m["end"] == c.index[3]
    assert m["candles"] == 4
    assert m["return_pct"] == pytest.approx(-33.45)           # 66.55/100 - 1
    assert m["buy_hold_pct"] == pytest.approx(80.0)           # 180/100 - 1
    assert m["max_dd_pct"] == pytest.approx(-50.0)            # 60.5 / 121 - 1
    assert m["bh_max_dd_pct"] == pytest.approx(-20.0)         # 120 / 150 - 1
    assert m["n_trades"] == 2
    assert m["win_rate_pct"] == pytest.approx(50.0)
    assert m["exposure_pct"] == pytest.approx(50.0)
    years = 4 / 365
    assert m["cagr_pct"] == pytest.approx((0.6655 ** (1 / years) - 1) * 100)
    # Sharpe from the curve [100,110,121,60.5,66.55]
    r = np.diff([100, 110, 121, 60.5, 66.55]) / np.array([100, 110, 121, 60.5])
    assert m["sharpe"] == pytest.approx(r.mean() / r.std(ddof=1) * np.sqrt(365))


def test_segment_metrics_second_part_uses_previous_close_as_base(manual_sim):
    sim, c = manual_sim
    m = segment_metrics(sim, 2, 4, "1d")
    # base = equity[1]=121 and buy_hold[1]=150, not the initial capital
    assert m["return_pct"] == pytest.approx((66.55 / 121 - 1) * 100)   # -45%
    assert m["buy_hold_pct"] == pytest.approx((180 / 150 - 1) * 100)   # +20%
    assert m["max_dd_pct"] == pytest.approx(-50.0)       # 60.5/121-1 (the base is part of the curve)
    assert m["bh_max_dd_pct"] == pytest.approx(-20.0)
    assert m["n_trades"] == 1            # only the trade with exit_time on candle 3
    assert m["win_rate_pct"] == pytest.approx(0.0)
    assert m["exposure_pct"] == pytest.approx(0.0)
    assert m["start"] == c.index[2] and m["candles"] == 2


def test_segment_returns_compound_to_full_return(manual_sim):
    sim, _ = manual_sim
    for split in (1, 2, 3):
        a = segment_metrics(sim, 0, split, "1d")
        b = segment_metrics(sim, split, 4, "1d")
        full = segment_metrics(sim, 0, 4, "1d")
        assert (1 + a["return_pct"] / 100) * (1 + b["return_pct"] / 100) == pytest.approx(
            1 + full["return_pct"] / 100)
        assert (1 + a["buy_hold_pct"] / 100) * (1 + b["buy_hold_pct"] / 100) == pytest.approx(
            1 + full["buy_hold_pct"] / 100)
        assert a["n_trades"] + b["n_trades"] == full["n_trades"]


def test_segment_returns_compound_on_random_simulation(make_random_candles):
    c = make_random_candles(100, seed=4)
    rng = np.random.default_rng(0)
    s = simulate(c, sig(rng.integers(0, 2, 100), c), **sim_args(0.001, 0.0005))
    full = segment_metrics(s, 0, 100, "4h")
    a, b = segment_metrics(s, 0, 70, "4h"), segment_metrics(s, 70, 100, "4h")
    assert (1 + a["return_pct"] / 100) * (1 + b["return_pct"] / 100) == pytest.approx(
        1 + full["return_pct"] / 100)
    assert a["n_trades"] + b["n_trades"] == full["n_trades"]


def test_segment_single_candle_is_valid(manual_sim):
    sim, _ = manual_sim
    m = segment_metrics(sim, 3, 4, "1d")
    assert m["candles"] == 1
    assert m["return_pct"] == pytest.approx((66.55 / 60.5 - 1) * 100)
    assert m["sharpe"] == 0.0


def test_segment_without_trades_has_zero_win_rate(make_candles):
    c = make_candles([10] * 4, [10] * 4, [10] * 4, [10] * 4)
    s = simulate(c, sig([0] * 4, c), **sim_args())
    m = segment_metrics(s, 0, 4, "1d")
    assert m["n_trades"] == 0 and m["win_rate_pct"] == 0.0 and m["exposure_pct"] == 0.0
    assert m["return_pct"] == pytest.approx(0.0)


@pytest.mark.parametrize("start,end", [(-1, 2), (2, 2), (3, 2), (0, 5), (4, 4)])
def test_segment_invalid_bounds_raise(manual_sim, start, end):
    sim, _ = manual_sim
    with pytest.raises(ValueError):
        segment_metrics(sim, start, end, "1d")


def test_total_loss_does_not_crash_cagr(make_candles):
    c = make_candles([1] * 3, [1] * 3, [1] * 3, [1] * 3)
    sim = Simulation(equity=pd.Series([50, 10, 0.0], index=c.index),
                     buy_hold=pd.Series([1, 1, 1.0], index=c.index),
                     in_position=pd.Series([1, 1, 1], index=c.index),
                     trades=pd.DataFrame(columns=TRADE_COLUMNS), open_trade=None,
                     initial_capital=100.0)
    m = segment_metrics(sim, 0, 3, "1d")
    assert m["return_pct"] == pytest.approx(-100.0)
    assert m["cagr_pct"] == pytest.approx(-100.0)


# ---------- split_index / year_ranges ----------

@pytest.mark.parametrize("n,ratio,expected", [
    (10, 0.7, 7), (10, 0.75, 7), (3, 0.7, 2), (2, 0.5, 1),
    (10, 0.0, 1),    # the train part is not empty
    (10, 1.0, 9),    # the test part is not empty
    (10, 0.01, 1), (10, 0.99, 9),
])
def test_split_index(n, ratio, expected):
    assert split_index(n, ratio) == expected


@pytest.mark.parametrize("n", [0, 1, -3])
def test_split_index_too_few_candles_raises(n):
    with pytest.raises(ValueError):
        split_index(n, 0.7)


def test_year_ranges_hand_computed():
    idx = pd.DatetimeIndex(["2019-12-31", "2020-01-01", "2020-06-01", "2021-01-01"], tz="UTC")
    assert year_ranges(idx) == [(2019, 0, 1), (2020, 1, 3), (2021, 3, 4)]


def test_year_ranges_single_year_and_boundary_hour():
    idx = pd.date_range("2020-12-31 22:00", periods=5, freq="1h", tz="UTC")
    # 22:00, 23:00 in 2020; 00:00, 01:00, 02:00 in 2021
    assert year_ranges(idx) == [(2020, 0, 2), (2021, 2, 5)]
    one = pd.date_range("2020-03-01", periods=3, freq="1D", tz="UTC")
    assert year_ranges(one) == [(2020, 0, 3)]


def test_year_ranges_cover_everything_without_overlap():
    idx = pd.date_range("2018-11-01", periods=900, freq="1D", tz="UTC")
    ranges = year_ranges(idx)
    assert ranges[0][1] == 0 and ranges[-1][2] == 900
    for (_, _, e1), (_, s2, _) in zip(ranges[:-1], ranges[1:]):
        assert e1 == s2
    assert [y for y, _, _ in ranges] == [2018, 2019, 2020, 2021]


# ---------- run_backtest ----------

def donchian_run_candles(make_candles):
    high = [10, 11, 12, 13, 12, 9.5, 14]
    low = [8, 9, 10, 11, 8.5, 8, 9]
    close = [9, 10, 12, 12.5, 9, 9.2, 14]
    opens = [9, 10, 11, 12.5, 12, 9.5, 9.2]
    return make_candles(opens, high, low, close)


def run_donchian(c, ratio=0.7):
    return run_backtest(c, "donchian_breakout", {"entry_period": 2, "exit_period": 2},
                        timeframe="1d", initial_capital=CAP, fee_rate=0.0,
                        slippage_rate=0.0, train_ratio=ratio)


def test_run_backtest_hand_computed_no_costs(make_candles):
    c = donchian_run_candles(make_candles)
    r = run_donchian(c)
    # signals [0,0,1,1,0,0,1]: buy at open[3]=12.5 (80 coins), sell at open[5]=9.5 -> 760
    assert r.signals.tolist() == [0, 0, 1, 1, 0, 0, 1]
    assert r.simulation.equity.tolist() == pytest.approx([1000, 1000, 1000, 1000, 720, 760, 760])
    assert r.simulation.trades["pnl_pct"].tolist() == pytest.approx([-24.0])
    assert r.simulation.open_trade is None  # the signal of the last candle is not executed

    full = r.segments["full"]
    assert full["return_pct"] == pytest.approx(-24.0)
    assert full["buy_hold_pct"] == pytest.approx((14 / 9 - 1) * 100)
    assert full["n_trades"] == 1 and full["win_rate_pct"] == 0.0

    # split = int(7*0.7)=4: train candles 0..3, test 4..6
    assert r.split_time == c.index[4]
    train, test = r.segments["train"], r.segments["test"]
    assert train["candles"] == 4 and test["candles"] == 3
    assert train["return_pct"] == pytest.approx(0.0)
    assert test["return_pct"] == pytest.approx(-24.0)
    assert train["n_trades"] == 0 and test["n_trades"] == 1
    assert test["buy_hold_pct"] == pytest.approx((14 / 12.5 - 1) * 100)
    assert test["start"] == c.index[4] and train["end"] == c.index[3]


def test_run_backtest_years_and_keys(make_candles):
    c = make_candles([10] * 6, [10] * 6, [10] * 6, [10] * 6, start="2020-12-29")
    r = run_backtest(c, "ema_cross", {"fast": 1, "slow": 2}, timeframe="1d",
                     initial_capital=CAP, fee_rate=0.001, slippage_rate=0.0005, train_ratio=0.5)
    assert set(r.segments) == {"full", "train", "test"}
    assert [y["year"] for y in r.years] == [2020, 2021]
    assert [y["candles"] for y in r.years] == [3, 3]   # Dec 29, 30, 31 and Jan 1, 2, 3
    for y in r.years:
        assert "return_pct" in y and "buy_hold_pct" in y
    assert r.split_time == c.index[3]


def test_run_backtest_year_returns_compound_to_full(make_random_candles):
    c = make_random_candles(800, seed=8, start="2020-01-01")
    r = run_backtest(c, "ema_cross", {"fast": 5, "slow": 20}, timeframe="1d",
                     initial_capital=CAP, fee_rate=0.001, slippage_rate=0.0005, train_ratio=0.7)
    total, bh = 1.0, 1.0
    for y in r.years:
        total *= 1 + y["return_pct"] / 100
        bh *= 1 + y["buy_hold_pct"] / 100
    assert total == pytest.approx(1 + r.segments["full"]["return_pct"] / 100)
    assert bh == pytest.approx(1 + r.segments["full"]["buy_hold_pct"] / 100)
    assert r.segments["train"]["candles"] + r.segments["test"]["candles"] == 800


def test_run_backtest_unknown_strategy_raises(make_random_candles):
    with pytest.raises(ValueError):
        run_backtest(make_random_candles(10), "nope", {}, timeframe="1d", initial_capital=CAP,
                     fee_rate=0.0, slippage_rate=0.0, train_ratio=0.7)


def test_run_backtest_single_candle_raises(make_random_candles):
    with pytest.raises(ValueError):
        run_backtest(make_random_candles(1), "ema_cross", {"fast": 1, "slow": 2}, timeframe="1d",
                     initial_capital=CAP, fee_rate=0.0, slippage_rate=0.0, train_ratio=0.7)
