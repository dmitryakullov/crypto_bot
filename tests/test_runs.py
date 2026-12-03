"""Tests of the bot.runs run journal. Everything is written to temporary folders only."""

import csv
import json

import pandas as pd
import pytest

from bot import runs
from bot.backtest import run_backtest
from bot.runs import FIELDS, build_summary, save_run


@pytest.fixture(autouse=True)
def no_git(monkeypatch):
    monkeypatch.setattr(runs, "git_commit", lambda: "abc1234")


@pytest.fixture
def result(make_candles):
    high = [10, 11, 12, 13, 12, 9.5, 14]
    low = [8, 9, 10, 11, 8.5, 8, 9]
    close = [9, 10, 12, 12.5, 9, 9.2, 14]
    opens = [9, 10, 11, 12.5, 12, 9.5, 9.2]
    c = make_candles(opens, high, low, close)
    return run_backtest(c, "donchian_breakout", {"entry_period": 2, "exit_period": 2},
                        timeframe="1d", initial_capital=1000, fee_rate=0.0,
                        slippage_rate=0.0, train_ratio=0.7)


@pytest.fixture
def meta():
    return {"strategy": "donchian_breakout", "params": {"entry_period": 2, "exit_period": 2},
            "label": "2/2", "symbol": "BTC/USDT", "timeframe": "1d", "data_source": "binance",
            "start": "2021-01-01", "end": None, "initial_capital": 1000, "fee_rate": 0.0,
            "slippage_rate": 0.0, "train_ratio": 0.7}


@pytest.fixture
def dirs(tmp_path):
    return {"results_dir": tmp_path / "results", "reports_dir": tmp_path / "reports"}


def read_rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# ---------- save_run ----------

def test_save_run_writes_three_segment_rows(result, meta, dirs):
    save_run(result, meta, plot=False, **dirs)
    rows = read_rows(dirs["results_dir"] / "backtests.csv")
    assert [r["segment"] for r in rows] == ["full", "train", "test"]
    assert list(rows[0].keys()) == FIELDS
    assert len({r["run_id"] for r in rows}) == 1
    full, train, test = rows
    assert float(full["return_pct"]) == pytest.approx(-24.0)
    assert float(test["return_pct"]) == pytest.approx(-24.0)
    assert float(train["return_pct"]) == pytest.approx(0.0)
    assert float(full["buy_hold_pct"]) == pytest.approx((14 / 9 - 1) * 100, abs=1e-3)
    assert full["candles"] == "7" and train["candles"] == "4" and test["candles"] == "3"
    assert full["n_trades"] == "1" and train["n_trades"] == "0"
    assert full["strategy"] == "donchian_breakout" and full["symbol"] == "BTC/USDT"
    assert json.loads(full["params"]) == {"entry_period": 2, "exit_period": 2}
    assert full["seg_start"] == "2021-01-01 00:00" and test["seg_start"] == "2021-01-05 00:00"
    assert full["git_commit"] == "abc1234"
    assert full["end"] == ""  # None is written as an empty string


def test_save_run_creates_report_folder_with_files(result, meta, dirs):
    run_dir = save_run(result, meta, plot=True, **dirs)
    assert run_dir.parent == dirs["reports_dir"]
    for name in ("params.json", "trades.csv", "years.csv", "equity.png"):
        assert (run_dir / name).stat().st_size > 0, name
    params = json.loads((run_dir / "params.json").read_text(encoding="utf-8"))
    assert params["strategy"] == "donchian_breakout"
    assert params["run_id"] == run_dir.name
    trades = pd.read_csv(run_dir / "trades.csv")
    assert len(trades) == 1 and trades["pnl_pct"].iloc[0] == pytest.approx(-24.0)
    years = pd.read_csv(run_dir / "years.csv")
    assert years["year"].tolist() == [2021]


def test_save_run_without_plot_skips_png(result, meta, dirs):
    run_dir = save_run(result, meta, plot=False, **dirs)
    assert not (run_dir / "equity.png").exists()


def test_second_save_appends_and_does_not_overwrite(result, meta, dirs):
    save_run(result, meta, plot=False, **dirs)
    first = (dirs["results_dir"] / "backtests.csv").read_text(encoding="utf-8")
    save_run(result, meta, plot=False, **dirs)
    text = (dirs["results_dir"] / "backtests.csv").read_text(encoding="utf-8")
    assert text.startswith(first)          # old rows are untouched
    rows = read_rows(dirs["results_dir"] / "backtests.csv")
    assert len(rows) == 6
    assert text.count("run_id,") == 1      # one header


