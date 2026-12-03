"""The "position size" layer in the backtester (decision #35): fractional weights, rebalancing, run_backtest."""

import numpy as np
import pandas as pd
import pytest

from bot.backtest import run_backtest, segment_metrics, simulate

CAP = 1000.0


def sig(values, candles):
    return pd.Series(values, index=candles.index)


def sim_args(fee=0.0, slip=0.0):
    return dict(initial_capital=CAP, fee_rate=fee, slippage_rate=slip)


def part_candles(make_candles, opens, closes):
    return make_candles(opens, closes, opens, closes)


def cycle_candles(make_candles):
    opens = [100, 100, 110, 120, 120]
    closes = [100, 105, 115, 118, 119]
    return make_candles(opens, closes, opens, closes)


# ---------- simulate: fractional weights ----------

def test_fractional_example_entry_scale_up_partial_sell_exit_hand_computed(make_candles):
    # targets after candles 0..3 close: 0.5, 1.0, 0.3, 0 -> executed at the open of candles 1..4
    opens = [100, 100, 110, 120, 90, 90]
    closes = [100, 105, 115, 100, 95, 95]
    c = part_candles(make_candles, opens, closes)
    f, s = 0.001, 0.0005
    sim = simulate(c, sig([0.5, 1.0, 0.3, 0.0, 0.0, 0.0], c), initial_capital=CAP,
                   fee_rate=f, slippage_rate=s, rebalance_threshold=0.1)

    # candle 1: buy for 500 at 100*1.0005, fee 0.1% of 500
    p1 = 100.05
    q1 = (500 - 0.5) / p1
    # candle 2: account value at the open = 500 + q1*110, weight ~0.52 -> up to 1.0: add with the remaining 500
    p2 = 110.055
    q2 = (500 - 0.5) / p2
    q = q1 + q2
    # candle 3: weight 1.0 -> 0.3: sell 0.7 coins at 120*0.9995
    net1 = 0.7 * q * 119.94 * 0.999
    q_left = 0.3 * q
    # candle 4: full exit at 90*0.9995
    net2 = q_left * 89.955 * 0.999
    exit_value = net1 + net2

    eq1 = 500 + q1 * 105
    eq2 = q * 115
    eq3 = net1 + q_left * 100
    assert sim.equity.tolist() == pytest.approx([1000, eq1, eq2, eq3, exit_value, exit_value])
    assert sim.weight.tolist() == pytest.approx([0, q1 * 105 / eq1, 1.0, q_left * 100 / eq3, 0, 0])
    assert sim.in_position.tolist() == [0, 1, 1, 1, 0, 0]
    assert sim.orders == 4  # buy, add-on, partial sell, full sell

    assert len(sim.trades) == 1 and sim.open_trade is None
    t = sim.trades.iloc[0]
    assert t["entry_time"] == c.index[1] and t["exit_time"] == c.index[4]
    assert t["entry_price"] == pytest.approx(p1)          # price of the first buy
    assert t["exit_price"] == pytest.approx(89.955)       # price of the final sell
    assert t["entry_value"] == pytest.approx(1000)        # 500 + 500
    assert t["exit_value"] == pytest.approx(exit_value)   # partial + final sell
    assert t["pnl_pct"] == pytest.approx((exit_value / 1000 - 1) * 100)


def test_change_below_threshold_does_not_trade_above_threshold_does(make_candles):
    c = part_candles(make_candles, [100] * 4, [100] * 4)
    # weight 0.5; target 0.55 -> deviation 0.05 < 0.1: no order
    small = simulate(c, sig([0.5, 0.55, 0.55, 0.55], c), **sim_args(), rebalance_threshold=0.1)
    assert small.orders == 1
    assert small.weight.tolist() == pytest.approx([0, 0.5, 0.5, 0.5])
    # target 0.65 -> deviation 0.15 > 0.1: add up to 0.65
    big = simulate(c, sig([0.5, 0.65, 0.65, 0.65], c), **sim_args(), rebalance_threshold=0.1)
    assert big.orders == 2
    assert big.weight.tolist() == pytest.approx([0, 0.5, 0.65, 0.65])


