"""Tests of bot.significance (decision #24): runs, shuffling, bootstrap, random strategies, journal."""

import csv

import numpy as np
import pandas as pd
import pytest
from conftest import build_candles

from bot.backtest import Simulation, sharpe_ratio, simulate
from bot.significance import (
    SIGNIFICANCE_FIELDS,
    block_bootstrap,
    random_strategies,
    runs,
    save_significance,
    shuffled_signal,
)


def make_sim(equity, buy_hold, initial=100.0, start="2021-01-01"):
    """A Simulation directly from two curves (the bootstrap only needs them and initial_capital)."""
    index = pd.date_range(start, periods=len(equity), freq="1D", tz="UTC")
    return Simulation(
        equity=pd.Series(equity, index=index, dtype=float),
        buy_hold=pd.Series(buy_hold, index=index, dtype=float),
        in_position=pd.Series(1, index=index),
        trades=pd.DataFrame(),
        open_trade=None,
        initial_capital=float(initial),
    )


def random_sim(n=60, seed=1):
    rng = np.random.default_rng(seed)
    eq = 100 * np.cumprod(1 + rng.normal(0.001, 0.02, n))
    bh = 100 * np.cumprod(1 + rng.normal(0.0005, 0.03, n))
    return make_sim(eq, bh)


# ---------- runs ----------

def test_runs_example_from_contract():
    assert runs(np.array([1, 1, 0, 1])) == [(1, 2), (0, 1), (1, 1)]


def test_runs_empty_signal_gives_empty_list():
    assert runs(np.array([], dtype=int)) == []


def test_runs_single_value_and_constant_signal():
    assert runs(np.array([0])) == [(0, 1)]
    assert runs(np.array([1, 1, 1, 1])) == [(1, 4)]


def test_runs_starting_with_zero_and_alternating():
    assert runs(np.array([0, 0, 1, 0, 1, 1, 1])) == [(0, 2), (1, 1), (0, 1), (1, 3)]


# ---------- shuffled_signal ----------

def sample_signal():
    # runs: 1x3, 0x1, 1x1, 0x4, 1x2, 0x2, 1x5 (different lengths so the permutation is noticeable)
    return np.array([1] * 3 + [0] + [1] + [0] * 4 + [1] * 2 + [0] * 2 + [1] * 5)


def lengths(signal, value):
    return sorted(length for v, length in runs(signal) if v == value)


@pytest.mark.parametrize("seed", range(20))
def test_shuffled_signal_keeps_all_invariants(seed):
    sig = sample_signal()
    out = shuffled_signal(sig, np.random.default_rng(seed))
    assert len(out) == len(sig)
    assert out.sum() == sig.sum()  # the same time in position
    assert set(np.unique(out)) <= {0, 1}
    assert out[0] == sig[0]
    assert len(runs(out)) == len(runs(sig))
    assert [v for v, _ in runs(out)] == [v for v, _ in runs(sig)]  # the same alternation
    assert lengths(out, 1) == lengths(sig, 1)  # the same number and lengths of runs of ones
    assert lengths(out, 0) == lengths(sig, 0)


def test_shuffled_signal_keeps_invariants_for_signal_starting_with_zero():
    sig = np.array([0, 0, 1, 0, 1, 1, 1, 0, 0, 0, 1])
    for seed in range(10):
        out = shuffled_signal(sig, np.random.default_rng(seed))
        assert out[0] == 0 and out.sum() == sig.sum()
        assert lengths(out, 1) == lengths(sig, 1) and lengths(out, 0) == lengths(sig, 0)


def test_shuffled_signal_actually_changes_something():
    sig = sample_signal()
    results = {tuple(shuffled_signal(sig, np.random.default_rng(s))) for s in range(30)}
    assert len(results) > 1
    assert any(r != tuple(sig) for r in results)


def test_shuffled_signal_is_reproducible_for_same_seed():
    sig = sample_signal()
    a = shuffled_signal(sig, np.random.default_rng(7))
    b = shuffled_signal(sig, np.random.default_rng(7))
    assert a.tolist() == b.tolist()


def test_shuffled_signal_does_not_modify_input():
    sig = sample_signal()
    copy = sig.copy()
    shuffled_signal(sig, np.random.default_rng(0))
    assert sig.tolist() == copy.tolist()


@pytest.mark.parametrize("value", [0, 1])
def test_shuffled_constant_signal_returns_itself(value):
    sig = np.full(8, value)
    assert shuffled_signal(sig, np.random.default_rng(3)).tolist() == sig.tolist()


def test_shuffled_empty_signal_is_empty():
    assert len(shuffled_signal(np.array([], dtype=int), np.random.default_rng(0))) == 0


# ---------- block_bootstrap ----------