def test_two_saves_in_same_second_use_different_folders(result, meta, dirs):
    a = save_run(result, meta, plot=False, **dirs)
    b = save_run(result, meta, plot=False, **dirs)
    c = save_run(result, meta, plot=False, **dirs)
    assert len({a, b, c}) == 3
    assert all(p.is_dir() for p in (a, b, c))
    ids = {r["run_id"] for r in read_rows(dirs["results_dir"] / "backtests.csv")}
    assert ids == {a.name, b.name, c.name}


def test_save_run_with_foreign_columns_raises_and_leaves_file_unchanged(result, meta, dirs):
    dirs["results_dir"].mkdir(parents=True)
    path = dirs["results_dir"] / "backtests.csv"
    path.write_text("a,b,c\n1,2,3\n", encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(ValueError):
        save_run(result, meta, plot=False, **dirs)
    assert path.read_bytes() == before


def test_save_run_with_reordered_columns_raises(result, meta, dirs):
    dirs["results_dir"].mkdir(parents=True)
    path = dirs["results_dir"] / "backtests.csv"
    path.write_text(",".join(reversed(FIELDS)) + "\n", encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(ValueError):
        save_run(result, meta, plot=False, **dirs)
    assert path.read_bytes() == before


# ---------- build_summary ----------

def row(run_time, segment="test", ret=20.0, bh=10.0, dd=-5.0, strategy="ema_cross",
        params='{"fast": 2, "slow": 5}', symbol="BTC/USDT", timeframe="1d",
        source="binance", start="2021-01-01", end=""):
    r = dict.fromkeys(FIELDS, "")
    r.update(run_id=f"id_{run_time}_{ret}", run_time=run_time, strategy=strategy, params=params,
             symbol=symbol, timeframe=timeframe, data_source=source, start=start, end=end,
             segment=segment, return_pct=ret, buy_hold_pct=bh, max_dd_pct=dd)
    return r


def write_log(results_dir, rows):
    runs.append_rows(results_dir / "backtests.csv", rows)


def test_summary_without_log_hints_how_to_run(tmp_path):
    text = build_summary(tmp_path / "results")
    assert "python -m bot backtest" in text


def test_summary_uses_latest_run_and_only_test_segment(tmp_path):
    write_log(tmp_path, [
        row("2021-01-01 10:00:00", ret=5.0, bh=10.0),                    # old: a loss
        row("2021-01-02 10:00:00", ret=20.0, bh=10.0),                   # new: a win
        row("2021-01-02 10:00:00", segment="full", ret=999.0, bh=1.0),   # not test -> not in the summary
        row("2021-01-02 10:00:00", segment="train", ret=888.0, bh=1.0),
    ])
    text = build_summary(tmp_path)
    assert "✅ +20% / +10%" in text
    assert "+5%" not in text
    assert "+999%" not in text and "+888%" not in text
    assert "(-5%)" in text


def test_summary_latest_wins_even_if_written_first(tmp_path):
    # The order of rows in the file does not matter, run_time does
    write_log(tmp_path, [
        row("2021-01-02 10:00:00", ret=20.0, bh=10.0),
        row("2021-01-01 10:00:00", ret=5.0, bh=10.0),
    ])
    text = build_summary(tmp_path)
    assert "+20%" in text and "+5%" not in text


def test_summary_mark_depends_on_beating_buy_hold(tmp_path):
    write_log(tmp_path, [
        row("2021-01-01 10:00:00", strategy="ema_cross", ret=30.0, bh=10.0),
        row("2021-01-01 10:00:00", strategy="donchian_breakout", ret=-5.0, bh=10.0,
            params='{"entry_period": 20, "exit_period": 10}'),
        row("2021-01-01 10:00:00", strategy="equal", ret=10.0, bh=10.0),
    ])
    lines = {line.split("|")[1].strip(): line for line in build_summary(tmp_path).splitlines()
             if line.startswith("| ") and "---" not in line}
    assert "✅" in lines["ema_cross"]
    assert "❌" in lines["donchian_breakout"]
    assert "❌" in lines["equal"]  # a tie does not count as a win


def test_summary_keeps_different_combinations_separate(tmp_path):
    write_log(tmp_path, [
        row("2021-01-01 10:00:00", params='{"fast": 2, "slow": 5}', ret=11.0),
        row("2021-01-02 10:00:00", params='{"fast": 3, "slow": 9}', ret=22.0),
        row("2021-01-02 10:00:00", symbol="ETH/USDT", ret=33.0),
    ])
    text = build_summary(tmp_path)
    assert "fast=2, slow=5" in text and "fast=3, slow=9" in text
    assert "+11%" in text and "+22%" in text and "+33%" in text


def test_summary_of_real_saved_run(result, meta, dirs):
    save_run(result, meta, plot=False, **dirs)
    text = build_summary(dirs["results_dir"])
    assert "donchian_breakout" in text
    assert "❌" in text            # -24% vs +12% buy & hold
    assert "✅" not in text.split("✅ - the strategy")[0]
