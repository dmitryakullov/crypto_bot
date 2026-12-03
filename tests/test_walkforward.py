"""Tests of walk-forward (decisions #18, #21): grid, segments, selection on train, journal."""

import copy
import csv
import json

import numpy as np
import pandas as pd
import pytest

from bot import runs
from bot.backtest import segment_metrics, simulate
from bot.walkforward import WF_FIELDS, Combo, expand_grid, fold_ranges, run_walkforward, save_walkforward

CAP = 1000.0


# ---------- Combo.key ----------

def test_combo_key_sorted_with_filter():
    c = Combo({"slow": 50, "fast": 20}, {"name": "ma_regime", "params": {"period": 200}})
    assert c.key() == "fast=20 slow=50 filter.period=200"


def test_combo_key_only_filter_params():
    assert Combo({}, {"name": "ma_regime", "params": {"period": 100}}).key() == "filter.period=100"


def test_combo_key_empty_is_dash():
    assert Combo({}, None).key() == "—"
    assert Combo({}, {"name": "ma_regime"}).key() == "—"


# ---------- expand_grid ----------

def test_expand_grid_cartesian_product_order():
    combos = expand_grid({"fast": 1, "slow": 9}, None, {"fast": [2, 3], "slow": [10, 20]})
    assert [(c.params["fast"], c.params["slow"]) for c in combos] == [
        (2, 10), (2, 20), (3, 10), (3, 20)]


def test_expand_grid_keeps_params_outside_grid():
    combos = expand_grid({"fast": 1, "slow": 9}, None, {"fast": [2, 3]})
    assert [c.params for c in combos] == [{"fast": 2, "slow": 9}, {"fast": 3, "slow": 9}]
    assert all(c.filter is None for c in combos)


def test_expand_grid_filter_period_replaces_filter_param_only():
    flt = {"name": "ma_regime", "params": {"period": 200, "reference_symbol": "BTC/USDT"}}
    combos = expand_grid({"fast": 5}, flt, {"filter.period": [100, 150], "fast": [7]})
    assert [c.params for c in combos] == [{"fast": 7}, {"fast": 7}]
    assert [c.filter["params"] for c in combos] == [
        {"period": 100, "reference_symbol": "BTC/USDT"},
        {"period": 150, "reference_symbol": "BTC/USDT"}]
    assert all(c.filter["name"] == "ma_regime" for c in combos)


def test_expand_grid_does_not_mutate_inputs():
    params = {"fast": 5, "slow": 9}
    flt = {"name": "ma_regime", "params": {"period": 200}}
    grid = {"fast": [1, 2], "filter.period": [10, 20]}
    before = copy.deepcopy((params, flt, grid))
    combos = expand_grid(params, flt, grid)
    combos[0].filter["params"]["period"] = 999  # editing the result must not affect base
    combos[0].params["fast"] = 999
    assert (params, flt, grid) == before
    assert flt["params"]["period"] == 200


def test_expand_grid_combos_do_not_share_filter_objects():
    flt = {"name": "ma_regime", "params": {"period": 200}}
    a, b = expand_grid({}, flt, {"filter.period": [10, 20]})
    assert a.filter is not b.filter and a.filter["params"] is not b.filter["params"]


def test_expand_grid_single_value_gives_one_combo():
    assert len(expand_grid({"fast": 1}, None, {"fast": [5]})) == 1


@pytest.mark.parametrize("grid", [
    {}, {"fast": []}, {"fast": 3}, {"fast": "ab"}, {"fast": (1, 2)}, {"fast": None},
    {"fast": [1], "slow": []},
])
def test_expand_grid_bad_grid_raises(grid):
    with pytest.raises(ValueError):
        expand_grid({"fast": 1, "slow": 2}, None, grid)


def test_expand_grid_filter_key_without_filter_raises():
    with pytest.raises(ValueError):
        expand_grid({"fast": 1}, None, {"filter.period": [1, 2]})


# ---------- fold_ranges ----------

def _idx(n, freq="1D"):
    return pd.date_range("2021-01-01", periods=n, freq=freq, tz="UTC")