BOOT_KEYS = {"n", "block_days", "seed", "block_candles", "sharpe", "sharpe_p05", "sharpe_p50",
             "sharpe_p95", "bh_sharpe", "bh_sharpe_p05", "bh_sharpe_p95", "p_sharpe_above_bh",
             "excess_cagr_p05", "excess_cagr_p50", "excess_cagr_p95"}


def test_bootstrap_has_all_keys_and_echoes_settings():
    out = block_bootstrap(random_sim(), 10, 60, "1d", n=50, block_days=7, seed=3)
    assert BOOT_KEYS <= set(out)
    assert (out["n"], out["block_days"], out["seed"]) == (50, 7, 3)
    assert 0 <= out["p_sharpe_above_bh"] <= 100


@pytest.mark.parametrize("start,end", [(0, 60), (10, 60), (20, 45)])
def test_bootstrap_sharpe_equals_sharpe_of_actual_curve_part(start, end):
    sim = random_sim()
    out = block_bootstrap(sim, start, end, "1d", n=20, block_days=5, seed=1)
    base_eq = sim.initial_capital if start == 0 else sim.equity.iloc[start - 1]
    base_bh = sim.initial_capital if start == 0 else sim.buy_hold.iloc[start - 1]
    eq_curve = np.concatenate([[base_eq], sim.equity.iloc[start:end].to_numpy()])
    bh_curve = np.concatenate([[base_bh], sim.buy_hold.iloc[start:end].to_numpy()])
    assert out["sharpe"] == pytest.approx(sharpe_ratio(eq_curve, 365))
    assert out["bh_sharpe"] == pytest.approx(sharpe_ratio(bh_curve, 365))


def test_bootstrap_sharpe_matches_hand_calculation():
    # curve [100, 101, 103, 102]: returns computed by hand via numpy, independently of sharpe_ratio
    sim = make_sim([101, 103, 102], [100, 100, 100], initial=100)
    r = np.array([101 / 100 - 1, 103 / 101 - 1, 102 / 103 - 1])
    expected = r.mean() / r.std(ddof=1) * np.sqrt(365)
    out = block_bootstrap(sim, 0, 3, "1d", n=5, block_days=1, seed=1)
    assert out["sharpe"] == pytest.approx(expected)


def test_bootstrap_percentiles_are_ordered():
    out = block_bootstrap(random_sim(), 0, 60, "1d", n=200, block_days=5, seed=2)
    assert out["sharpe_p05"] <= out["sharpe_p50"] <= out["sharpe_p95"]
    assert out["bh_sharpe_p05"] <= out["bh_sharpe_p95"]
    assert out["excess_cagr_p05"] <= out["excess_cagr_p50"] <= out["excess_cagr_p95"]


def test_bootstrap_is_reproducible_by_seed_and_differs_between_seeds():
    sim = random_sim()
    a = block_bootstrap(sim, 0, 60, "1d", n=100, block_days=5, seed=11)
    b = block_bootstrap(sim, 0, 60, "1d", n=100, block_days=5, seed=11)
    c = block_bootstrap(sim, 0, 60, "1d", n=100, block_days=5, seed=12)
    assert a == b
    assert a["sharpe_p50"] != c["sharpe_p50"]


def test_bootstrap_strategy_equal_to_buy_and_hold_never_strictly_better():
    # always_in without fees on candles without gaps (open[i] == close[i-1], open[0] == close[0]):
    # entry at the open of candle 1 at the same price as the buy & hold purchase -> the curves match
    closes = [100, 103, 101, 106, 104, 108, 107, 112, 110, 115, 113, 118]
    opens = [100] + closes[:-1]
    candles = build_candles(opens, np.maximum(opens, closes) + 1, np.minimum(opens, closes) - 1,
                            closes)
    sim = simulate(candles, pd.Series(1, index=candles.index), initial_capital=1000,
                   fee_rate=0.0, slippage_rate=0.0)
    assert sim.equity.to_numpy() == pytest.approx(sim.buy_hold.to_numpy())
    out = block_bootstrap(sim, 0, len(closes), "1d", n=100, block_days=3, seed=5)
    assert out["p_sharpe_above_bh"] == 0.0
    assert out["sharpe"] == pytest.approx(out["bh_sharpe"])
    assert out["excess_cagr_p05"] == pytest.approx(0, abs=1e-6)
    assert out["excess_cagr_p50"] == pytest.approx(0, abs=1e-6)
    assert out["excess_cagr_p95"] == pytest.approx(0, abs=1e-6)


