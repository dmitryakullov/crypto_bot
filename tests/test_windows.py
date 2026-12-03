"""Tests of bot.windows: random windows, table, summary, the windows.csv journal."""

import csv
import json

import pandas as pd
import pytest

from bot import runs
from bot.backtest import segment_metrics, simulate, split_index
from bot.windows import WINDOW_FIELDS, part_range, random_windows, save_windows, summarize, window_length, window_table

# ---------- window_length ----------

@pytest.mark.parametrize("days,tf,expected", [
    (365, "1d", 365), (365, "4h", 2190), (365, "1h", 8760), (1, "4h", 6), (7, "1d", 7),
    (1, "1w", 1),  # less than one candle -> minimum 1
])
def test_window_length(days, tf, expected):
    assert window_length(days, tf) == expected


@pytest.mark.parametrize("days", [0, -1, True, 1.5, "30", None])
def test_window_length_bad_days_raises(days):
    with pytest.raises(ValueError):
        window_length(days, "1d")


# ---------- part_range ----------

def test_part_range_all_and_test():
    assert part_range(10, "all", 0.7) == (0, 10)
    assert part_range(10, "test", 0.7) == (split_index(10, 0.7), 10) == (7, 10)


def test_part_range_unknown_part_raises():
    with pytest.raises(ValueError):
        part_range(10, "train", 0.7)


# ---------- random_windows ----------

def test_random_windows_inside_range_and_right_length():
    w = random_windows(10, 50, 8, 100, seed=1)
    assert len(w) == 100
    for s, e in w:
        assert e - s == 8
        assert 10 <= s and e <= 50


def test_random_windows_reproducible_and_seed_matters():
    a = random_windows(0, 1000, 50, 20, seed=7)
    b = random_windows(0, 1000, 50, 20, seed=7)
    c = random_windows(0, 1000, 50, 20, seed=8)
    assert a == b
    assert a != c


def test_random_windows_equal_to_range_has_single_start():
    w = random_windows(5, 25, 20, 10, seed=3)
    assert w == [(5, 25)] * 10


def test_random_windows_both_extreme_starts_are_reachable():
    # in the range [0, 12) a window of 10: starts 0, 1, 2; with many windows all of them occur
    starts = {s for s, _ in random_windows(0, 12, 10, 300, seed=0)}
    assert starts == {0, 1, 2}


def test_random_windows_too_long_raises():
    with pytest.raises(ValueError):
        random_windows(0, 10, 11, 5, seed=0)


@pytest.mark.parametrize("count", [0, -3])
def test_random_windows_bad_count_raises(count):
    with pytest.raises(ValueError):
        random_windows(0, 100, 10, count, seed=0)


# ---------- window_table ----------

def make_sim(make_candles):
    # Manual calculation (fee and slippage 0):
    # signals [0,0,0,1,0,0]: buy at open[4]=100, sell at open[5]=200
    # equity = [1000,1000,1000,1000,2000,2000]; buy&hold = 10 * close = [1100,1210,1210,1000,2000,2000]
    opens = [100, 110, 121, 121, 100, 200]
    closes = [110, 121, 121, 100, 200, 200]
    c = make_candles(opens, opens, opens, closes)
    c["high"] = c[["open", "close"]].max(axis=1)
    c["low"] = c[["open", "close"]].min(axis=1)
    sig = pd.Series([0, 0, 0, 1, 0, 0], index=c.index)
    return simulate(c, sig, initial_capital=1000.0, fee_rate=0.0, slippage_rate=0.0)


def test_window_table_matches_hand_numbers(make_candles):
    sim = make_sim(make_candles)
    assert sim.equity.tolist() == pytest.approx([1000, 1000, 1000, 1000, 2000, 2000])
    t = window_table(sim, [(2, 6), (1, 4)], "1d")
    assert list(t.columns) == ["start", "end", "return_pct", "buy_hold_pct", "max_dd_pct",
                               "bh_max_dd_pct"]
    # window (2,6): equity 1000 -> 2000, bh 1210 -> 2000, bh drawdown = 1000/1210-1
    r = t.iloc[0]
    assert r["return_pct"] == pytest.approx(100.0)
    assert r["buy_hold_pct"] == pytest.approx((2000 / 1210 - 1) * 100)
    assert r["max_dd_pct"] == pytest.approx(0.0)
    assert r["bh_max_dd_pct"] == pytest.approx((1000 / 1210 - 1) * 100)
    assert r["start"] == sim.equity.index[2] and r["end"] == sim.equity.index[5]
    # window (1,4): equity stays at 1000, bh 1100 -> 1000
    r = t.iloc[1]
    assert r["return_pct"] == pytest.approx(0.0)
    assert r["buy_hold_pct"] == pytest.approx((1000 / 1100 - 1) * 100)
    assert r["bh_max_dd_pct"] == pytest.approx((1000 / 1210 - 1) * 100)


def test_window_table_matches_segment_metrics(make_candles):
    sim = make_sim(make_candles)
    wins = [(0, 3), (1, 5), (3, 6)]
    t = window_table(sim, wins, "1d")
    for (s, e), (_, row) in zip(wins, t.iterrows()):
        m = segment_metrics(sim, s, e, "1d")
        for k in ("start", "end", "return_pct", "buy_hold_pct", "max_dd_pct", "bh_max_dd_pct"):
            assert row[k] == m[k]


