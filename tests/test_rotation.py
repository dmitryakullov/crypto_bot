"""Tests of bot/rotation.py (rotation of two coins, decision #38) and the rotations section of the config."""

import copy
import json

import numpy as np
import pandas as pd
import pytest

from bot.backtest import segment_metrics
from bot.config import DEFAULT_CONFIG_PATH, ConfigError, load_config, validate_config
from bot.rotation import align, lookback_candles, run_rotation, simulate_rotation, targets


def series(values, start="2021-01-01"):
    idx = pd.date_range(start, periods=len(values), freq="1D", tz="UTC", name="time")
    return pd.Series(np.asarray(values, dtype=float), index=idx)


# ---------- lookback_candles ----------

@pytest.mark.parametrize("tf,mult", [("1d", 1), ("4h", 6), ("1h", 24)])
def test_lookback_candles_scales_with_timeframe(tf, mult):
    assert lookback_candles(90, tf) == 90 * mult
    assert lookback_candles(1, tf) == mult


@pytest.mark.parametrize("bad", [0, -5, True, False, 1.5, "30", None])
def test_lookback_candles_rejects_bad_days(bad):
    with pytest.raises(ValueError):
        lookback_candles(bad, "1d")


# ---------- align ----------

def test_align_keeps_only_common_times_sorted(make_candles):
    a = make_candles([1] * 6, [1] * 6, [1] * 6, [1] * 6, start="2021-01-01")       # 01..06
    b = make_candles([2] * 6, [2] * 6, [2] * 6, [2] * 6, start="2021-01-03")       # 03..08
    aa, bb = align(a, b.iloc[::-1])  # b in reverse order
    expected = pd.date_range("2021-01-03", "2021-01-06", freq="1D", tz="UTC")
    assert list(aa.index) == list(expected) and list(bb.index) == list(expected)
    assert (aa["open"] == 1).all() and (bb["open"] == 2).all()


def test_align_fewer_than_two_common_candles_raises(make_candles):
    a = make_candles([1] * 3, [1] * 3, [1] * 3, [1] * 3, start="2021-01-01")
    b = make_candles([2] * 3, [2] * 3, [2] * 3, [2] * 3, start="2021-01-03")  # only 03 is common
    with pytest.raises(ValueError):
        align(a, b)
    with pytest.raises(ValueError):
        align(a, a.iloc[:0])


def test_align_exactly_two_common_is_ok(make_candles):
    a = make_candles([1] * 3, [1] * 3, [1] * 3, [1] * 3, start="2021-01-01")
    b = make_candles([2] * 3, [2] * 3, [2] * 3, [2] * 3, start="2021-01-02")
    aa, bb = align(a, b)
    assert len(aa) == len(bb) == 2


# ---------- targets ----------

def test_targets_leader_by_momentum_hand_calc():
    # lookback=2. Momentum of A: i2 +21%, i3 0%, i4 -17.4%, i5 -18.2%; B: 0, +20%, +30%, +16.7%
    a = series([100, 110, 121, 110, 100, 90])
    b = series([100, 100, 100, 120, 130, 140])
    for cash in (False, True):
        t = targets(a, b, lookback=2, cash_filter=cash)
        assert list(t) == [0, 0, 1, 2, 2, 2]


def test_targets_warmup_is_cash_even_without_filter():
    a = series([100, 101, 102, 103])
    b = series([100, 100, 100, 100])
    t = targets(a, b, lookback=3, cash_filter=False)
    assert list(t) == [0, 0, 0, 1]


def test_targets_cash_filter_when_leader_negative():
    a = series([100, 90, 80])      # -10%, -11.1%
    b = series([100, 95, 85])      # -5%, -10.5%
    assert list(targets(a, b, lookback=1, cash_filter=True)) == [0, 0, 0]
    assert list(targets(a, b, lookback=1, cash_filter=False)) == [0, 2, 2]


def test_targets_cash_filter_zero_momentum_goes_to_cash():
    a = series([100, 100])
    b = series([100, 100])
    assert list(targets(a, b, lookback=1, cash_filter=True)) == [0, 0]


