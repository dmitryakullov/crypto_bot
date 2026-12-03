"""Tests of the rotation command. Data, journal and reports - only in temporary folders, no network."""

import csv
import json

import pytest

from bot import data, runs
from bot.__main__ import main
from bot.config import DEFAULT_CONFIG_PATH


def write_candles(data_dir, symbol, candles):
    path = data_dir / "bybit" / "1d" / f"{symbol}-USDT.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    candles[["timestamp", "open", "high", "low", "close", "volume"]].to_csv(path, index=False)


@pytest.fixture
def env(tmp_path, monkeypatch, make_random_candles):
    data_dir = tmp_path / "data"
    for i, sym in enumerate(["BTC", "ETH", "XRP"]):
        write_candles(data_dir, sym, make_random_candles(80, seed=20 + i, start="2021-01-01"))

    with open(DEFAULT_CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["symbols"] = ["BTC/USDT", "ETH/USDT"]
    cfg["validation_symbols"] = ["XRP/USDT"]
    cfg["timeframes"] = ["1d"]
    cfg["history"] = {"sources": ["bybit"], "start": "2021-01-01", "end": None}
    cfg["backtest"]["data_source"] = "bybit"
    cfg["strategies"] = [{"name": "ema_cross", "enabled": True, "params": {"fast": 3, "slow": 8}}]
    cfg["rotations"] = [
        {"id": "rot_test", "enabled": False, "assets": ["BTC/USDT", "ETH/USDT"],
         "lookback_days": 5, "cash_filter": False, "direct_switch": True},
        {"id": "rot_test_cash", "enabled": False, "assets": ["BTC/USDT", "ETH/USDT"],
         "lookback_days": 5, "cash_filter": True, "direct_switch": True},
    ]
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")

    monkeypatch.setattr(data, "DATA_DIR", data_dir)
    monkeypatch.setattr(runs, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(runs, "REPORTS_DIR", tmp_path / "reports" / "runs")
    monkeypatch.setattr(runs, "git_commit", lambda: "abc1234")
    monkeypatch.setattr(runs, "plot_equity", lambda *a, **k: None)
    return {"cfg": str(cfg_path), "cfg_path": cfg_path, "cfg_data": cfg, "data": data_dir,
            "results": tmp_path / "results", "reports": tmp_path / "reports" / "runs"}


def read_rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_rotation_saves_three_rows_and_prints_report(env, capsys):
    code = main(["--config", env["cfg"], "rotation", "--strategy", "rot_test"])
    assert code == 0
    rows = read_rows(env["results"] / "backtests.csv")
    assert len(rows) == 3
    assert {r["segment"] for r in rows} == {"full", "train", "test"}
    assert {r["symbol"] for r in rows} == {"BTC+ETH"}
    assert {r["strategy"] for r in rows} == {"rot_test"}
    params = json.loads(rows[0]["params"])
    assert params["lookback_days"] == 5
    assert params["assets"] == ["BTC/USDT", "ETH/USDT"]
    assert "stress" not in params
    assert (env["results"] / "summary.md").exists()
    out = capsys.readouterr().out
    assert "B&H ETH" in out and "50/50" in out and "Switches BTC↔ETH" in out


def test_rotation_via_usdt_records_stress_and_direct_false(env):
    assert main(["--config", env["cfg"], "rotation", "--strategy", "rot_test", "--via-usdt"]) == 0
    rows = read_rows(env["results"] / "backtests.csv")
    assert len(rows) == 3
    params = json.loads(rows[0]["params"])
    assert params["stress"]["via_usdt"] == 1
    assert params["direct_switch"] is False


def test_rotation_via_usdt_not_better_than_direct(env):
    main(["--config", env["cfg"], "rotation", "--strategy", "rot_test", "--no-save"])
    main(["--config", env["cfg"], "rotation", "--strategy", "rot_test", "--via-usdt"])
    via = [r for r in read_rows(env["results"] / "backtests.csv") if r["segment"] == "full"][0]
    main(["--config", env["cfg"], "rotation", "--strategy", "rot_test"])
    direct = [r for r in read_rows(env["results"] / "backtests.csv") if r["segment"] == "full"][-1]
    assert float(via["return_pct"]) <= float(direct["return_pct"]) + 1e-9


def test_rotation_stress_fee_mult_and_delay_recorded(env):
    assert main(["--config", env["cfg"], "rotation", "--strategy", "rot_test",
                 "--fee-mult", "2", "--delay", "1"]) == 0
    params = json.loads(read_rows(env["results"] / "backtests.csv")[0]["params"])
    assert params["stress"] == {"fee_mult": 2.0, "delay": 1}


def test_rotation_no_save_writes_nothing(env):
    assert main(["--config", env["cfg"], "rotation", "--strategy", "rot_test", "--no-save"]) == 0
    assert not env["results"].exists() and not env["reports"].exists()


def test_rotation_unknown_strategy_returns_1(env):
    assert main(["--config", env["cfg"], "rotation", "--strategy", "nope", "--no-save"]) == 1
    assert not env["results"].exists()


def test_rotation_without_strategy_and_nothing_enabled_returns_1(env):
    assert main(["--config", env["cfg"], "rotation", "--no-save"]) == 1
    assert not env["results"].exists()


def test_rotation_without_strategy_runs_enabled_ones(env):
    cfg = env["cfg_data"]
    cfg["rotations"][1]["enabled"] = True
    env["cfg_path"].write_text(json.dumps(cfg), encoding="utf-8")
    assert main(["--config", env["cfg"], "rotation"]) == 0
    rows = read_rows(env["results"] / "backtests.csv")
    assert {r["strategy"] for r in rows} == {"rot_test_cash"} and len(rows) == 3


def test_rotation_negative_stress_args_return_1(env):
    for extra in (["--delay", "-1"], ["--fee-mult", "-1"], ["--slippage-mult", "-0.5"]):
        assert main(["--config", env["cfg"], "rotation", "--strategy", "rot_test", "--no-save",
                     *extra]) == 1


def test_rotation_validation_uses_validation_symbols(env):
    assert main(["--config", env["cfg"], "rotation", "--strategy", "rot_test", "--validation"]) == 0
    rows = read_rows(env["results"] / "backtests.csv")
    assert len(rows) == 3 and {r["symbol"] for r in rows} == {"BTC+XRP"}
    assert json.loads(rows[0]["params"])["assets"] == ["BTC/USDT", "XRP/USDT"]


def test_rotation_missing_second_coin_returns_1_without_traceback(env, capsys):
    (env["data"] / "bybit" / "1d" / "ETH-USDT.csv").unlink()
    code = main(["--config", env["cfg"], "rotation", "--strategy", "rot_test"])
    captured = capsys.readouterr()
    assert code == 1
    assert "Traceback" not in captured.out + captured.err
    assert "ERROR" in captured.out
    assert not (env["results"] / "backtests.csv").exists()


def test_rotation_missing_timeframe_returns_1(env):
    assert main(["--config", env["cfg"], "rotation", "--strategy", "rot_test",
                 "--timeframe", "4h", "--no-save"]) == 1
