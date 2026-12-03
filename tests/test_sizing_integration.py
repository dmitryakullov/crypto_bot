"""The "position size" layer (decision #35) around the backtester: significance, walk-forward, config,
runner (ban for the live bot) and the backtest command. No network, data in temporary folders."""

import copy
import csv
import json
import types

import numpy as np
import pandas as pd
import pytest

from bot import data, runs
from bot.__main__ import main
from bot.backtest import simulate
from bot.config import DEFAULT_CONFIG_PATH, ConfigError, load_config, validate_bots, validate_config
from bot.runner import compute_target
from bot.significance import random_strategies
from bot.walkforward import run_walkforward

CAP = 1000.0
VOL_SPEC = {"name": "vol_target", "params": {"target_vol": 0.4, "lookback_days": 5}}


# ---------- significance.random_strategies ----------

def trend_candles(make_candles):
    opens = [100, 100, 110, 120, 130, 140]
    closes = [100, 110, 120, 130, 140, 150]
    return make_candles(opens, closes, opens, closes)


def test_random_strategies_real_run_uses_signal_times_sizing(make_candles):
    c = trend_candles(make_candles)
    signals = pd.Series(1, index=c.index)
    half = pd.Series(0.5, index=c.index)
    out = random_strategies(c, signals, 0, 6, "1d", initial_capital=1000, fee_rate=0.0,
                            slippage_rate=0.0, n=5, seed=1, sizing_weights=half,
                            rebalance_threshold=0.1)
    # by hand: at the open of candle 1 (100) buy for 500 -> 5 coins; the weight drift
    # 0.52..0.58 is below the 0.1 threshold, no more orders; at the close 150: 500 + 5*150 = 1250
    assert out["return_pct"] == pytest.approx(25.0)
    # the signal is constant -> all random ones are the same, so the layer is applied to them too
    assert out["random_return_p50"] == pytest.approx(25.0)
    assert out["return_percentile"] == 0.0


def test_random_strategies_sizing_ones_equals_no_sizing(make_random_candles):
    c = make_random_candles(80, seed=21)
    rng = np.random.default_rng(5)
    signals = pd.Series((rng.uniform(size=len(c)) > 0.5).astype(int), index=c.index)
    kw = dict(initial_capital=1000, fee_rate=0.001, slippage_rate=0.0005, n=20, seed=7)
    plain = random_strategies(c, signals, 10, 70, "1d", **kw)
    ones = random_strategies(c, signals, 10, 70, "1d", **kw,
                             sizing_weights=pd.Series(1.0, index=c.index), rebalance_threshold=0.0)
    assert ones == pytest.approx(plain)


def test_random_strategies_sizing_changes_result_and_slices_by_start_end(make_random_candles):
    c = make_random_candles(80, seed=21)
    signals = pd.Series(1, index=c.index)
    kw = dict(initial_capital=1000, fee_rate=0.0, slippage_rate=0.0, n=5, seed=1)
    half = pd.Series(0.5, index=c.index)
    out = random_strategies(c, signals, 20, 60, "1d", **kw, sizing_weights=half,
                            rebalance_threshold=0.0)
    part = c.iloc[20:60]
    sim = simulate(part, pd.Series(0.5, index=part.index), initial_capital=1000, fee_rate=0.0,
                   slippage_rate=0.0, rebalance_threshold=0.0)
    assert out["return_pct"] == pytest.approx((sim.equity.iloc[-1] / 1000 - 1) * 100)


def test_random_strategies_sizing_with_costs_hand_computed(make_candles):
    c = trend_candles(make_candles)
    signals = pd.Series(1, index=c.index)
    out = random_strategies(c, signals, 0, 6, "1d", initial_capital=1000, fee_rate=0.001,
                            slippage_rate=0.0005, n=3, seed=1,
                            sizing_weights=pd.Series(0.5, index=c.index), rebalance_threshold=0.1)
    q = (500 - 0.5) / (100 * 1.0005)
    assert out["return_pct"] == pytest.approx((500 + q * 150) / 1000 * 100 - 100)


# ---------- walk-forward ----------