def test_targets_tie_from_cash_picks_a():
    a = series([100, 100])
    b = series([100, 100])
    assert list(targets(a, b, lookback=1, cash_filter=False)) == [0, 1]


def test_targets_tie_keeps_currently_held_asset():
    # i1: B leads (+100% vs 0), i2 and i3: momenta are exactly equal (+100%) -> we stay in B
    a = series([100, 100, 200, 400])
    b = series([100, 200, 400, 800])
    assert list(targets(a, b, lookback=1, cash_filter=False)) == [0, 2, 2, 2]
    # mirrored: we hold A, on a tie we stay in A
    assert list(targets(b, a, lookback=1, cash_filter=False)) == [0, 1, 1, 1]


def test_targets_no_lookahead():
    rng = np.random.default_rng(3)
    a = series(100 * np.exp(np.cumsum(rng.normal(0, 0.03, 40))))
    b = series(100 * np.exp(np.cumsum(rng.normal(0, 0.03, 40))))
    base = targets(a, b, lookback=5, cash_filter=True)
    k = 20
    a2, b2 = a.copy(), b.copy()
    a2.iloc[k + 1:] *= 7.0
    b2.iloc[k + 1:] = 1.0
    changed = targets(a2, b2, lookback=5, cash_filter=True)
    assert list(base.iloc[:k + 1]) == list(changed.iloc[:k + 1])


def test_targets_bad_input():
    a = series([100, 101, 102])
    b = series([100, 101, 102], start="2021-01-02")
    with pytest.raises(ValueError):
        targets(a, b, lookback=1, cash_filter=False)
    for bad in (0, -1, 1.5, True, "2"):
        with pytest.raises(ValueError):
            targets(a, a, lookback=bad, cash_filter=False)


# ---------- simulate_rotation: manual example ----------

FEE, SLIP, CAP = 0.01, 0.02, 1000.0


def hand_candles(make_candles):
    a_open = [100, 100, 110, 120, 130, 140, 150]
    a_close = [100, 105, 115, 125, 135, 145, 155]
    b_open = [10, 10, 10, 12, 12, 11, 11]
    b_close = [10, 10, 11, 12.5, 12, 11, 11]
    a = make_candles(a_open, np.maximum(a_open, a_close) + 1, np.minimum(a_open, a_close) - 1, a_close)
    b = make_candles(b_open, np.maximum(b_open, b_close) + 1, np.minimum(b_open, b_close) - 1, b_close)
    return a, b


# targets by closed candles 0..5: entry A (executed at open1), A->B (open3), B->A (open5), exit (open6)
HAND_TARGET = [1, 1, 2, 2, 1, 0, 0]


def test_simulate_hand_example_direct_switch(make_candles):
    a, b = hand_candles(make_candles)
    target = pd.Series(HAND_TARGET, index=a.index)
    sim, holding, switches = simulate_rotation(a, b, target, initial_capital=CAP, fee_rate=FEE,
                                               slippage_rate=SLIP, direct_switch=True)
    f, s = 1 - FEE, 1 - SLIP
    qa = CAP * f / (100 * (1 + SLIP))                      # entry into A at open1=100
    qb = qa * 120 / 12 * s * f                             # A->B at open3: A=120, B=12
    val_b = qb * 12
    qa2 = qb * 11 / 140 * s * f                            # B->A at open5: B=11, A=140
    val_a2 = qa2 * 140
    cash_end = qa2 * 150 * s * f                           # exit at open6=150

    assert list(holding) == [0, 1, 1, 2, 2, 1, 0]
    assert switches == 2
    assert sim.orders == 4
    eq = sim.equity.to_numpy()
    expected = [CAP, qa * 105, qa * 115, qb * 12.5, qb * 12, qa2 * 145, cash_end]
    assert eq == pytest.approx(expected)

    t = sim.trades
    assert list(t["asset"]) == [1, 2, 1]
    assert t["entry_value"].to_numpy() == pytest.approx([CAP, val_b, val_a2])
    assert t["exit_value"].to_numpy() == pytest.approx([val_b, val_a2, cash_end])
    assert t["pnl_pct"].to_numpy() == pytest.approx(
        [(val_b / CAP - 1) * 100, (val_a2 / val_b - 1) * 100, (cash_end / val_a2 - 1) * 100])
    assert sim.open_trade is None
    assert sim.in_position.tolist() == [0, 1, 1, 1, 1, 1, 0]
    assert sim.weight.tolist() == [0, 1, 1, 1, 1, 1, 0]
    # buy & hold of coin A: entry at open0 with fee and slippage
    bh_qty = CAP * f / (100 * (1 + SLIP))
    assert sim.buy_hold.to_numpy() == pytest.approx(bh_qty * a["close"].to_numpy())