def test_deviation_exactly_equal_to_threshold_does_not_trade(make_candles):
    c = part_candles(make_candles, [100] * 4, [100] * 4)
    # weight exactly 0.5, target 0.75, threshold 0.25: the "strictly greater" condition is not met
    s = simulate(c, sig([0.5, 0.75, 0.75, 0.75], c), **sim_args(), rebalance_threshold=0.25)
    assert s.orders == 1
    assert s.weight.tolist() == pytest.approx([0, 0.5, 0.5, 0.5])


def test_downward_change_below_threshold_does_not_sell(make_candles):
    c = part_candles(make_candles, [100] * 4, [100] * 4)
    s = simulate(c, sig([0.5, 0.45, 0.45, 0.45], c), **sim_args(), rebalance_threshold=0.1)
    assert s.orders == 1
    assert s.weight.tolist() == pytest.approx([0, 0.5, 0.5, 0.5])


def test_downward_change_above_threshold_sells_down_to_target(make_candles):
    c = part_candles(make_candles, [100] * 4, [100] * 4)
    s = simulate(c, sig([0.8, 0.5, 0.5, 0.5], c), **sim_args(), rebalance_threshold=0.1)
    assert s.orders == 2
    assert s.weight.tolist() == pytest.approx([0, 0.8, 0.5, 0.5])
    assert s.equity.tolist() == pytest.approx([1000] * 4)  # without costs the price does not change the account


def test_threshold_zero_rebalances_every_change(make_candles):
    c = part_candles(make_candles, [100] * 4, [100] * 4)
    s = simulate(c, sig([0.5, 0.55, 0.6, 0.6], c), **sim_args(), rebalance_threshold=0.0)
    assert s.orders == 3
    assert s.weight.tolist() == pytest.approx([0, 0.5, 0.55, 0.6])


def test_threshold_does_not_block_entry_from_zero_or_full_exit(make_candles):
    c = part_candles(make_candles, [100] * 5, [100] * 5)
    # entry with weight 0.05 (below the 0.9 threshold) still happens, target 0 sells everything
    s = simulate(c, sig([0.05, 0.05, 0.0, 0.0, 0.0], c), **sim_args(), rebalance_threshold=0.9)
    assert s.weight.tolist() == pytest.approx([0, 0.05, 0.05, 0, 0])
    assert s.orders == 2
    assert len(s.trades) == 1


def test_partial_sell_keeps_trade_open(make_candles):
    c = part_candles(make_candles, [100] * 4, [100] * 4)
    s = simulate(c, sig([1.0, 0.5, 0.5, 0.5], c), **sim_args(), rebalance_threshold=0.1)
    assert len(s.trades) == 0            # there was no full exit
    assert s.open_trade is not None
    assert s.open_trade["entry_value"] == pytest.approx(1000)
    assert s.orders == 2
    assert s.weight.tolist() == pytest.approx([0, 1.0, 0.5, 0.5])


def test_two_separate_trades_each_have_own_values(make_candles):
    c = part_candles(make_candles, [100] * 6, [100] * 6)
    s = simulate(c, sig([1, 0, 1, 0, 0, 0], c), **sim_args(), rebalance_threshold=0.1)
    assert len(s.trades) == 2
    assert s.orders == 4
    assert s.trades["entry_value"].tolist() == pytest.approx([1000, 1000])
    assert s.trades["exit_value"].tolist() == pytest.approx([1000, 1000])


def test_partial_proceeds_do_not_leak_into_next_trade(make_candles):
    # first trade: entry 1.0, partly down to 0.5, exit; the second is a plain entry/exit
    c = part_candles(make_candles, [100] * 8, [100] * 8)
    s = simulate(c, sig([1, 0.5, 0, 0, 1, 0, 0, 0], c), **sim_args(), rebalance_threshold=0.1)
    assert len(s.trades) == 2
    assert s.trades["exit_value"].tolist() == pytest.approx([1000, 1000])
    assert s.trades["pnl_pct"].tolist() == pytest.approx([0, 0])