def test_window_table_empty_windows_gives_empty_table(make_candles):
    sim = make_sim(make_candles)
    assert window_table(sim, [], "1d").empty


# ---------- summarize ----------

def manual_table():
    return pd.DataFrame({
        "return_pct": [10.0, -5.0, 20.0, 0.0],
        "buy_hold_pct": [5.0, -10.0, 25.0, 0.0],
        "max_dd_pct": [-10.0, -20.0, -30.0, 0.0],
        "bh_max_dd_pct": [-5.0, -40.0, -10.0, -25.0],
    })


def test_summarize_hand_table():
    s = summarize(manual_table())
    assert s["beat_bh_pct"] == pytest.approx(50.0)     # 10>5 and -5>-10; 20<25; 0 is not greater than 0
    assert s["positive_pct"] == pytest.approx(50.0)    # 10 and 20
    assert s["median_return_pct"] == pytest.approx(5.0)
    assert s["median_bh_pct"] == pytest.approx(2.5)
    assert s["worst_return_pct"] == -5.0 and s["worst_bh_pct"] == -10.0
    assert s["best_return_pct"] == 20.0 and s["best_bh_pct"] == 25.0
    assert s["median_dd_pct"] == pytest.approx(-15.0)
    assert s["median_bh_dd_pct"] == pytest.approx(-17.5)
    assert s["worst_dd_pct"] == -30.0 and s["worst_bh_dd_pct"] == -40.0


def test_summarize_single_row():
    t = pd.DataFrame({"return_pct": [3.0], "buy_hold_pct": [1.0], "max_dd_pct": [-2.0],
                      "bh_max_dd_pct": [-4.0]})
    s = summarize(t)
    assert s["beat_bh_pct"] == 100.0 and s["positive_pct"] == 100.0
    assert s["median_return_pct"] == 3.0


def test_summarize_empty_raises():
    t = pd.DataFrame(columns=["return_pct", "buy_hold_pct", "max_dd_pct", "bh_max_dd_pct"])
    with pytest.raises(ValueError):
        summarize(t)


def test_summarize_keys_are_all_in_window_fields():
    s = summarize(manual_table())
    assert set(s) <= set(WINDOW_FIELDS)


# ---------- save_windows ----------

META = {"strategy": "ema_cross_ma200", "params": {"fast": 3, "slow": 8}, "symbol": "BTC/USDT",
        "timeframe": "1d", "data_source": "binance", "part": "all", "window_days": 365,
        "count": 4, "seed": 42, "range_start": "2020-01-01", "range_end": "2022-01-01"}


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(runs, "git_commit", lambda: "abc1234")
    return {"results_dir": tmp_path / "results", "reports_dir": tmp_path / "reports"}


def read_rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_save_windows_writes_log_and_report_dir(dirs):
    table = manual_table()
    run_dir = save_windows(summarize(table), table, META, **dirs)
    rows = read_rows(dirs["results_dir"] / "windows.csv")
    assert len(rows) == 1
    with open(dirs["results_dir"] / "windows.csv", encoding="utf-8") as f:
        assert next(csv.reader(f)) == WINDOW_FIELDS
    r = rows[0]
    assert r["strategy"] == "ema_cross_ma200" and r["git_commit"] == "abc1234"
    assert r["seed"] == "42" and r["count"] == "4" and r["window_days"] == "365"
    assert json.loads(r["params"]) == {"fast": 3, "slow": 8}
    assert float(r["beat_bh_pct"]) == pytest.approx(50.0)
    assert float(r["median_bh_dd_pct"]) == pytest.approx(-17.5)
    assert run_dir.parent == dirs["reports_dir"] and run_dir.name.endswith("_windows")
    assert (run_dir / "windows.csv").exists() and (run_dir / "params.json").exists()
    assert len(read_rows(run_dir / "windows.csv")) == 4
    params = json.loads((run_dir / "params.json").read_text(encoding="utf-8"))
    assert params["strategy"] == "ema_cross_ma200" and params["seed"] == 42


def test_save_windows_appends_second_call(dirs):
    table = manual_table()
    d1 = save_windows(summarize(table), table, META, **dirs)
    d2 = save_windows(summarize(table), table, {**META, "seed": 43}, **dirs)
    rows = read_rows(dirs["results_dir"] / "windows.csv")
    assert [r["seed"] for r in rows] == ["42", "43"]
    assert d1 != d2 and d1.exists() and d2.exists()  # one second - the folders do not overwrite each other
    text = (dirs["results_dir"] / "windows.csv").read_text(encoding="utf-8")
    assert text.count("run_time") == 1  # one header


def test_save_windows_foreign_header_raises_and_keeps_file(dirs):
    dirs["results_dir"].mkdir(parents=True)
    log = dirs["results_dir"] / "windows.csv"
    log.write_text("a,b,c\n1,2,3\n", encoding="utf-8")
    before = log.read_bytes()
    table = manual_table()
    with pytest.raises(ValueError):
        save_windows(summarize(table), table, META, **dirs)
    assert log.read_bytes() == before
    assert not dirs["reports_dir"].exists() or not any(dirs["reports_dir"].iterdir())