def test_fold_ranges_daily_by_hand():
    # train 3, test 2, 10 candles: steps from 0, 2, 4; the step from 6 (6+5=11>10) does not fit
    assert fold_ranges(_idx(10), "1d", 3, 2) == [(0, 3, 3, 5), (2, 5, 5, 7), (4, 7, 7, 9)]


def test_fold_ranges_4h_by_hand():
    # 4h = 6 candles per day: train 2 days = 12, test 1 day = 6; 30 candles
    got = fold_ranges(_idx(30, "4h"), "4h", 2, 1)
    assert got == [(0, 12, 12, 18), (6, 18, 18, 24), (12, 24, 24, 30)]


def test_fold_ranges_exact_fit_gives_single_fold():
    assert fold_ranges(_idx(5), "1d", 3, 2) == [(0, 3, 3, 5)]


def test_fold_ranges_one_candle_short_raises():
    with pytest.raises(ValueError):
        fold_ranges(_idx(4), "1d", 3, 2)


def test_fold_ranges_empty_index_raises():
    with pytest.raises(ValueError):
        fold_ranges(_idx(0), "1d", 3, 2)


def test_fold_ranges_tail_not_fitting_is_dropped():
    folds = fold_ranges(_idx(12), "1d", 3, 2)
    assert folds[-1][3] == 11  # the step from 8 (8+5=13>12) does not fit; candle 11 is not in the test


def test_fold_ranges_structure_invariants():
    folds = fold_ranges(_idx(100), "1d", 10, 7)
    for tr_s, tr_e, te_s, te_e in folds:
        assert te_s == tr_e and tr_e - tr_s == 10 and te_e - te_s == 7 and te_e <= 100
    assert [f[0] for f in folds] == [i * 7 for i in range(len(folds))]
    assert folds[0][0] == 0


def test_fold_ranges_weekly_train_len_min_is_2_test_len_min_1():
    # 1 day < 1 week: train_len = max(2, 0) = 2, test_len = max(1, 0) = 1
    assert fold_ranges(_idx(3, "7D"), "1w", 1, 1) == [(0, 2, 2, 3)]


@pytest.mark.parametrize("train,test", [
    (0, 1), (1, 0), (-1, 5), (5, -1), (True, 1), (1, True), (2.0, 1), (1, 1.5), ("3", 1), (None, 1),
])
def test_fold_ranges_bad_days_raise(train, test):
    with pytest.raises(ValueError):
        fold_ranges(_idx(50), "1d", train, test)


def test_fold_ranges_bad_timeframe_raises():
    with pytest.raises(ValueError):
        fold_ranges(_idx(50), "xx", 3, 2)


# ---------- run_walkforward: manual case ----------

def rising(n=25, growth=1.1):
    """Price rises 10% per candle, a candle's open = the previous close (no gaps)."""
    close = 100 * growth ** np.arange(n)
    open_ = np.concatenate([[100.0], close[:-1]])
    return close, open_


@pytest.fixture
def up(make_candles):
    close, open_ = rising()
    return make_candles(open_, close, open_, close)


def run_wf(candles, grid, base_filter="default", metric="return_pct", fee=0.0, slip=0.0,
           train_days=10, test_days=5, strategy="always_in", base_params=None):
    if base_filter == "default":
        base_filter = {"name": "ma_regime", "params": {"period": 2}}
    return run_walkforward(
        candles, strategy, base_params or {}, base_filter, grid, timeframe="1d",
        initial_capital=CAP, fee_rate=fee, slippage_rate=slip,
        train_days=train_days, test_days=test_days, metric=metric,
        load_daily=lambda symbol: candles)


# always_in + ma_regime(period): period=2 trades from candle 2 (signal at the close of candle 1,
# entry at the open of candle 2), period=1000 never trades (no average) -> capital stays put.
GRID = {"filter.period": [1000, 2]}


def test_chooses_better_combo_on_train_not_first(up):
    res = run_wf(up, GRID)
    assert len(res.folds) == 3
    assert list(res.folds["chosen"]) == ["filter.period=2"] * 3


