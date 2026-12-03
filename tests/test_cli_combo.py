"""Tests of the combo command (step 5a). Data and journal - only in temporary folders, no network."""

import csv
import json
import os

import pytest

from bot import data, runs
from bot.__main__ import main
from bot.combo import COMBO_FIELDS
from bot.config import DEFAULT_CONFIG_PATH, PROJECT_ROOT


@pytest.fixture
def env(tmp_path, monkeypatch, make_random_candles):
    """Config + 150 daily candles each of BTC/USDT and ETH/USDT; the champion is ema_cross on BTC 1d."""
    data_dir = tmp_path / "data"
    for sym, seed in (("BTC-USDT", 1), ("ETH-USDT", 2)):
        candles = make_random_candles(150, seed=seed, start="2021-01-01")
        path = data_dir / "bybit" / "1d" / f"{sym}.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        candles[["timestamp", "open", "high", "low", "close", "volume"]].to_csv(path, index=False)

    with open(DEFAULT_CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["symbols"] = ["BTC/USDT", "ETH/USDT"]
    cfg["timeframes"] = ["1d"]
    cfg["history"] = {"sources": ["bybit"], "start": "2021-01-01", "end": None}
    cfg["backtest"]["data_source"] = "bybit"
    cfg["strategies"] = [
        {"id": "champ_ema", "name": "ema_cross", "enabled": True, "params": {"fast": 3, "slow": 8}},
        {"id": "don", "name": "donchian_breakout", "enabled": True,
         "params": {"entry_period": 5, "exit_period": 3}},
    ]
    cfg["rotations"] = [{"id": "rot_30", "enabled": False, "assets": ["BTC/USDT", "ETH/USDT"],
                         "lookback_days": 30, "cash_filter": False, "direct_switch": True}]
    cfg["runtime"]["bots"] = [
        {"name": "champion", "capital_usdt": 1000,
         "pairs": [{"strategy": "champ_ema", "symbol": "BTC/USDT", "timeframe": "1d"}]},
        {"name": "other", "capital_usdt": 1000,
         "pairs": [{"strategy": "champ_ema", "symbol": "ETH/USDT", "timeframe": "1d"}]},
    ]
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")

    monkeypatch.setattr(data, "DATA_DIR", data_dir)
    monkeypatch.setattr(runs, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(runs, "REPORTS_DIR", tmp_path / "reports" / "runs")
    monkeypatch.setattr(runs, "git_commit", lambda: "abc1234")
    return {"cfg": str(cfg_path), "cfg_dict": cfg, "cfg_path": cfg_path, "data": data_dir,
            "results": tmp_path / "results", "log": tmp_path / "results" / "combos.csv"}


def read_rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_combo_without_strategy_returns_1(env, capsys):
    assert main(["--config", env["cfg"], "combo"]) == 1
    assert not env["results"].exists()


def test_combo_unknown_strategy_returns_1(env):
    assert main(["--config", env["cfg"], "combo", "--strategy", "magic"]) == 1
    assert not env["results"].exists()


def test_combo_unknown_bot_returns_1(env):
    assert main(["--config", env["cfg"], "combo", "--strategy", "don", "--bot", "ghost"]) == 1
    assert not env["results"].exists()


def test_combo_strategy_prints_report_and_writes_two_rows(env, capsys):
    code = main(["--config", env["cfg"], "combo", "--strategy", "don", "--symbol", "ETH/USDT"])
    assert code == 0
    out = capsys.readouterr().out
    assert "full period" in out and "test" in out and "Blend candidate" in out
    rows = read_rows(env["log"])
    assert len(rows) == 2
    assert [r["part"] for r in rows] == ["full", "test"]
    for r in rows:
        assert r["strategy"] == "don" and r["symbol"] == "ETH/USDT"
        assert r["timeframe"] == "1d" and r["bot"] == "champion"
        assert r["data_source"] == "bybit" and r["git_commit"] == "abc1234"
        assert set(r) == set(COMBO_FIELDS)
        assert -1.0 <= float(r["corr"]) <= 1.0
    full, test = rows
    assert int(test["days"]) < int(full["days"])
    assert test["end"] == full["end"]


def test_combo_all_symbols_when_symbol_not_given(env):
    assert main(["--config", env["cfg"], "combo", "--strategy", "don"]) == 0
    rows = read_rows(env["log"])
    assert {r["symbol"] for r in rows} == {"BTC/USDT", "ETH/USDT"}
    assert len(rows) == 4


def test_combo_champion_against_itself_has_corr_one(env):
    # the strategy = the champion's pair, so the correlation is 1 and the blend = the champion
    assert main(["--config", env["cfg"], "combo", "--strategy", "champ_ema", "--symbol", "BTC/USDT"]) == 0
    for r in read_rows(env["log"]):
        assert float(r["corr"]) == pytest.approx(1.0, abs=1e-3)
        assert float(r["mix_sharpe"]) == pytest.approx(float(r["champ_sharpe"]), abs=1e-3)
        assert float(r["sharpe"]) == pytest.approx(float(r["champ_sharpe"]), abs=1e-3)


def test_combo_bot_option_changes_champion(env):
    # the bot other trades ETH with the same ema_cross: the strategy on ETH matches it
    assert main(["--config", env["cfg"], "combo", "--strategy", "champ_ema",
                 "--symbol", "ETH/USDT", "--bot", "other"]) == 0
    for r in read_rows(env["log"]):
        assert r["bot"] == "other"
        assert float(r["corr"]) == pytest.approx(1.0, abs=1e-3)


def test_combo_rotation_logged_with_pair_symbol(env, capsys):
    code = main(["--config", env["cfg"], "combo", "--strategy", "rot_30"])
    assert code == 0
    rows = read_rows(env["log"])
    assert len(rows) == 2
    assert {r["symbol"] for r in rows} == {"BTC+ETH"}
    assert {r["strategy"] for r in rows} == {"rot_30"}
    assert "Blend candidate" in capsys.readouterr().out


def test_combo_appends_to_existing_log(env):
    assert main(["--config", env["cfg"], "combo", "--strategy", "don", "--symbol", "BTC/USDT"]) == 0
    assert main(["--config", env["cfg"], "combo", "--strategy", "don", "--symbol", "ETH/USDT"]) == 0
    assert len(read_rows(env["log"])) == 4


def test_combo_no_save_writes_nothing(env, capsys):
    assert main(["--config", env["cfg"], "combo", "--strategy", "don", "--no-save"]) == 0
    assert not env["results"].exists()
    assert "Blend candidate" in capsys.readouterr().out


def test_combo_missing_strategy_data_returns_1_without_traceback(env, capsys):
    (env["data"] / "bybit" / "1d" / "ETH-USDT.csv").unlink()
    code = main(["--config", env["cfg"], "combo", "--strategy", "don", "--symbol", "ETH/USDT"])
    assert code == 1
    assert "ERROR" in capsys.readouterr().out
    assert not env["log"].exists()


def test_combo_missing_champion_data_returns_1(env):
    (env["data"] / "bybit" / "1d" / "BTC-USDT.csv").unlink()
    assert main(["--config", env["cfg"], "combo", "--strategy", "don", "--symbol", "ETH/USDT"]) == 1
    assert not env["log"].exists()


def test_combo_missing_timeframe_returns_1(env):
    assert main(["--config", env["cfg"], "combo", "--strategy", "don", "--timeframe", "4h"]) == 1
    assert not env["log"].exists()


def test_combo_wrong_log_header_returns_1_and_keeps_file(env):
    env["results"].mkdir()
    env["log"].write_text("a,b\n1,2\n", encoding="utf-8")
    before = env["log"].read_bytes()
    assert main(["--config", env["cfg"], "combo", "--strategy", "don", "--symbol", "BTC/USDT"]) == 1
    assert env["log"].read_bytes() == before


def test_combo_real_results_untouched(env):
    real = PROJECT_ROOT / "results" / "combos.csv"
    before = real.read_bytes() if real.exists() else None
    main(["--config", env["cfg"], "combo", "--strategy", "don"])
    main(["--config", env["cfg"], "combo", "--strategy", "rot_30"])
    after = real.read_bytes() if real.exists() else None
    assert before == after
    assert os.path.exists(env["log"])
