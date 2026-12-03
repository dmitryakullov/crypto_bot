"""Tests of the backtest and report commands. Data, journal and reports - only in temporary folders."""

import csv
import json
import os

import pytest

from bot import data, runs
from bot.__main__ import main
from bot.config import DEFAULT_CONFIG_PATH, PROJECT_ROOT


def snapshot(path):
    """A list of (path, size, mtime) of all files in the folder, to notice any changes."""
    out = []
    if path.exists():
        for root, _, files in os.walk(path):
            for f in files:
                p = os.path.join(root, f)
                st = os.stat(p)
                out.append((p, st.st_size, st.st_mtime_ns))
    return sorted(out)


@pytest.fixture
def env(tmp_path, monkeypatch, make_random_candles):
    """Config + 60 daily BTC/USDT candles on the "exchange" bybit in a temporary folder."""
    data_dir = tmp_path / "data"
    candles = make_random_candles(60, seed=1, start="2021-01-01")
    path = data_dir / "bybit" / "1d" / "BTC-USDT.csv"
    path.parent.mkdir(parents=True)
    candles[["timestamp", "open", "high", "low", "close", "volume"]].to_csv(path, index=False)

    with open(DEFAULT_CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["symbols"] = ["BTC/USDT"]
    cfg["timeframes"] = ["1d"]
    cfg["history"] = {"sources": ["bybit"], "start": "2021-01-01", "end": None}
    cfg["backtest"]["data_source"] = "bybit"
    cfg["strategies"] = [
        {"name": "ema_cross", "enabled": True, "params": {"fast": 3, "slow": 8}},
        {"name": "donchian_breakout", "enabled": True,
         "params": {"entry_period": 5, "exit_period": 3}},
    ]
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")

    monkeypatch.setattr(data, "DATA_DIR", data_dir)
    monkeypatch.setattr(runs, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(runs, "REPORTS_DIR", tmp_path / "reports" / "runs")
    monkeypatch.setattr(runs, "git_commit", lambda: "abc1234")
    # without pictures: faster, and the PNG is tested separately in test_runs
    monkeypatch.setattr(runs, "plot_equity", lambda *a, **k: None)
    return {"cfg": str(cfg_path), "results": tmp_path / "results",
            "reports": tmp_path / "reports" / "runs", "candles": candles}


def read_rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_backtest_saves_log_reports_and_summary(env, capsys):
    code = main(["--config", env["cfg"], "backtest"])
    assert code == 0
    rows = read_rows(env["results"] / "backtests.csv")
    assert len(rows) == 6  # 2 strategies x 3 parts
    assert {r["strategy"] for r in rows} == {"ema_cross", "donchian_breakout"}
    assert {r["segment"] for r in rows} == {"full", "train", "test"}
    assert {r["data_source"] for r in rows} == {"bybit"}
    summary = env["results"] / "summary.md"
    assert summary.exists()
    text = summary.read_text(encoding="utf-8")
    assert "ema_cross" in text and "donchian_breakout" in text
    assert len(list(env["reports"].iterdir())) == 2
    assert "ema_cross" in capsys.readouterr().out


def test_backtest_no_save_creates_nothing(env):
    code = main(["--config", env["cfg"], "backtest", "--no-save"])
    assert code == 0
    assert not env["results"].exists()
    assert not env["reports"].exists()


@pytest.fixture
def plot_calls(env, monkeypatch):
    """Counts the plot-drawing calls (instead of the stub from env)."""
    calls = []
    monkeypatch.setattr(runs, "plot_equity", lambda result, meta, path: calls.append(path))
    return calls


def test_backtest_draws_plot_by_default(env, plot_calls):
    assert main(["--config", env["cfg"], "backtest"]) == 0
    assert len(plot_calls) == 2  # one plot per run
    assert all(p.name == "equity.png" for p in plot_calls)


def test_backtest_no_plot_skips_plot_but_saves_everything_else(env, plot_calls):
    assert main(["--config", env["cfg"], "backtest", "--no-plot"]) == 0
    assert plot_calls == []
    assert len(read_rows(env["results"] / "backtests.csv")) == 6
    assert (env["results"] / "summary.md").exists()
    run_dirs = list(env["reports"].iterdir())
    assert len(run_dirs) == 2
    for d in run_dirs:
        assert {"params.json", "trades.csv", "years.csv"} <= {f.name for f in d.iterdir()}


def test_backtest_no_plot_with_no_save_writes_nothing(env, plot_calls):
    assert main(["--config", env["cfg"], "backtest", "--no-plot", "--no-save"]) == 0
    assert plot_calls == []
    assert not env["results"].exists() and not env["reports"].exists()


def test_backtest_strategy_filter(env):
    assert main(["--config", env["cfg"], "backtest", "--strategy", "ema_cross"]) == 0
    rows = read_rows(env["results"] / "backtests.csv")
    assert len(rows) == 3 and {r["strategy"] for r in rows} == {"ema_cross"}


def test_backtest_unknown_strategy_returns_1(env):
    assert main(["--config", env["cfg"], "backtest", "--strategy", "magic"]) == 1
    assert not (env["results"] / "backtests.csv").exists()


def test_backtest_missing_data_returns_1(env):
    # there is no ETH data in the folder
    assert main(["--config", env["cfg"], "backtest", "--symbol", "ETH/USDT", "--no-save"]) == 1


def test_backtest_missing_timeframe_or_source_returns_1(env):
    assert main(["--config", env["cfg"], "backtest", "--timeframe", "4h", "--no-save"]) == 1
    assert main(["--config", env["cfg"], "backtest", "--source", "binance", "--no-save"]) == 1


def test_backtest_start_and_end_filters_period(env):
    code = main(["--config", env["cfg"], "backtest", "--strategy", "ema_cross",
                 "--start", "2021-02-01", "--end", "2021-03-01"])
    assert code == 0
    full = [r for r in read_rows(env["results"] / "backtests.csv") if r["segment"] == "full"][0]
    assert full["seg_start"] == "2021-02-01 00:00"
    assert full["seg_end"] == "2021-02-28 00:00"   # end is not included
    assert full["candles"] == "28"
    assert full["start"] == "2021-02-01" and full["end"] == "2021-03-01"


def test_backtest_period_with_one_candle_returns_1(env):
    code = main(["--config", env["cfg"], "backtest", "--start", "2021-02-01",
                 "--end", "2021-02-02", "--no-save"])
    assert code == 1


def test_backtest_result_matches_manual_simulation(env):
    # End-to-end check: the number from the journal matches an independent manual simulation
    main(["--config", env["cfg"], "backtest", "--strategy", "ema_cross"])
    full = [r for r in read_rows(env["results"] / "backtests.csv") if r["segment"] == "full"][0]
    c = env["candles"]
    close, open_ = c["close"].to_numpy(), c["open"].to_numpy()
    ema_f = c["close"].ewm(span=3, adjust=False).mean().to_numpy()
    ema_s = c["close"].ewm(span=8, adjust=False).mean().to_numpy()
    sig = (ema_f > ema_s).astype(int)
    sig[:8] = 0
    cash, qty = 1000.0, 0.0
    for i in range(1, len(c)):
        if sig[i - 1] == 1 and qty == 0:
            price = open_[i] * 1.0005
            qty = cash * 0.999 / price
            cash = 0.0
        elif sig[i - 1] == 0 and qty > 0:
            cash = qty * open_[i] * 0.9995 * 0.999
            qty = 0.0
    final = cash + qty * close[-1]
    assert float(full["return_pct"]) == pytest.approx((final / 1000 - 1) * 100, abs=1e-3)
    bh = 1000 * 0.999 / (open_[0] * 1.0005) * close[-1]
    assert float(full["buy_hold_pct"]) == pytest.approx((bh / 1000 - 1) * 100, abs=1e-3)


def test_report_without_log_writes_summary_with_hint(env, capsys):
    assert main(["--config", env["cfg"], "report"]) == 0
    text = (env["results"] / "summary.md").read_text(encoding="utf-8")
    assert "python -m bot backtest" in text
    assert "python -m bot backtest" in capsys.readouterr().out


def test_report_rebuilds_summary_from_log(env):
    main(["--config", env["cfg"], "backtest"])
    summary = env["results"] / "summary.md"
    summary.unlink()
    assert main(["--config", env["cfg"], "report"]) == 0
    assert "ema_cross" in summary.read_text(encoding="utf-8")


def test_real_data_results_reports_untouched(env):
    real = [PROJECT_ROOT / "data", PROJECT_ROOT / "results", PROJECT_ROOT / "reports"]
    before = [snapshot(p) for p in real]
    main(["--config", env["cfg"], "backtest"])
    main(["--config", env["cfg"], "backtest", "--no-save", "--symbol", "ETH/USDT"])
    main(["--config", env["cfg"], "report"])
    assert [snapshot(p) for p in real] == before