def test_simulate_hand_example_via_usdt_is_worse_and_counts_two_orders(make_candles):
    a, b = hand_candles(make_candles)
    target = pd.Series(HAND_TARGET, index=a.index)
    direct, _, _ = simulate_rotation(a, b, target, initial_capital=CAP, fee_rate=FEE,
                                     slippage_rate=SLIP, direct_switch=True)
    via, holding, switches = simulate_rotation(a, b, target, initial_capital=CAP, fee_rate=FEE,
                                               slippage_rate=SLIP, direct_switch=False)
    f, s = 1 - FEE, 1 - SLIP
    qa = CAP * f / (100 * (1 + SLIP))
    usdt1 = qa * 120 * s * f                               # sell A at open3
    qb = usdt1 * f / (12 * (1 + SLIP))                     # buy B at open3
    usdt2 = qb * 11 * s * f                                # sell B at open5
    qa2 = usdt2 * f / (140 * (1 + SLIP))                   # buy A at open5
    cash_end = qa2 * 150 * s * f
    assert via.orders == 1 + 2 + 2 + 1
    assert switches == 2 and list(holding) == [0, 1, 1, 2, 2, 1, 0]
    assert via.equity.iloc[-1] == pytest.approx(cash_end)
    assert via.equity.iloc[3] == pytest.approx(qb * 12.5)
    assert via.equity.iloc[-1] < direct.equity.iloc[-1]
    assert len(via.trades) == 3


def test_simulate_zero_costs_switch_preserves_value(make_candles):
    # without costs, switching A->B does not change the value in USDT at the new candle's open
    a, b = hand_candles(make_candles)
    target = pd.Series([1, 2, 2, 2, 2, 2, 2], index=a.index)
    sim, _, _ = simulate_rotation(a, b, target, initial_capital=CAP, fee_rate=0.0, slippage_rate=0.0)
    # entry into A at open1=100 -> 10 A; switch at open2: A=110, B=10 -> 110 B; equity[2]=110*close_B2(11)
    assert sim.equity.iloc[2] == pytest.approx(110 * 11)
    assert sim.trades["exit_value"].iloc[0] == pytest.approx(1100)
    assert sim.trades["entry_value"].iloc[0] == pytest.approx(1000)


def test_simulate_first_candle_is_cash_and_open_trade(make_candles):
    a, b = hand_candles(make_candles)
    target = pd.Series([2] * 7, index=a.index)  # the decision on candle 0 is executed at open1
    sim, holding, switches = simulate_rotation(a, b, target, initial_capital=CAP, fee_rate=FEE,
                                               slippage_rate=SLIP)
    assert holding[0] == 0 and holding[1] == 2
    assert sim.equity.iloc[0] == CAP
    assert switches == 0 and sim.orders == 1
    assert len(sim.trades) == 0
    assert sim.open_trade is not None and sim.open_trade["asset"] == 2
    assert sim.open_trade["entry_value"] == pytest.approx(CAP)


def test_simulate_all_cash_keeps_capital(make_candles):
    a, b = hand_candles(make_candles)
    sim, holding, switches = simulate_rotation(a, b, pd.Series([0] * 7, index=a.index),
                                               initial_capital=CAP, fee_rate=FEE, slippage_rate=SLIP)
    assert (sim.equity == CAP).all() and sim.orders == 0 and switches == 0
    assert not holding.any() and sim.in_position.sum() == 0


