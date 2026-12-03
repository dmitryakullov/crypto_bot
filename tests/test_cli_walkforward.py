"""Tests of the walkforward command. Only temporary folders, no network."""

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
    """120 daily BTC/USDT candles and a config with strategies with and without a grid."""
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
        {"id": "ema_grid", "name": "ema_cross", "enabled": True, "params": {"fast": 3, "slow": 8},
         "grid": {"fast": [2, 3], "slow": [6, 8]}},
        {"id": "ema_ma_grid", "name": "ema_cross", "enabled": True,
         "params": {"fast": 3, "slow": 8},
         "filter": {"name": "ma_regime", "params": {"period": 5, "reference_symbol": "BTC/USDT"}},
         "grid": {"fast": [2, 3], "filter.period": [3, 5, 8]}},
    ]
    cfg["runtime"]["strategy"] = "ema_cross"
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")

    monkeypatch.setattr(data, "DATA_DIR", data_dir)
    monkeypatch.setattr(runs, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(runs, "REPORTS_DIR", tmp_path / "reports" / "runs")
    monkeypatch.setattr(runs, "git_commit", lambda: "abc1234")
    return {"cfg": str(cfg_path), "results": tmp_path / "results",
            "reports": tmp_path / "reports" / "runs"}


WF = ["walkforward", "--train-days", "40", "--test-days", "20"]


def test_walkforward_prints_table_and_returns_0(env, capsys):
    code = main(["--config", env["cfg"], *WF, "--strategy", "ema_grid", "--symbol", "BTC/USDT",
                 "--timeframe", "1d", "--no-save"])
    out = capsys.readouterr().out
    assert code == 0
    assert "ema_grid" in out and "buy & hold" in out
    assert "How often" in out
    assert "Steps: 4" in out and "parameter combinations: 4" in out  # 120 candles: steps starting at 0, 20, 40, 60


def test_walkforward_filter_grid_works(env, capsys):
    code = main(["--config", env["cfg"], *WF, "--strategy", "ema_ma_grid", "--no-save"])
    out = capsys.readouterr().out
    assert code == 0
    assert "parameter combinations: 6" in out and "filter.period=" in out


def test_walkforward_metric_flag_accepted_and_shown(env, capsys):
    assert main(["--config", env["cfg"], *WF, "--strategy", "ema_grid", "--metric", "return_pct",
                 "--no-save"]) == 0
    assert "return_pct" in capsys.readouterr().out


def test_walkforward_bad_metric_rejected(env):
    with pytest.raises(SystemExit):
        main(["--config", env["cfg"], *WF, "--strategy", "ema_grid", "--metric", "magic"])


def test_walkforward_no_save_writes_nothing(env):
    assert main(["--config", env["cfg"], *WF, "--strategy", "ema_grid", "--no-save"]) == 0
    assert not env["results"].exists()
    assert not env["reports"].exists()


def test_walkforward_passes_sizing_and_logs_it(env, monkeypatch):
    # a strategy with a layer: the CLI passes sizing to run_walkforward and writes it to the journal
    import bot.walkforward as walkforward

    cfg = json.loads(open(env["cfg"], encoding="utf-8").read())
    spec = {"name": "vol_target", "params": {"target_vol": 0.4, "lookback_days": 10}}
    cfg["strategies"].append({"id": "ema_grid_vol", "name": "ema_cross", "enabled": True,
                              "params": {"fast": 3, "slow": 8}, "sizing": spec,
                              "grid": {"fast": [2, 3], "slow": [6, 8]}})
    with open(env["cfg"], "w", encoding="utf-8") as f:
        json.dump(cfg, f)
    calls = []
    original = walkforward.run_walkforward

    def spy(*args, **kwargs):
        calls.append(kwargs.get("sizing"))
        return original(*args, **kwargs)

    monkeypatch.setattr(walkforward, "run_walkforward", spy)
    assert main(["--config", env["cfg"], *WF, "--strategy", "ema_grid_vol", "--no-plot"]) == 0
    assert calls == [spec]
    (row,) = read_rows(env["results"] / "walkforward.csv")
    assert json.loads(row["params"])["sizing"] == spec

    calls.clear()
    assert main(["--config", env["cfg"], *WF, "--strategy", "ema_grid", "--no-save"]) == 0
    assert calls == [None]


def test_walkforward_no_plot_skips_png_only(env):
    assert main(["--config", env["cfg"], *WF, "--strategy", "ema_grid", "--no-plot"]) == 0
    assert len(read_rows(env["results"] / "walkforward.csv")) == 1
    (run_dir,) = list(env["reports"].iterdir())
    names = {f.name for f in run_dir.iterdir()}
    assert "equity.png" not in names
    assert {"folds.csv", "params.json"} <= names


def test_walkforward_draws_png_by_default(env):
    assert main(["--config", env["cfg"], *WF, "--strategy", "ema_grid"]) == 0
    (run_dir,) = list(env["reports"].iterdir())
    assert (run_dir / "equity.png").exists()


def test_walkforward_saves_log_and_report_dir(env):
    assert main(["--config", env["cfg"], *WF, "--strategy", "ema_grid", "--metric", "return_pct"]) == 0
    (row,) = read_rows(env["results"] / "walkforward.csv")
    assert row["strategy"] == "ema_grid" and row["symbol"] == "BTC/USDT"
    assert row["timeframe"] == "1d" and row["data_source"] == "bybit"
    assert row["train_days"] == "40" and row["test_days"] == "20" and row["metric"] == "return_pct"
    assert row["folds"] == "4" and row["combos"] == "4"
    assert json.loads(row["grid"]) == {"fast": [2, 3], "slow": [6, 8]}
    (run_dir,) = list(env["reports"].iterdir())
    assert run_dir.name.endswith("_wf")
    assert len(read_rows(run_dir / "folds.csv")) == 4
    assert (run_dir / "params.json").exists() and (run_dir / "equity.png").exists()


def test_walkforward_second_run_appends(env):
    main(["--config", env["cfg"], *WF, "--strategy", "ema_grid"])
    main(["--config", env["cfg"], *WF, "--strategy", "ema_grid"])
    assert len(read_rows(env["results"] / "walkforward.csv")) == 2


def test_walkforward_without_strategy_runs_only_strategies_with_grid(env, capsys):
    assert main(["--config", env["cfg"], *WF, "--no-save"]) == 0
    out = capsys.readouterr().out
    assert "ema_grid" in out and "ema_ma_grid" in out
    assert "ema_cross 1d" not in out and "ema_cross BTC" not in out  # it does not run without a grid


def test_walkforward_strategy_without_grid_returns_1(env, capsys):
    assert main(["--config", env["cfg"], *WF, "--strategy", "ema_cross", "--no-save"]) == 1
    assert "grid" in capsys.readouterr().out
    assert not env["results"].exists()


def test_walkforward_unknown_strategy_returns_1(env):
    assert main(["--config", env["cfg"], *WF, "--strategy", "magic"]) == 1
    assert not env["results"].exists()


def test_walkforward_not_enough_data_returns_1(env, capsys):
    code = main(["--config", env["cfg"], "walkforward", "--train-days", "100", "--test-days", "50",
                 "--strategy", "ema_grid", "--no-save"])
    assert code == 1
    assert "ERROR" in capsys.readouterr().out


@pytest.mark.parametrize("train,test", [("0", "10"), ("10", "0"), ("-5", "10")])
def test_walkforward_bad_days_return_1(env, train, test, capsys):
    code = main(["--config", env["cfg"], "walkforward", "--train-days", train, "--test-days", test,
                 "--strategy", "ema_grid", "--no-save"])
    assert code == 1
    assert "ERROR" in capsys.readouterr().out


def test_walkforward_missing_data_returns_1(env):
    assert main(["--config", env["cfg"], *WF, "--strategy", "ema_grid", "--symbol", "ETH/USDT",
                 "--no-save"]) == 1


def test_real_data_results_reports_untouched(env):
    real = [PROJECT_ROOT / "data", PROJECT_ROOT / "results", PROJECT_ROOT / "reports"]
    before = [snapshot(p) for p in real]
    main(["--config", env["cfg"], *WF, "--strategy", "ema_grid"])
    main(["--config", env["cfg"], *WF, "--strategy", "ema_grid", "--symbol", "ETH/USDT"])
    assert [snapshot(p) for p in real] == before