def test_train_score_matches_hand_calculation(up):
    res = run_wf(up, GRID)
    # step 0, train candles 0..9: entry at open[2] = close[1], then growth 1.1 per candle.
    # equity[9] / 1000 = close[9]/close[1] = 1.1**8
    assert res.folds["train_score"].iloc[0] == pytest.approx((1.1 ** 8 - 1) * 100, rel=1e-9)
    # steps 1 and 2: the position is already open, over 10 candles growth 1.1**10
    assert res.folds["train_score"].iloc[1] == pytest.approx((1.1 ** 10 - 1) * 100, rel=1e-9)


def test_chosen_test_return_matches_segment_metrics(up):
    res = run_wf(up, GRID)
    sig = pd.Series([0] + [1] * 24, index=up.index)  # independently assembled signals for period=2
    sim = simulate(up, sig, initial_capital=CAP, fee_rate=0.0, slippage_rate=0.0)
    for row, (te_s, te_e) in zip(res.folds.itertuples(), [(10, 15), (15, 20), (20, 25)]):
        expected = segment_metrics(sim, te_s, te_e, "1d")["return_pct"]
        assert row.chosen_return_pct == pytest.approx(expected, rel=1e-9)
        # and by hand: 5 candles of 10% growth
        assert row.chosen_return_pct == pytest.approx((1.1 ** 5 - 1) * 100, rel=1e-9)


def test_fold_dates_are_first_and_last_candle_of_segments(up):
    row = run_wf(up, GRID).folds.iloc[0]
    assert row["train_start"] == up.index[0] and row["train_end"] == up.index[9]
    assert row["test_start"] == up.index[10] and row["test_end"] == up.index[14]


def test_baseline_not_in_grid_is_fixed_params(up):
    # baseline = period 1000 (it is not in the [2, 3] grid) -> does not trade, return 0
    base = {"name": "ma_regime", "params": {"period": 1000}}
    res = run_wf(up, {"filter.period": [2, 3]}, base_filter=base)
    assert (res.folds["baseline_return_pct"] == 0).all()
    assert (res.folds["chosen_return_pct"] > 50).all()
    assert res.summary["baseline_return_pct"] == 0
    assert res.summary["chosen_beat_baseline_folds_pct"] == 100
    assert res.summary["baseline_beat_bh_folds_pct"] == 0


def test_buy_hold_on_same_segments(up):
    res = run_wf(up, GRID)
    # without fee and slippage, b&h over 5 candles = 1.1**5 - 1
    assert res.folds["buy_hold_pct"].to_numpy() == pytest.approx((1.1 ** 5 - 1) * 100, rel=1e-9)


def test_curves_are_stitched_test_segments_from_initial_capital(up):
    res = run_wf(up, GRID)
    for name in ("chosen", "baseline", "buy_hold"):
        curve = res.curves[name]
        assert len(curve) == 15
        assert curve.iloc[-1] == pytest.approx(CAP * 1.1 ** 15, rel=1e-9)
    assert list(res.curves["chosen"].index) == list(up.index[10:25])
    assert res.curves["chosen"].index.is_unique and res.curves["chosen"].index.is_monotonic_increasing
    # first point: capital after the first test candle (10% growth from the starting 1000)
    assert res.curves["chosen"].iloc[0] == pytest.approx(CAP * 1.1, rel=1e-9)


def test_curve_return_equals_product_of_fold_returns_with_different_folds(make_candles):
    # growth, then a fall: step returns differ, the curve result = product of (1 + r)
    close = np.concatenate([100 * 1.05 ** np.arange(15), 100 * 1.05 ** 14 * 0.97 ** np.arange(1, 11)])
    open_ = np.concatenate([[100.0], close[:-1]])
    c = make_candles(open_, close, open_, close)
    res = run_wf(c, {"filter.period": [2, 3]})
    prod = np.prod(1 + res.folds["chosen_return_pct"].to_numpy() / 100)
    assert res.curves["chosen"].iloc[-1] == pytest.approx(CAP * prod, rel=1e-9)
    prod_bh = np.prod(1 + res.folds["buy_hold_pct"].to_numpy() / 100)
    assert res.curves["buy_hold"].iloc[-1] == pytest.approx(CAP * prod_bh, rel=1e-9)
    prod_base = np.prod(1 + res.folds["baseline_return_pct"].to_numpy() / 100)
    assert res.curves["baseline"].iloc[-1] == pytest.approx(CAP * prod_base, rel=1e-9)