def test_fractional_target_with_costs_never_makes_equity_negative(make_random_candles):
    c = make_random_candles(200, seed=5)
    rng = np.random.default_rng(1)
    weights = pd.Series(rng.uniform(0, 1, len(c)), index=c.index)
    s = simulate(c, weights, **sim_args(0.001, 0.0005), rebalance_threshold=0.05)
    assert (s.equity > 0).all()
    assert ((s.weight >= 0) & (s.weight <= 1 + 1e-12)).all()


def test_full_target_with_threshold_zero_does_not_buy_on_borrowed_money(make_random_candles):
    c = make_random_candles(100, seed=6)
    s = simulate(c, pd.Series(1.0, index=c.index), **sim_args(0.001, 0.0005),
                 rebalance_threshold=0.0)
    assert (s.weight <= 1 + 1e-12).all()
    # after the first buy cash = 0: nothing to add with, nothing to sell -> one order
    assert s.orders == 1


def test_binary_signals_give_same_result_with_any_threshold(make_random_candles):
    c = make_random_candles(120, seed=7)
    rng = np.random.default_rng(3)
    signals = pd.Series((rng.uniform(size=len(c)) > 0.5).astype(int), index=c.index)
    a = simulate(c, signals, **sim_args(0.001, 0.0005))
    b = simulate(c, signals, **sim_args(0.001, 0.0005), rebalance_threshold=0.3)
    assert a.equity.tolist() == pytest.approx(b.equity.tolist())
    assert len(a.trades) == len(b.trades)
    assert a.orders == b.orders == 2 * len(a.trades) + (1 if a.open_trade else 0)


def test_binary_orders_count_for_simple_cycle(make_candles):
    c = cycle_candles(make_candles)
    s = simulate(c, sig([0, 1, 1, 0, 0], c), **sim_args())
    assert s.orders == 2
    assert s.weight.tolist() == pytest.approx([0, 0, 1, 1, 0])


def test_first_candle_target_is_ignored_no_position_on_candle_0(make_candles):
    c = part_candles(make_candles, [100, 100, 100], [100, 100, 100])
    s = simulate(c, sig([1.0, 1.0, 1.0], c), **sim_args())
    assert s.weight.iloc[0] == 0 and s.in_position.iloc[0] == 0


@pytest.mark.parametrize("bad", [-0.01, 1.01, float("nan"), float("inf"), -float("inf")])
def test_fractional_weight_out_of_range_raises(make_candles, bad):
    c = part_candles(make_candles, [100] * 3, [100] * 3)
    with pytest.raises(ValueError):
        simulate(c, sig([0.5, bad, 0.5], c), **sim_args())


@pytest.mark.parametrize("bad", [-0.1, 1, 1.5, True])
def test_rebalance_threshold_out_of_range_raises(make_candles, bad):
    c = part_candles(make_candles, [100] * 3, [100] * 3)
    with pytest.raises(ValueError):
        simulate(c, sig([0.5, 0.5, 0.5], c), **sim_args(), rebalance_threshold=bad)


def test_exposure_pct_is_mean_weight_for_fractional(make_candles):
    c = part_candles(make_candles, [100] * 4, [100] * 4)
    s = simulate(c, sig([0.5, 0.5, 0.5, 0.5], c), **sim_args())
    assert segment_metrics(s, 0, 4, "1d")["exposure_pct"] == pytest.approx(37.5)  # (0+.5+.5+.5)/4
    assert segment_metrics(s, 2, 4, "1d")["exposure_pct"] == pytest.approx(50.0)


def test_exposure_pct_for_binary_is_share_of_time_in_position(make_candles):
    c = cycle_candles(make_candles)
    s = simulate(c, sig([0, 1, 1, 0, 0], c), **sim_args())
    assert segment_metrics(s, 0, 5, "1d")["exposure_pct"] == pytest.approx(40.0)  # 2 of 5