def wf(candles, sizing=None):
    return run_walkforward(
        candles, "ema_cross", {"fast": 3, "slow": 8}, None, {"fast": [2, 3, 4]},
        timeframe="1d", initial_capital=CAP, fee_rate=0.001, slippage_rate=0.0005,
        train_days=40, test_days=20, metric="return_pct", sizing=sizing)


def test_walkforward_sizing_is_applied(make_random_candles):
    c = make_random_candles(140, seed=31)
    plain, sized = wf(c), wf(c, sizing=VOL_SPEC)
    assert len(plain.folds) == len(sized.folds) > 0
    assert not np.allclose(plain.folds["chosen_return_pct"].to_numpy(),
                           sized.folds["chosen_return_pct"].to_numpy())


def test_walkforward_with_sizing_matches_manual_simulation_of_chosen_combo(make_random_candles):
    from bot.backtest import segment_metrics
    from bot.sizing import compute_sizing
    from bot.strategy import compute_signals

    c = make_random_candles(140, seed=31)
    res = wf(c, sizing=VOL_SPEC)
    weights, thr = compute_sizing(VOL_SPEC, c, "1d")
    row = res.folds.iloc[0]
    fast = int(row["chosen"].split()[0].split("=")[1])
    sig = compute_signals("ema_cross", c, {"fast": fast, "slow": 8})
    sim = simulate(c, sig.astype(float) * weights, initial_capital=CAP, fee_rate=0.001,
                   slippage_rate=0.0005, rebalance_threshold=thr)
    expected = segment_metrics(sim, 40, 60, "1d")["return_pct"]
    assert row["chosen_return_pct"] == pytest.approx(expected)


def test_walkforward_sizing_all_ones_equals_no_sizing(make_random_candles, monkeypatch):
    import bot.sizing as sizing_pkg
    fake = types.SimpleNamespace(weights=lambda candles, *, timeframe: pd.Series(1.0, index=candles.index),
                                 label=lambda p: "ones")
    monkeypatch.setitem(sizing_pkg.SIZINGS, "ones", fake)
    c = make_random_candles(140, seed=31)
    plain = wf(c)
    ones = wf(c, sizing={"name": "ones", "params": {"rebalance_threshold": 0.0}})
    assert ones.folds["chosen_return_pct"].tolist() == pytest.approx(
        plain.folds["chosen_return_pct"].tolist())


def test_walkforward_bad_sizing_raises(make_random_candles):
    with pytest.raises(ValueError):
        wf(make_random_candles(140), sizing={"name": "nope", "params": {}})


# ---------- config ----------

@pytest.fixture
def config():
    return copy.deepcopy(load_config(DEFAULT_CONFIG_PATH))


def strat(config, sid="vol_target_hold"):
    return next(s for s in config["strategies"] if s.get("id", s["name"]) == sid)


def test_default_config_has_disabled_sizing_variants(config):
    for sid in ("vol_target_hold", "champion_btc_4h_vol", "champion_eth_4h_vol"):
        s = strat(config, sid)
        assert s["enabled"] is False
        assert s["sizing"]["name"] == "vol_target"


@pytest.mark.parametrize("bad", ["vol_target", 5, ["vol_target"], None])
def test_config_sizing_not_object_raises(config, bad):
    strat(config)["sizing"] = bad
    with pytest.raises(ConfigError, match="sizing"):
        validate_config(config)


def test_config_sizing_without_name_raises(config):
    strat(config)["sizing"] = {"params": {}}
    with pytest.raises(ConfigError, match="name"):
        validate_config(config)


@pytest.mark.parametrize("bad", ["", "vol-target", "1abc", 5, None])
def test_config_sizing_bad_name_raises(config, bad):
    strat(config)["sizing"] = {"name": bad, "params": {}}
    with pytest.raises(ConfigError):
        validate_config(config)


@pytest.mark.parametrize("bad", ["x", 1, [1], None])
def test_config_sizing_params_not_object_raises(config, bad):
    strat(config)["sizing"] = {"name": "vol_target", "params": bad}
    with pytest.raises(ConfigError, match="params"):
        validate_config(config)


def test_config_sizing_without_params_is_ok(config):
    strat(config)["sizing"] = {"name": "vol_target"}
    validate_config(config)