def test_summary_fields_and_values(up):
    s = run_wf(up, GRID).summary
    for name in ("chosen", "baseline", "buy_hold"):
        for k in ("return_pct", "cagr_pct", "max_dd_pct", "sharpe"):
            assert f"{name}_{k}" in s
    for k in ("folds", "combos", "period_start", "period_end",
              "chosen_beat_baseline_folds_pct", "baseline_beat_bh_folds_pct"):
        assert k in s
    assert s["folds"] == 3 and s["combos"] == 2
    assert s["period_start"] == up.index[10] and s["period_end"] == up.index[24]
    assert s["chosen_return_pct"] == pytest.approx((1.1 ** 15 - 1) * 100, rel=1e-9)
    assert s["buy_hold_return_pct"] == pytest.approx((1.1 ** 15 - 1) * 100, rel=1e-9)
    # CAGR: 15 days = 15/365 of a year
    assert s["chosen_cagr_pct"] == pytest.approx(((1.1 ** 15) ** (365 / 15) - 1) * 100, rel=1e-6)
    assert s["chosen_max_dd_pct"] == 0
    assert s["chosen_sharpe"] > 0


def test_summary_baseline_that_never_trades_has_zero_stats(up):
    base = {"name": "ma_regime", "params": {"period": 1000}}
    s = run_wf(up, {"filter.period": [2, 3]}, base_filter=base).summary
    assert s["baseline_return_pct"] == 0 and s["baseline_max_dd_pct"] == 0
    assert s["baseline_sharpe"] == 0


def test_choice_counts_sum_equals_folds_and_keys(up):
    res = run_wf(up, GRID)
    assert res.choice_counts == {"filter.period=2": 3}
    assert sum(res.choice_counts.values()) == len(res.folds)


def test_tie_picks_first_combo_in_grid(up):
    # both combinations never trade -> the metric is 0 for both, the first in the grid is taken
    for metric in ("return_pct", "sharpe"):
        res = run_wf(up, {"filter.period": [2000, 1000]}, metric=metric)
        assert list(res.folds["chosen"]) == ["filter.period=2000"] * 3
        res = run_wf(up, {"filter.period": [1000, 2000]}, metric=metric)
        assert list(res.folds["chosen"]) == ["filter.period=1000"] * 3


def test_sharpe_metric_is_default_and_works(up):
    res = run_walkforward(up, "always_in", {}, {"name": "ma_regime", "params": {"period": 2}},
                          GRID, timeframe="1d", initial_capital=CAP, fee_rate=0.0,
                          slippage_rate=0.0, train_days=10, test_days=5,
                          load_daily=lambda s: up)
    assert list(res.folds["chosen"]) == ["filter.period=2"] * 3


@pytest.mark.parametrize("bad", ["max_dd_pct", "SHARPE", "", None])
def test_unknown_metric_raises(up, bad):
    with pytest.raises(ValueError):
        run_wf(up, GRID, metric=bad)


def test_selection_does_not_depend_on_data_after_train_end(make_candles):
    # Step 0: train 0..9 (growth), after 10 the price collapses. If the selection "saw" the test,
    # the winner would be the combination that does not trade (period=1000), not period=2.
    n = 25
    close_a = 100 * 1.1 ** np.arange(n)
    close_b = close_a.copy()
    close_b[10:] = close_a[9] * 0.8 ** np.arange(1, n - 9)
    out = []
    for close in (close_a, close_b):
        open_ = np.concatenate([[100.0], close[:-1]])
        c = make_candles(open_, close, open_, close)
        out.append(run_wf(c, GRID))
    a, b = out
    assert a.folds["chosen"].iloc[0] == b.folds["chosen"].iloc[0] == "filter.period=2"
    assert a.folds["train_score"].iloc[0] == pytest.approx(b.folds["train_score"].iloc[0])
    # and the result on the test differs (the data really is different)
    assert b.folds["chosen_return_pct"].iloc[0] < 0 < a.folds["chosen_return_pct"].iloc[0]