def test_simulate_single_asset_roundtrip_fee_and_slippage(make_candles):
    # entry and exit: both fees and both slippages applied
    a, b = hand_candles(make_candles)
    target = pd.Series([1, 0, 0, 0, 0, 0, 0], index=a.index)  # entry open1=100, exit open2=110
    sim, _, switches = simulate_rotation(a, b, target, initial_capital=CAP, fee_rate=FEE,
                                         slippage_rate=SLIP)
    q = CAP * 0.99 / (100 * 1.02)
    assert sim.equity.iloc[2] == pytest.approx(q * 110 * 0.98 * 0.99)
    assert switches == 0 and sim.orders == 2


def test_simulate_bad_input(make_candles):
    a, b = hand_candles(make_candles)
    kw = dict(initial_capital=CAP, fee_rate=FEE, slippage_rate=SLIP)
    with pytest.raises(ValueError):
        simulate_rotation(a, b, pd.Series([0, 1, 2, 3, 0, 0, 0], index=a.index), **kw)
    with pytest.raises(ValueError):
        simulate_rotation(a, b, pd.Series([0, 1, -1, 0, 0, 0, 0], index=a.index), **kw)
    with pytest.raises(ValueError):  # target with a foreign index
        simulate_rotation(a, b, pd.Series([0] * 7), **kw)
    with pytest.raises(ValueError):  # coin indexes differ
        simulate_rotation(a, b.shift(1, freq="1D"), pd.Series([0] * 7, index=a.index), **kw)
    with pytest.raises(ValueError):  # empty
        simulate_rotation(a.iloc[:0], b.iloc[:0], pd.Series([], index=a.index[:0], dtype=int), **kw)


# ---------- run_rotation ----------

def growth_pair(make_candles, n=40, rate=0.01):
    """A is constant, B grows 1% a day: after warm-up (1 candle) the leader is always B."""
    a = make_candles([100.0] * n, [100.0] * n, [100.0] * n, [100.0] * n)
    close = 100 * (1 + rate) ** np.arange(1, n + 1)
    open_ = np.concatenate([[100.0], close[:-1]])
    b = make_candles(open_, close * 1.001, open_ * 0.999, close)
    return a, b


KW = dict(timeframe="1d", lookback_days=1, cash_filter=False, initial_capital=1000.0,
          fee_rate=0.001, slippage_rate=0.0005, train_ratio=0.7)


def test_run_rotation_holds_b_when_b_always_stronger(make_candles):
    a, b = growth_pair(make_candles)
    res = run_rotation(a, b, **KW)
    assert list(res.holding.iloc[:2]) == [0, 0] and (res.holding.iloc[2:] == 2).all()
    assert res.n_switches == 0
    # entry into B at open2, we stay until the end
    qty = 1000 * 0.999 / (b["open"].iloc[2] * 1.0005)
    final = qty * b["close"].iloc[-1]
    assert res.backtest.segments["full"]["return_pct"] == pytest.approx((final / 1000 - 1) * 100)
    ts = res.time_share["full"]
    assert ts["cash"] == pytest.approx(5.0) and ts["b"] == pytest.approx(95.0) and ts["a"] == 0


def test_run_rotation_benchmarks_hand_calc(make_candles):
    a, b = growth_pair(make_candles)
    res = run_rotation(a, b, **KW)
    f, sl = 0.999, 1.0005
    bh_b_final = 1000 * f / (b["open"].iloc[0] * sl) * b["close"].iloc[-1]
    fifty_final = (500 * f / (a["open"].iloc[0] * sl) * a["close"].iloc[-1]
                   + 500 * f / (b["open"].iloc[0] * sl) * b["close"].iloc[-1])
    full = res.benchmarks["full"]
    assert full["bh_b"]["return_pct"] == pytest.approx((bh_b_final / 1000 - 1) * 100)
    assert full["fifty"]["return_pct"] == pytest.approx((fifty_final / 1000 - 1) * 100)
    for k in ("return_pct", "max_dd_pct", "sharpe"):
        assert k in full["bh_b"] and k in full["fifty"]
    # A is constant: with 50/50 there is almost no drawdown at close (only the initial costs)
    assert full["bh_b"]["return_pct"] > full["fifty"]["return_pct"] > 0