# ---------- run_backtest with a position size layer ----------

VOL = {"name": "vol_target", "params": {"target_vol": 0.4, "lookback_days": 5,
                                         "rebalance_threshold": 0.2}}


def rb(candles, strategy="ema_cross", params=None, **kw):
    return run_backtest(candles, strategy, {"fast": 3, "slow": 8} if params is None else params,
                        timeframe="1d", initial_capital=CAP, fee_rate=0.001,
                        slippage_rate=0.0005, train_ratio=0.7, **kw)


def test_run_backtest_without_sizing_has_old_fields(make_random_candles):
    c = make_random_candles(80, seed=11)
    r = rb(c)
    assert r.sizing_weights is None
    assert r.rebalance_threshold == 0.0
    assert r.weights.tolist() == r.signals.astype(float).tolist()
    assert r.weights.dtype == float
    old = simulate(c, r.signals, **sim_args(0.001, 0.0005))
    assert r.simulation.equity.tolist() == pytest.approx(old.equity.tolist())


def test_run_backtest_with_sizing_signals_stay_binary_and_weights_are_product(make_random_candles):
    c = make_random_candles(80, seed=11)
    plain = rb(c)
    r = rb(c, sizing=VOL)
    assert set(r.signals.unique()) <= {0, 1}
    assert r.signals.tolist() == plain.signals.tolist()     # the layer does not change the signals
    assert r.rebalance_threshold == 0.2
    assert r.sizing_weights is not None and r.sizing_weights.index.equals(c.index)
    assert r.weights.tolist() == pytest.approx((r.signals * r.sizing_weights).tolist())
    assert ((r.weights >= 0) & (r.weights <= 1)).all()
    assert (r.sizing_weights.iloc[:5] == 0).all()           # warm-up
    # and the backtest executed exactly these weights
    sim = simulate(c, r.weights, **sim_args(0.001, 0.0005), rebalance_threshold=0.2)
    assert r.simulation.equity.tolist() == pytest.approx(sim.equity.tolist())
    assert r.simulation.orders == sim.orders


def test_run_backtest_with_sizing_differs_from_plain(make_random_candles):
    c = make_random_candles(120, seed=12)
    plain, sized = rb(c), rb(c, sizing=VOL)
    assert sized.segments["full"]["return_pct"] != pytest.approx(plain.segments["full"]["return_pct"])
    assert sized.segments["full"]["exposure_pct"] < plain.segments["full"]["exposure_pct"]


def test_run_backtest_always_in_with_vol_target_has_fractional_exposure(make_random_candles):
    # daily σ of random_candles ~2% -> annual ~38%+, weight about 1 or less; not above 1
    c = make_random_candles(300, seed=13)
    r = rb(c, strategy="always_in", params={}, sizing=VOL)
    assert r.simulation.weight.max() <= 1 + 1e-12
    assert r.segments["full"]["exposure_pct"] < 100


@pytest.mark.parametrize("delay", [1, 3])
def test_run_backtest_delay_shifts_signals_weights_and_sizing(make_random_candles, delay):
    c = make_random_candles(80, seed=11)
    base = rb(c, sizing=VOL)
    r = rb(c, sizing=VOL, delay=delay)
    for name in ("signals", "weights", "sizing_weights"):
        a, b = getattr(base, name), getattr(r, name)
        assert (b.iloc[:delay] == 0).all()
        assert b.iloc[delay:].tolist() == pytest.approx(a.iloc[:-delay].tolist())


def test_run_backtest_delay_without_sizing_keeps_sizing_none(make_random_candles):
    c = make_random_candles(40, seed=11)
    r = rb(c, delay=2)
    assert r.sizing_weights is None and r.rebalance_threshold == 0.0


def test_run_backtest_bad_sizing_raises(make_random_candles):
    c = make_random_candles(40)
    with pytest.raises(ValueError):
        rb(c, sizing={"name": "magic", "params": {}})
    with pytest.raises(ValueError):
        rb(c, sizing={"name": "vol_target", "params": {"max_weight": 2}})