def test_changing_far_future_does_not_change_earlier_choices(make_random_candles):
    c1 = make_random_candles(120, seed=3)
    c2 = c1.copy()
    c2.iloc[90:, c2.columns.get_indexer(["open", "high", "low", "close"])] *= 3.0
    kw = dict(strategy="ema_cross", base_params={"fast": 3, "slow": 8}, base_filter=None,
              metric="sharpe", train_days=30, test_days=10)
    grid = {"fast": [2, 3, 5], "slow": [8, 12]}
    r1 = run_wf(c1, grid, **kw)
    r2 = run_wf(c2, grid, **kw)
    # steps whose train ends entirely before candle 90 (train_end <= 90) choose the same thing
    ok = [i for i, (_, te, _, _) in enumerate(fold_ranges(c1.index, "1d", 30, 10)) if te <= 90]
    assert ok
    for i in ok:
        assert r1.folds["chosen"].iloc[i] == r2.folds["chosen"].iloc[i]
        assert r1.folds["train_score"].iloc[i] == pytest.approx(r2.folds["train_score"].iloc[i])


def test_fee_and_slippage_charged_on_trades_inside_test_segments(make_random_candles):
    # one combination in the grid -> the choice has no effect; trades inside the test segments pay a fee
    c = make_random_candles(120, seed=5)
    kw = dict(strategy="ema_cross", base_params={"fast": 3, "slow": 8}, base_filter=None,
              metric="return_pct", train_days=40, test_days=20)
    free = run_wf(c, {"fast": [3]}, **kw)
    paid = run_wf(c, {"fast": [3]}, fee=0.01, slip=0.005, **kw)
    assert paid.summary["chosen_return_pct"] < free.summary["chosen_return_pct"]
    from bot.strategy import compute_signals
    sim = simulate(c, compute_signals("ema_cross", c, {"fast": 3, "slow": 8}),
                   initial_capital=CAP, fee_rate=0.01, slippage_rate=0.005)
    for row, (_, _, te_s, te_e) in zip(paid.folds.itertuples(), fold_ranges(c.index, "1d", 40, 20)):
        assert row.chosen_return_pct == pytest.approx(
            segment_metrics(sim, te_s, te_e, "1d")["return_pct"])


def test_ema_cross_without_filter_grid_on_strategy_params(make_random_candles):
    c = make_random_candles(120, seed=5)
    res = run_wf(c, {"fast": [2, 3], "slow": [6, 8]}, strategy="ema_cross",
                 base_params={"fast": 3, "slow": 8}, base_filter=None, metric="sharpe",
                 train_days=40, test_days=20)
    assert len(res.folds) == 4 and res.summary["combos"] == 4
    assert set(res.choice_counts) <= {"fast=2 slow=6", "fast=2 slow=8", "fast=3 slow=6", "fast=3 slow=8"}
    assert sum(res.choice_counts.values()) == 4
    # the combination chosen at each step is the argmax of train (recomputed independently)
    from bot.strategy import compute_signals
    sims = {}
    for f in (2, 3):
        for s in (6, 8):
            sig = compute_signals("ema_cross", c, {"fast": f, "slow": s})
            sims[f"fast={f} slow={s}"] = simulate(c, sig, initial_capital=CAP, fee_rate=0.0,
                                                  slippage_rate=0.0)
    for row, (tr_s, tr_e, te_s, te_e) in zip(res.folds.itertuples(), fold_ranges(c.index, "1d", 40, 20)):
        scores = {k: segment_metrics(s, tr_s, tr_e, "1d")["sharpe"] for k, s in sims.items()}
        assert row.train_score == pytest.approx(max(scores.values()))
        assert scores[row.chosen] == pytest.approx(max(scores.values()))
        assert row.chosen_return_pct == pytest.approx(
            segment_metrics(sims[row.chosen], te_s, te_e, "1d")["return_pct"])


def test_not_enough_data_raises(up):
    with pytest.raises(ValueError):
        run_wf(up, GRID, train_days=20, test_days=6)


