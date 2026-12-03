"""Tests of the windows command and backtest by strategy id. Only temporary folders, no network."""

import csv
import json
import os

import pytest

from bot import data, runs
from bot.__main__ import main
from bot.config import DEFAULT_CONFIG_PATH, PROJECT_ROOT


def snapshot(path):
    out = []
    if path.exists():
        for root, _, files in os.walk(path):
            for f in files:
                p = os.path.join(root, f)
                st = os.stat(p)
                out.append((p, st.st_size, st.st_mtime_ns))
    return sorted(out)


def read_rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


@pytest.fixture
def env(tmp_path, monkeypatch, make_random_candles):
    """120 daily BTC/USDT candles (the daily candles for the filter come from them too) and a config with strategy variants."""
    data_dir = tmp_path / "data"
    candles = make_random_candles(120, seed=4, start="2021-01-01")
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
        {"id": "ema_ma5", "name": "ema_cross", "enabled": True, "params": {"fast": 3, "slow": 8},
         "filter": {"name": "ma_regime", "params": {"period": 5, "reference_symbol": "BTC/USDT"}}},
        {"id": "hold_ma5", "name": "always_in", "enabled": True, "params": {},
         "filter": {"name": "ma_regime", "params": {"period": 5}}},
        {"id": "hold_halving", "name": "always_in", "enabled": False, "params": {},
         "filter": {"name": "halving_cycle"}},
    ]
    cfg["runtime"]["strategy"] = "ema_cross"
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")

    monkeypatch.setattr(data, "DATA_DIR", data_dir)
    monkeypatch.setattr(runs, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(runs, "REPORTS_DIR", tmp_path / "reports" / "runs")
    monkeypatch.setattr(runs, "git_commit", lambda: "abc1234")
    monkeypatch.setattr(runs, "plot_equity", lambda *a, **k: None)
    return {"cfg": str(cfg_path), "results": tmp_path / "results",
            "reports": tmp_path / "reports" / "runs"}


WIN = ["windows", "--window-days", "20", "--count", "5", "--seed", "1"]


def test_windows_prints_table_and_returns_0(env, capsys):
    code = main(["--config", env["cfg"], *WIN, "--strategy", "ema_ma5", "--no-save"])
    out = capsys.readouterr().out
    assert code == 0
    assert "Strategy" in out and "ema_ma5" in out
    assert "20 days" in out and "seed 1" in out


def test_windows_all_enabled_strategies_listed(env, capsys):
    assert main(["--config", env["cfg"], *WIN, "--no-save"]) == 0
    out = capsys.readouterr().out
    for sid in ("ema_cross", "ema_ma5", "hold_ma5"):
        assert sid in out
    assert "hold_halving" not in out  # disabled


def test_windows_no_save_writes_nothing(env):
    assert main(["--config", env["cfg"], *WIN, "--no-save"]) == 0
    assert not env["results"].exists()
    assert not env["reports"].exists()


def test_windows_saves_log_and_report_dir(env):
    assert main(["--config", env["cfg"], *WIN, "--strategy", "ema_ma5"]) == 0
    rows = read_rows(env["results"] / "windows.csv")
    assert len(rows) == 1
    r = rows[0]
    assert r["strategy"] == "ema_ma5" and r["symbol"] == "BTC/USDT" and r["timeframe"] == "1d"
    assert r["count"] == "5" and r["seed"] == "1" and r["window_days"] == "20"
    assert r["part"] == "all" and r["data_source"] == "bybit"
    assert "filter" in json.loads(r["params"])
    dirs = list(env["reports"].iterdir())
    assert len(dirs) == 1 and dirs[0].name.endswith("_windows")
    assert len(read_rows(dirs[0] / "windows.csv")) == 5
    assert (dirs[0] / "params.json").exists()


def test_windows_second_run_appends(env):
    main(["--config", env["cfg"], *WIN, "--strategy", "ema_cross"])
    main(["--config", env["cfg"], *WIN, "--strategy", "ema_cross"])
    assert len(read_rows(env["results"] / "windows.csv")) == 2


def test_windows_same_seed_same_result(env):
    main(["--config", env["cfg"], *WIN, "--strategy", "ema_cross"])
    main(["--config", env["cfg"], *WIN, "--strategy", "ema_cross"])
    a, b = read_rows(env["results"] / "windows.csv")
    for k in ("beat_bh_pct", "median_return_pct", "worst_return_pct", "median_bh_pct"):
        assert a[k] == b[k]


def test_windows_part_test_uses_test_range(env):
    # 120 candles, train_ratio 0.7 -> the test part starts at index 84 = 2021-01-01 + 84 days
    assert main(["--config", env["cfg"], *WIN, "--strategy", "ema_cross", "--part", "test"]) == 0
    r = read_rows(env["results"] / "windows.csv")[0]
    assert r["part"] == "test"
    assert r["range_start"] == "2021-03-26"
    assert r["range_end"] == "2021-04-30"  # the last candle: index 119


def test_windows_window_longer_than_data_returns_1(env, capsys):
    code = main(["--config", env["cfg"], "windows", "--window-days", "500", "--count", "5",
                 "--strategy", "ema_cross", "--no-save"])
    assert code == 1
    assert "ERROR" in capsys.readouterr().out


def test_windows_longer_than_test_part_returns_1(env, capsys):
    # the test part is 36 candles, the window is 50 days
    code = main(["--config", env["cfg"], "windows", "--window-days", "50", "--count", "3",
                 "--strategy", "ema_cross", "--part", "test", "--no-save"])
    assert code == 1
    assert "ERROR" in capsys.readouterr().out


def test_windows_unknown_strategy_returns_1(env):
    assert main(["--config", env["cfg"], *WIN, "--strategy", "magic"]) == 1
    assert not env["results"].exists()


def test_windows_bad_args_return_1(env, capsys):
    assert main(["--config", env["cfg"], "windows", "--window-days", "0", "--no-save"]) == 1
    assert main(["--config", env["cfg"], "windows", "--window-days", "10", "--count", "0",
                 "--no-save"]) == 1


def test_windows_missing_data_returns_1(env):
    assert main(["--config", env["cfg"], *WIN, "--symbol", "ETH/USDT", "--no-save"]) == 1


# ---------- backtest by id ----------

def test_backtest_by_id_logs_id_and_filter_in_params(env):
    assert main(["--config", env["cfg"], "backtest", "--strategy", "ema_ma5"]) == 0
    rows = read_rows(env["results"] / "backtests.csv")
    assert len(rows) == 3
    assert {r["strategy"] for r in rows} == {"ema_ma5"}
    params = json.loads(rows[0]["params"])
    assert params["filter"]["name"] == "ma_regime"
    assert params["fast"] == 3


def test_backtest_strategy_option_matches_id_not_name(env):
    # ema_cross and ema_ma5 have the same name; --strategy ema_cross selects only the entry with id ema_cross
    assert main(["--config", env["cfg"], "backtest", "--strategy", "ema_cross"]) == 0
    rows = read_rows(env["results"] / "backtests.csv")
    assert {r["strategy"] for r in rows} == {"ema_cross"}
    assert "filter" not in json.loads(rows[0]["params"])


def test_backtest_disabled_strategy_runs_when_selected_by_id(env):
    # hold_halving is disabled, but it runs on an explicit --strategy (the halving filter needs no network)
    assert main(["--config", env["cfg"], "backtest", "--strategy", "hold_halving", "--no-save"]) == 0


def test_backtest_filter_changes_result(env):
    main(["--config", env["cfg"], "backtest", "--strategy", "hold_ma5"])
    rows = read_rows(env["results"] / "backtests.csv")
    full = [r for r in rows if r["segment"] == "full"][0]
    # always_in + the filter is not equal to buy & hold (the first 4 days have no SMA5 -> out of position, then exits)
    assert float(full["return_pct"]) != pytest.approx(float(full["buy_hold_pct"]), abs=1e-6)


def test_backtest_without_enabled_filter_all_enabled_run(env):
    assert main(["--config", env["cfg"], "backtest", "--no-save"]) == 0


def test_real_data_results_reports_untouched(env):
    real = [PROJECT_ROOT / "data", PROJECT_ROOT / "results", PROJECT_ROOT / "reports"]
    before = [snapshot(p) for p in real]
    main(["--config", env["cfg"], *WIN])
    main(["--config", env["cfg"], *WIN, "--no-save", "--symbol", "ETH/USDT"])
    main(["--config", env["cfg"], "backtest", "--strategy", "ema_ma5"])
    assert [snapshot(p) for p in real] == before