def test_run_rotation_segments_and_time_share_structure(make_candles):
    a, b = growth_pair(make_candles)
    res = run_rotation(a, b, **KW)
    assert set(res.backtest.segments) == {"full", "train", "test"}
    ref = segment_metrics(res.backtest.simulation, 0, len(a), "1d")
    for part in ("full", "train", "test"):
        assert set(res.backtest.segments[part]) == set(ref)
        ts = res.time_share[part]
        assert ts["a"] + ts["b"] + ts["cash"] == pytest.approx(100.0)
        assert set(res.benchmarks[part]) == {"bh_b", "fifty"}
    assert res.backtest.segments["train"]["candles"] + res.backtest.segments["test"]["candles"] == 40
    assert res.backtest.segments["train"]["candles"] == 28  # 40 * 0.7


def test_run_rotation_aligns_different_ranges(make_candles):
    a, b = growth_pair(make_candles, n=40)
    res = run_rotation(a.iloc[:35], b.iloc[5:], **KW)
    assert len(res.holding) == 30
    assert res.holding.index[0] == a.index[5] and res.holding.index[-1] == a.index[34]


def test_run_rotation_delay_shifts_entry_by_one_candle(make_candles):
    a, b = growth_pair(make_candles)
    base = run_rotation(a, b, **KW)
    late = run_rotation(a, b, delay=1, **KW)
    assert base.holding.iloc[2] == 2 and late.holding.iloc[2] == 0
    assert late.holding.iloc[3] == 2
    qty = 1000 * 0.999 / (b["open"].iloc[3] * 1.0005)
    assert late.backtest.simulation.equity.iloc[-1] == pytest.approx(qty * b["close"].iloc[-1])


def test_run_rotation_via_usdt_switch_costs_more(make_candles, make_random_candles):
    a = make_random_candles(120, seed=11)
    b = make_random_candles(120, seed=12)
    kw = {**KW, "lookback_days": 5, "fee_rate": 0.005}
    direct = run_rotation(a, b, direct_switch=True, **kw)
    via = run_rotation(a, b, direct_switch=False, **kw)
    assert direct.n_switches == via.n_switches > 0
    assert via.backtest.simulation.orders == direct.backtest.simulation.orders + direct.n_switches
    assert via.backtest.simulation.equity.iloc[-1] < direct.backtest.simulation.equity.iloc[-1]


def test_run_rotation_equity_never_negative_and_buy_hold_is_a(make_candles, make_random_candles):
    a = make_random_candles(100, seed=5)
    b = make_random_candles(100, seed=6)
    res = run_rotation(a, b, **{**KW, "lookback_days": 3, "cash_filter": True})
    sim = res.backtest.simulation
    assert (sim.equity > 0).all()
    bh = 1000 * 0.999 / (a["open"].iloc[0] * 1.0005) * a["close"].iloc[-1]
    assert sim.buy_hold.iloc[-1] == pytest.approx(bh)


def test_run_rotation_invalid_args(make_candles):
    a, b = growth_pair(make_candles)
    for bad in (-1, True, 1.0):
        with pytest.raises(ValueError):
            run_rotation(a, b, delay=bad, **KW)
    for bad in ("yes", 1, None):
        with pytest.raises(ValueError):
            run_rotation(a, b, **{**KW, "cash_filter": bad})
        with pytest.raises(ValueError):
            run_rotation(a, b, direct_switch=bad, **KW)
    with pytest.raises(ValueError):
        run_rotation(a, b, **{**KW, "lookback_days": 0})


# ---------- config: the rotations section ----------