def test_bad_grid_propagates_value_error(up):
    with pytest.raises(ValueError):
        run_wf(up, {})
    with pytest.raises(ValueError):
        run_wf(up, {"filter.period": []})
    with pytest.raises(ValueError):
        run_walkforward(up, "always_in", {}, None, {"filter.period": [2]}, timeframe="1d",
                        initial_capital=CAP, fee_rate=0, slippage_rate=0, train_days=10,
                        test_days=5)


# ---------- save_walkforward ----------

META = {"strategy": "wf_test", "params": {}, "grid": GRID, "symbol": "BTC/USDT",
        "timeframe": "1d", "data_source": "bybit", "train_days": 10, "test_days": 5,
        "metric": "return_pct"}


@pytest.fixture
def saved_env(tmp_path, monkeypatch, up):
    monkeypatch.setattr(runs, "git_commit", lambda: "abc1234")
    return {"res": run_wf(up, GRID), "results": tmp_path / "results", "reports": tmp_path / "reports"}


def _rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_save_writes_log_row_and_report_dir(saved_env):
    e = saved_env
    run_dir = save_walkforward(e["res"], META, results_dir=e["results"], reports_dir=e["reports"])
    with open(e["results"] / "walkforward.csv", encoding="utf-8", newline="") as f:
        assert next(csv.reader(f)) == WF_FIELDS
    (row,) = _rows(e["results"] / "walkforward.csv")
    assert row["strategy"] == "wf_test" and row["symbol"] == "BTC/USDT"
    assert row["git_commit"] == "abc1234" and row["metric"] == "return_pct"
    assert row["folds"] == "3" and row["combos"] == "2"
    assert row["train_days"] == "10" and row["test_days"] == "5"
    assert row["period_start"] == "2021-01-11" and row["period_end"] == "2021-01-25"
    assert float(row["chosen_return_pct"]) == pytest.approx((1.1 ** 15 - 1) * 100, abs=1e-3)
    assert json.loads(row["grid"]) == GRID
    assert run_dir.parent == e["reports"] and run_dir.name.endswith("_wf")
    assert len(_rows(run_dir / "folds.csv")) == 3
    params = json.loads((run_dir / "params.json").read_text(encoding="utf-8"))
    assert params["strategy"] == "wf_test" and params["choice_counts"] == {"filter.period=2": 3}
    assert (run_dir / "equity.png").stat().st_size > 0


def test_save_plot_false_has_no_png(saved_env):
    e = saved_env
    run_dir = save_walkforward(e["res"], META, results_dir=e["results"],
                               reports_dir=e["reports"], plot=False)
    assert (run_dir / "folds.csv").exists() and (run_dir / "params.json").exists()
    assert not (run_dir / "equity.png").exists()


def test_save_second_call_appends_and_makes_new_dir(saved_env):
    e = saved_env
    d1 = save_walkforward(e["res"], META, results_dir=e["results"], reports_dir=e["reports"], plot=False)
    d2 = save_walkforward(e["res"], META, results_dir=e["results"], reports_dir=e["reports"], plot=False)
    assert len(_rows(e["results"] / "walkforward.csv")) == 2
    assert d1 != d2 and d1.exists() and d2.exists()
    text = (e["results"] / "walkforward.csv").read_text(encoding="utf-8")
    assert text.count("run_time") == 1  # one header


def test_save_foreign_header_raises_and_file_unchanged(saved_env):
    e = saved_env
    e["results"].mkdir()
    log = e["results"] / "walkforward.csv"
    log.write_text("a,b,c\n1,2,3\n", encoding="utf-8")
    before = log.read_bytes()
    with pytest.raises(ValueError):
        save_walkforward(e["res"], META, results_dir=e["results"], reports_dir=e["reports"], plot=False)
    assert log.read_bytes() == before
    assert not e["reports"].exists()


def test_save_header_with_missing_column_rejected(saved_env):
    e = saved_env
    e["results"].mkdir()
    log = e["results"] / "walkforward.csv"
    log.write_text(",".join(WF_FIELDS[:-1]) + "\n", encoding="utf-8")
    before = log.read_bytes()
    with pytest.raises(ValueError):
        save_walkforward(e["res"], META, results_dir=e["results"], reports_dir=e["reports"], plot=False)
    assert log.read_bytes() == before