def test_config_grid_with_sizing_key_raises(config):
    s = strat(config)
    s["grid"] = {"sizing.target_vol": [0.3, 0.4]}
    with pytest.raises(ConfigError, match="sizing"):
        validate_config(config)


def test_validate_bots_rejects_pair_with_sizing_strategy(config):
    config["runtime"]["bots"] = [{"name": "x", "capital_usdt": 100, "pairs": [
        {"strategy": "champion_btc_4h_vol", "symbol": "BTC/USDT", "timeframe": "4h"}]}]
    with pytest.raises(ConfigError, match="sizing"):
        validate_bots(config)


def test_validate_bots_still_accepts_pair_without_sizing(config):
    config["runtime"]["bots"] = [{"name": "x", "capital_usdt": 100, "pairs": [
        {"strategy": "champion_btc_4h", "symbol": "BTC/USDT", "timeframe": "4h"}]}]
    validate_bots(config)


def test_default_config_bots_validate(config):
    validate_bots(config)


# ---------- runner: second line of defense ----------

def test_compute_target_refuses_strategy_with_sizing_and_touches_nothing(config):
    class Market:
        calls = 0

        def candles(self, *a):
            Market.calls += 1
            raise AssertionError("candles must not be requested")

    pair = {"strategy": "champion_btc_4h_vol", "symbol": "BTC/USDT", "timeframe": "4h"}
    with pytest.raises(ValueError, match="sizing"):
        compute_target(config, pair, Market())
    assert Market.calls == 0


# ---------- backtest command ----------

@pytest.fixture
def env(tmp_path, monkeypatch, make_random_candles):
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
        {"id": "plain", "name": "ema_cross", "enabled": True, "params": {"fast": 3, "slow": 8}},
        {"id": "sized", "name": "ema_cross", "enabled": True, "params": {"fast": 3, "slow": 8},
         "sizing": {"name": "vol_target",
                    "params": {"target_vol": 0.4, "lookback_days": 5, "rebalance_threshold": 0.1}}},
    ]
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    monkeypatch.setattr(data, "DATA_DIR", data_dir)
    monkeypatch.setattr(runs, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(runs, "REPORTS_DIR", tmp_path / "reports" / "runs")
    monkeypatch.setattr(runs, "git_commit", lambda: "abc1234")
    monkeypatch.setattr(runs, "plot_equity", lambda *a, **k: None)
    return {"cfg": str(cfg_path), "results": tmp_path / "results"}


def read_rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_cli_backtest_sized_strategy_logs_sizing_and_prints_orders(env, capsys):
    assert main(["--config", env["cfg"], "backtest", "--strategy", "sized"]) == 0
    out = capsys.readouterr().out
    assert "Total orders" in out
    rows = read_rows(env["results"] / "backtests.csv")
    assert len(rows) == 3
    for r in rows:
        params = json.loads(r["params"])
        assert params["sizing"]["name"] == "vol_target"
        assert params["sizing"]["params"]["lookback_days"] == 5


def test_cli_backtest_plain_strategy_has_no_sizing_in_log_and_no_orders_line(env, capsys):
    assert main(["--config", env["cfg"], "backtest", "--strategy", "plain"]) == 0
    assert "Total orders" not in capsys.readouterr().out
    for r in read_rows(env["results"] / "backtests.csv"):
        assert "sizing" not in json.loads(r["params"])


def test_cli_backtest_sized_result_differs_from_plain(env):
    assert main(["--config", env["cfg"], "backtest"]) == 0
    full = {r["strategy"]: r for r in read_rows(env["results"] / "backtests.csv")
            if r["segment"] == "full"}
    assert set(full) == {"plain", "sized"}
    assert float(full["plain"]["return_pct"]) != pytest.approx(float(full["sized"]["return_pct"]))


def test_cli_backtest_sized_with_missing_warmup_data_returns_error_not_crash(env, tmp_path):
    # the period is shorter than the volatility window: the backtest must not crash with a traceback
    code = main(["--config", env["cfg"], "backtest", "--strategy", "sized", "--no-save",
                 "--start", "2021-02-01", "--end", "2021-02-04"])
    assert code in (0, 1)