def test_bootstrap_clearly_better_strategy_has_p_close_to_100():
    n = 40
    # strategy: +1.0% and +1.2% every other day (steady growth), buy & hold: -1.5% and +0.5% (falling)
    eq_r = np.where(np.arange(n) % 2 == 0, 0.010, 0.012)
    bh_r = np.where(np.arange(n) % 2 == 0, -0.015, 0.005)
    sim = make_sim(100 * np.cumprod(1 + eq_r), 100 * np.cumprod(1 + bh_r))
    assert sim.buy_hold.iloc[-1] < 100 < sim.equity.iloc[0]
    out = block_bootstrap(sim, 0, n, "1d", n=200, block_days=4, seed=9)
    assert out["p_sharpe_above_bh"] >= 99
    # the strategy return in every element is higher than buy & hold's -> the excess is positive
    assert out["excess_cagr_p05"] > 0


@pytest.mark.parametrize("timeframe,block_days,length,expected", [
    ("1d", 7, 60, 7),
    ("4h", 30, 400, 30 * 86_400_000 // (4 * 3_600_000)),  # 180
    ("1h", 30, 50, 50),   # the block is not longer than the part
    ("1d", 0, 60, 1),     # not less than 1
])
def test_bootstrap_block_candles(timeframe, block_days, length, expected):
    freq = {"1d": "1D", "4h": "4h", "1h": "1h"}[timeframe]
    index = pd.date_range("2021-01-01", periods=length + 5, freq=freq, tz="UTC")
    rng = np.random.default_rng(0)
    eq = 100 * np.cumprod(1 + rng.normal(0, 0.01, length + 5))
    sim = Simulation(equity=pd.Series(eq, index=index), buy_hold=pd.Series(eq, index=index),
                     in_position=pd.Series(1, index=index), trades=pd.DataFrame(),
                     open_trade=None, initial_capital=100.0)
    out = block_bootstrap(sim, 5, 5 + length, timeframe, n=5, block_days=block_days, seed=1)
    assert out["block_candles"] == expected


@pytest.mark.parametrize("start,end", [(5, 5), (10, 5), (-1, 10), (0, 61), (0, 0)])
def test_bootstrap_bad_bounds_raise(start, end):
    with pytest.raises(ValueError):
        block_bootstrap(random_sim(), start, end, "1d", n=10, block_days=5, seed=1)


@pytest.mark.parametrize("n", [0, -3])
def test_bootstrap_n_below_one_raises(n):
    with pytest.raises(ValueError):
        block_bootstrap(random_sim(), 0, 60, "1d", n=n, block_days=5, seed=1)


@pytest.mark.parametrize("start,end", [(0, 1), (0, 2), (58, 60)])
def test_bootstrap_too_few_candles_raises(start, end):
    with pytest.raises(ValueError):
        block_bootstrap(random_sim(), start, end, "1d", n=10, block_days=5, seed=1)


# ---------- random_strategies ----------

RANDOM_KEYS = {"random_n", "return_pct", "sharpe", "return_percentile", "sharpe_percentile",
               "random_return_p50", "random_sharpe_p50"}


def hand_data():
    """10 candles. Part [2, 8): open 100..150, close 105..155; outside - "junk" prices."""
    opens = [50, 60, 100, 110, 120, 130, 140, 150, 10, 10]
    closes = [55, 65, 105, 115, 125, 135, 145, 155, 20, 20]
    candles = build_candles(opens, np.array(closes) + 1, np.array(opens) - 1, closes)
    # in the part: [1,1,0,0,1,0]; outside there are other values, they must not influence
    signals = pd.Series([1, 1, 1, 1, 0, 0, 1, 0, 1, 1], index=candles.index)
    return candles, signals


def test_random_strategies_has_keys_and_real_return_matches_hand_calculation():
    candles, signals = hand_data()
    out = random_strategies(candles, signals, 2, 8, "1d", initial_capital=1000,
                            fee_rate=0.0, slippage_rate=0.0, n=10, seed=1)
    assert RANDOM_KEYS <= set(out)
    assert out["random_n"] == 10
    # by hand: buy at the open of part candle 1 (110), sell at the open of candle 3 (130),
    # buy at the open of candle 5 (150), close 155: 1000/110*130/150*155
    assert out["return_pct"] == pytest.approx((1000 / 110 * 130 / 150 * 155 / 1000 - 1) * 100)
    assert 0 <= out["return_percentile"] <= 100
    assert 0 <= out["sharpe_percentile"] <= 100


def test_random_strategies_real_return_includes_fees():
    candles, signals = hand_data()
    out = random_strategies(candles, signals, 2, 8, "1d", initial_capital=1000,
                            fee_rate=0.001, slippage_rate=0.0, n=5, seed=1)
    # three trades (buy, sell, buy) -> three times 0.1%
    expected = (0.999 ** 3 * (130 / 110) * (155 / 150) - 1) * 100
    assert out["return_pct"] == pytest.approx(expected)


def test_random_strategies_real_sharpe_matches_simulate_curve():
    candles, signals = hand_data()
    out = random_strategies(candles, signals, 2, 8, "1d", initial_capital=1000,
                            fee_rate=0.0, slippage_rate=0.0, n=5, seed=1)
    part = candles.iloc[2:8]
    sim = simulate(part, signals.iloc[2:8], initial_capital=1000, fee_rate=0.0, slippage_rate=0.0)
    curve = np.concatenate([[1000.0], sim.equity.to_numpy()])
    assert out["sharpe"] == pytest.approx(sharpe_ratio(curve, 365))


def test_random_strategies_all_ones_signal_gives_zero_percentiles():
    candles, _ = hand_data()
    signals = pd.Series(1, index=candles.index)
    out = random_strategies(candles, signals, 2, 8, "1d", initial_capital=1000,
                            fee_rate=0.001, slippage_rate=0.0005, n=30, seed=1)
    # all random ones match the real one, none is strictly less
    assert out["return_percentile"] == 0.0
    assert out["sharpe_percentile"] == 0.0
    assert out["random_return_p50"] == pytest.approx(out["return_pct"])
    assert out["random_sharpe_p50"] == pytest.approx(out["sharpe"])


def test_random_strategies_perfect_strategy_beats_most_random_ones():
    # candles without gaps; in position only on rising candles (the signal of i-1 decides candle i)
    rng = np.random.default_rng(4)
    n = 80
    rets = rng.normal(0, 0.02, n)
    closes = 100 * np.cumprod(1 + rets)
    opens = np.concatenate([[100.0], closes[:-1]])
    candles = build_candles(opens, np.maximum(opens, closes) * 1.001,
                            np.minimum(opens, closes) * 0.999, closes)
    up = (closes > opens).astype(int)
    sig = np.append(up[1:], 0)  # signal of candle i = "candle i+1 rises"
    signals = pd.Series(sig, index=candles.index)
    out = random_strategies(candles, signals, 0, n, "1d", initial_capital=1000,
                            fee_rate=0.0, slippage_rate=0.0, n=200, seed=1)
    assert out["sharpe_percentile"] > 90
    assert out["return_percentile"] > 90
    assert out["return_pct"] > out["random_return_p50"]


def test_random_strategies_reproducible_by_seed():
    candles, signals = hand_data()
    kwargs = dict(initial_capital=1000, fee_rate=0.001, slippage_rate=0.0005, n=25)
    a = random_strategies(candles, signals, 0, 10, "1d", seed=3, **kwargs)
    b = random_strategies(candles, signals, 0, 10, "1d", seed=3, **kwargs)
    assert a == b


@pytest.mark.parametrize("n", [0, -1])
def test_random_strategies_n_below_one_raises(n):
    candles, signals = hand_data()
    with pytest.raises(ValueError):
        random_strategies(candles, signals, 0, 10, "1d", initial_capital=1000,
                          fee_rate=0.0, slippage_rate=0.0, n=n, seed=1)


@pytest.mark.parametrize("start,end", [(0, 1), (0, 2), (8, 10)])
def test_random_strategies_too_few_candles_raises(start, end):
    candles, signals = hand_data()
    with pytest.raises(ValueError):
        random_strategies(candles, signals, start, end, "1d", initial_capital=1000,
                          fee_rate=0.0, slippage_rate=0.0, n=5, seed=1)


# ---------- save_significance ----------

def full_row(**over):
    row = {k: "x" for k in SIGNIFICANCE_FIELDS}
    row.update(strategy="s1", n=100)
    row.update(over)
    return row


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


def test_save_significance_creates_file_with_header_and_row(tmp_path):
    save_significance(full_row(), results_dir=tmp_path / "res")
    rows = read(tmp_path / "res" / "significance.csv")
    assert rows[0] == SIGNIFICANCE_FIELDS
    assert len(rows) == 2
    assert rows[1][SIGNIFICANCE_FIELDS.index("strategy")] == "s1"


def test_save_significance_appends_rows(tmp_path):
    save_significance(full_row(strategy="a"), results_dir=tmp_path)
    save_significance(full_row(strategy="b"), results_dir=tmp_path)
    rows = read(tmp_path / "significance.csv")
    assert len(rows) == 3  # one header
    assert [r[SIGNIFICANCE_FIELDS.index("strategy")] for r in rows[1:]] == ["a", "b"]


def test_save_significance_missing_keys_become_empty(tmp_path):
    save_significance({"strategy": "only"}, results_dir=tmp_path)
    row = read(tmp_path / "significance.csv")[1]
    assert row[SIGNIFICANCE_FIELDS.index("strategy")] == "only"
    assert row[SIGNIFICANCE_FIELDS.index("sharpe")] == ""


def test_save_significance_foreign_header_raises_and_file_unchanged(tmp_path):
    path = tmp_path / "significance.csv"
    path.write_text("a,b,c\n1,2,3\n", encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(ValueError):
        save_significance(full_row(), results_dir=tmp_path)
    assert path.read_bytes() == before