def base_cfg():
    with open(DEFAULT_CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def good_rot(**over):
    rot = {"id": "rot_x", "enabled": True, "assets": ["BTC/USDT", "ETH/USDT"],
           "lookback_days": 30, "cash_filter": False, "direct_switch": True}
    rot.update(over)
    return rot


def cfg_with(*rots):
    cfg = base_cfg()
    cfg["rotations"] = list(rots)
    return cfg


def test_default_config_has_rotations_disabled_and_loads():
    cfg = load_config(DEFAULT_CONFIG_PATH)
    rots = {r["id"]: r for r in cfg["rotations"]}
    assert rots["rotation_90"]["cash_filter"] is False
    assert rots["rotation_90_cash"]["cash_filter"] is True
    assert all(r["enabled"] is False for r in rots.values())


def test_rotations_section_is_optional_and_valid_one_passes():
    cfg = base_cfg()
    cfg.pop("rotations", None)
    validate_config(cfg)
    validate_config(cfg_with(good_rot()))
    validate_config(cfg_with())  # empty list


def test_rotation_without_direct_switch_field_is_ok():
    rot = good_rot()
    del rot["direct_switch"]
    validate_config(cfg_with(rot))


@pytest.mark.parametrize("bad", [{}, "x", None, 5])
def test_rotations_must_be_a_list(bad):
    cfg = base_cfg()
    cfg["rotations"] = bad
    with pytest.raises(ConfigError):
        validate_config(cfg)


def test_rotation_element_must_be_object():
    with pytest.raises(ConfigError):
        validate_config(cfg_with("rotation_90"))


@pytest.mark.parametrize("field", ["id", "enabled", "assets", "lookback_days", "cash_filter"])
def test_rotation_missing_required_field(field):
    rot = good_rot()
    del rot[field]
    with pytest.raises(ConfigError):
        validate_config(cfg_with(rot))


@pytest.mark.parametrize("rid", ["rot 1", "1rot", "", 5, None, "a-b"])
def test_rotation_bad_id(rid):
    with pytest.raises(ConfigError):
        validate_config(cfg_with(good_rot(id=rid)))


def test_rotation_id_equal_to_strategy_id_rejected():
    cfg = base_cfg()
    strat = cfg["strategies"][0]
    sid = strat.get("id", strat["name"])
    cfg["rotations"] = [good_rot(id=sid)]
    with pytest.raises(ConfigError):
        validate_config(cfg)


def test_rotation_duplicate_id_rejected():
    with pytest.raises(ConfigError):
        validate_config(cfg_with(good_rot(), good_rot()))


@pytest.mark.parametrize("val", ["true", 1, 0, None])
def test_rotation_enabled_must_be_bool(val):
    with pytest.raises(ConfigError):
        validate_config(cfg_with(good_rot(enabled=val)))


@pytest.mark.parametrize("assets", [
    "BTC/USDT", ["BTC/USDT"], ["BTC/USDT", "ETH/USDT", "SOL/USDT"], ["BTC/USDT", "BTC/USDT"],
    ["BTC/USDT", "ETH/USDC"], ["BTC/USDT", "ETH"], ["BTC/USDT", 5], [], None])
def test_rotation_bad_assets(assets):
    with pytest.raises(ConfigError):
        validate_config(cfg_with(good_rot(assets=assets)))


@pytest.mark.parametrize("days", [0, -1, 1.5, True, "30", None])
def test_rotation_bad_lookback_days(days):
    with pytest.raises(ConfigError):
        validate_config(cfg_with(good_rot(lookback_days=days)))


@pytest.mark.parametrize("val", ["no", 0, 1, None])
def test_rotation_bad_cash_filter_and_direct_switch(val):
    with pytest.raises(ConfigError):
        validate_config(cfg_with(good_rot(cash_filter=val)))
    with pytest.raises(ConfigError):
        validate_config(cfg_with(good_rot(direct_switch=val)))


def test_rotation_config_not_mutated_by_validation():
    cfg = cfg_with(good_rot())
    before = copy.deepcopy(cfg)
    validate_config(cfg)
    assert cfg == before
