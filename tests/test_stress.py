"""Tests of the stress checks (decision #24): delay in run_backtest, the --fee-mult/--slippage-mult/--delay flags,
validation_symbols in the config and download/backtest --validation. No network, everything in temporary folders."""

import csv
import json
import os

import pandas as pd
import pytest
from conftest import build_candles

from bot import data, runs
from bot.__main__ import main
from bot.backtest import run_backtest
from bot.config import DEFAULT_CONFIG_PATH, PROJECT_ROOT, ConfigError, load_config, validate_config
from bot.data import date_to_ms

# ---------- run_backtest(delay=...) ----------

def bt(candles, strategy="always_in", params=None, **kw):
    kw.setdefault("fee_rate", 0.0)
    kw.setdefault("slippage_rate", 0.0)
    return run_backtest(candles, strategy, params or {}, timeframe="1d", initial_capital=1000,
                        train_ratio=0.5, **kw)


def rising_candles(n=8):
    opens = [100 + 10 * i for i in range(n)]
    closes = [o + 5 for o in opens]
    return build_candles(opens, [c + 1 for c in closes], [o - 1 for o in opens], closes)


def test_delay_two_enters_on_open_of_candle_three():
    candles = rising_candles()
    res = bt(candles, delay=2)
    # final signals: the first 2 are 0, then the original ones (all 1) -> the signal of candle 2 -> entry at the open of candle 3
    assert res.signals.tolist() == [0, 0, 1, 1, 1, 1, 1, 1]
    trade = res.simulation.open_trade
    assert trade["entry_time"] == candles.index[3]
    assert trade["entry_price"] == pytest.approx(candles["open"].iloc[3])
    # until candle 3 capital is unchanged, on candle 3 - close price 135 instead of open 130
    assert res.simulation.equity.iloc[:3].tolist() == [1000, 1000, 1000]
    assert res.simulation.equity.iloc[3] == pytest.approx(1000 / 130 * 135)


def test_no_delay_enters_on_candle_one():
    candles = rising_candles()
    for res in (bt(candles), bt(candles, delay=0)):
        assert res.simulation.open_trade["entry_time"] == candles.index[1]
        assert res.signals.tolist() == [1] * 8


def test_delay_one_enters_on_candle_two():
    candles = rising_candles()
    assert bt(candles, delay=1).simulation.open_trade["entry_time"] == candles.index[2]


def test_delay_zero_is_identical_to_default_behaviour():
    candles = build_candles(*([[100, 101, 99, 103, 104, 102, 108, 107, 111, 110]] * 4))
    a = bt(candles, "ema_cross", {"fast": 2, "slow": 4})
    b = bt(candles, "ema_cross", {"fast": 2, "slow": 4}, delay=0)
    assert a.signals.tolist() == b.signals.tolist()
    assert a.simulation.equity.tolist() == b.simulation.equity.tolist()


def test_delay_shifts_strategy_signals_forward():
    candles = pd.concat([build_candles(*([[100 + i * 2 + (5 if i % 7 < 3 else -5)
                                           for i in range(60)]] * 4))])
    base = bt(candles, "ema_cross", {"fast": 3, "slow": 8})
    delayed = bt(candles, "ema_cross", {"fast": 3, "slow": 8}, delay=3)
    assert delayed.signals.tolist() == [0, 0, 0] + base.signals.tolist()[:-3]
    assert base.signals.sum() > 0  # the test is meaningful: the signals are not empty


def test_delay_is_applied_after_filter():
    candles = build_candles(*([[100 + i * 2 + (5 if i % 7 < 3 else -5) for i in range(60)]] * 4))
    flt = {"name": "ma_regime", "params": {"period": 5}}
    kw = dict(filter=flt, load_daily=lambda symbol: candles)
    base = bt(candles, "always_in", **kw)
    delayed = bt(candles, "always_in", delay=2, **kw)
    assert delayed.signals.tolist() == [0, 0] + base.signals.tolist()[:-2]
    assert 0 < base.signals.sum() < 60  # the filter really switches something off


def test_delay_longer_than_data_means_never_in_market():
    candles = rising_candles(5)
    res = bt(candles, delay=10)
    assert res.signals.tolist() == [0] * 5
    assert res.simulation.open_trade is None
    assert res.simulation.equity.tolist() == [1000] * 5


def test_delay_keeps_fee_and_slippage_on_entry_and_equity_positive():
    candles = rising_candles()
    res = bt(candles, delay=2, fee_rate=0.001, slippage_rate=0.0005)
    trade = res.simulation.open_trade
    assert trade["entry_price"] == pytest.approx(130 * 1.0005)
    # entry: (1000 - fee 1) / price, close of candle 3 = 135
    assert res.simulation.equity.iloc[3] == pytest.approx(999 / (130 * 1.0005) * 135)
    assert (res.simulation.equity > 0).all()


@pytest.mark.parametrize("bad", [-1, 1.5, 1.0, True, False, "1", None])
def test_invalid_delay_raises_value_error(bad):
    with pytest.raises(ValueError):
        bt(rising_candles(), delay=bad)


# ---------- validation_symbols in the config ----------

@pytest.fixture
def config():
    return load_config(DEFAULT_CONFIG_PATH)


def test_default_config_is_valid_and_has_disjoint_validation_symbols(config):
    validate_config(config)
    val = config["validation_symbols"]
    assert val and not set(val) & set(config["symbols"])
    assert len(set(val)) == len(val)
    assert all(s.endswith("/" + config["quote_currency"]) for s in val)


def test_config_without_validation_symbols_is_ok(config):
    config.pop("validation_symbols", None)
    validate_config(config)


def test_config_empty_validation_symbols_is_ok(config):
    config["validation_symbols"] = []
    validate_config(config)


@pytest.mark.parametrize("bad", [
    ["SOL/EUR"],           # not in quote_currency
    ["SOL"],               # not in the X/USDT format
    ["SOL/USDT/X"],
    ["SOL/USDT", "SOL/USDT"],  # duplicate
    [5],                   # not a string
    "SOL/USDT",            # not a list
])
def test_config_bad_validation_symbols_raise(config, bad):
    config["validation_symbols"] = bad
    with pytest.raises(ConfigError):
        validate_config(config)


def test_config_validation_symbol_also_in_symbols_raises(config):
    config["validation_symbols"] = [config["symbols"][0]]
    with pytest.raises(ConfigError):
        validate_config(config)


# ---------- CLI: environment ----------

def write_daily(data_dir, symbol, candles):
    path = data_dir / "bybit" / "1d" / (symbol.replace("/", "-") + ".csv")
    path.parent.mkdir(parents=True, exist_ok=True)
    candles[["timestamp", "open", "high", "low", "close", "volume"]].to_csv(path, index=False)


def read_rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def snapshot(path):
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
    """BTC (traded) and ETH (validation) with 120 daily candles each, a config with validation_symbols."""
    data_dir = tmp_path / "data"
    write_daily(data_dir, "BTC/USDT", make_random_candles(120, seed=4, start="2021-01-01"))
    write_daily(data_dir, "ETH/USDT", make_random_candles(120, seed=5, start="2021-01-01"))

    with open(DEFAULT_CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["symbols"] = ["BTC/USDT"]
    cfg["validation_symbols"] = ["ETH/USDT"]
    cfg["timeframes"] = ["1d"]
    cfg["history"] = {"sources": ["binance", "bybit"], "start": "2021-01-01", "end": None}
    cfg["backtest"]["data_source"] = "bybit"
    cfg["backtest"]["fee_rate"] = 0.001
    cfg["backtest"]["slippage_rate"] = 0.0005
    cfg["strategies"] = [{"name": "ema_cross", "enabled": True, "params": {"fast": 3, "slow": 8}}]
    cfg["runtime"]["strategy"] = "ema_cross"
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")

    monkeypatch.setattr(data, "DATA_DIR", data_dir)
    monkeypatch.setattr(runs, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(runs, "REPORTS_DIR", tmp_path / "reports" / "runs")
    monkeypatch.setattr(runs, "git_commit", lambda: "abc1234")
    monkeypatch.setattr(runs, "plot_equity", lambda *a, **k: None)
    return {"cfg": str(cfg_path), "results": tmp_path / "results", "data": data_dir}


def journal(env):
    return read_rows(env["results"] / "backtests.csv")


BT = ["backtest", "--strategy", "ema_cross", "--symbol", "BTC/USDT"]


# ---------- CLI backtest: stress ----------

def test_fee_mult_doubles_fee_rate_in_journal(env):
    assert main(["--config", env["cfg"], *BT, "--fee-mult", "2"]) == 0
    for r in journal(env):
        assert float(r["fee_rate"]) == pytest.approx(0.002)
        assert float(r["slippage_rate"]) == pytest.approx(0.0005)


def test_slippage_mult_triples_slippage_rate_in_journal(env):
    assert main(["--config", env["cfg"], *BT, "--slippage-mult", "3"]) == 0
    for r in journal(env):
        assert float(r["slippage_rate"]) == pytest.approx(0.0015)
        assert float(r["fee_rate"]) == pytest.approx(0.001)


def test_delay_flag_passes_delay_to_run_backtest(env, monkeypatch):
    import bot.backtest as backtest
    seen = []
    real = backtest.run_backtest

    def spy(*args, **kwargs):
        seen.append(kwargs.get("delay"))
        return real(*args, **kwargs)

    monkeypatch.setattr(backtest, "run_backtest", spy)
    assert main(["--config", env["cfg"], *BT, "--delay", "1", "--no-save"]) == 0
    assert seen == [1]
    seen.clear()
    assert main(["--config", env["cfg"], *BT, "--no-save"]) == 0
    assert seen == [0]


def test_stress_run_has_stress_key_with_nonzero_settings(env):
    assert main(["--config", env["cfg"], *BT, "--fee-mult", "2", "--delay", "1"]) == 0
    for r in journal(env):
        params = json.loads(r["params"])
        assert params["stress"] == {"fee_mult": 2.0, "delay": 1}
        assert float(r["fee_rate"]) == pytest.approx(0.002)  # already multiplied


def test_stress_key_lists_only_changed_settings(env):
    assert main(["--config", env["cfg"], *BT, "--slippage-mult", "3"]) == 0
    assert json.loads(journal(env)[0]["params"])["stress"] == {"slippage_mult": 3.0}


def test_plain_run_has_no_stress_key(env):
    assert main(["--config", env["cfg"], *BT]) == 0
    for r in journal(env):
        assert "stress" not in json.loads(r["params"])
    # explicit default values are not stress either
    assert main(["--config", env["cfg"], *BT, "--fee-mult", "1", "--slippage-mult", "1",
                 "--delay", "0"]) == 0
    for r in journal(env):
        assert "stress" not in json.loads(r["params"])


@pytest.mark.parametrize("flag,value", [("--fee-mult", "-1"), ("--slippage-mult", "-0.5"),
                                        ("--delay", "-1")])
def test_negative_stress_values_return_1_and_write_nothing(env, flag, value):
    assert main(["--config", env["cfg"], *BT, flag, value]) == 1
    assert not env["results"].exists()


def test_stress_run_is_a_separate_row_in_summary(env):
    assert main(["--config", env["cfg"], *BT]) == 0
    assert main(["--config", env["cfg"], *BT, "--fee-mult", "2"]) == 0
    lines = [line for line in (env["results"] / "summary.md").read_text(encoding="utf-8").splitlines()
             if line.startswith("| ema_cross")]
    assert len(lines) == 2
    # a stress run is marked in the summary as STRESS(fee_mult=2) (previously it was "stress={...}")
    assert sum("STRESS(" in line for line in lines) == 1


def test_stress_makes_result_worse_or_equal_with_higher_fee(env):
    main(["--config", env["cfg"], *BT])
    main(["--config", env["cfg"], *BT, "--fee-mult", "5"])
    rows = [r for r in journal(env) if r["segment"] == "full"]
    plain, stressed = rows
    assert "stress" not in json.loads(plain["params"])
    assert float(stressed["return_pct"]) <= float(plain["return_pct"])


# ---------- CLI: --validation ----------

def test_backtest_validation_uses_validation_symbols_instead_of_symbols(env):
    assert main(["--config", env["cfg"], "backtest", "--validation"]) == 0
    assert {r["symbol"] for r in journal(env)} == {"ETH/USDT"}


def test_backtest_without_validation_uses_symbols(env):
    assert main(["--config", env["cfg"], "backtest"]) == 0
    assert {r["symbol"] for r in journal(env)} == {"BTC/USDT"}


# ---------- CLI: download --validation ----------

T0 = date_to_ms("2021-01-01")
H = 3_600_000


class FakeExchange:
    def __init__(self):
        self.calls = []

    def fetch_ohlcv(self, symbol, timeframe, since=None, limit=None):
        self.calls.append(symbol)
        candles = [[T0 + i * H, 1.0, 2.0, 0.5, 1.5, 3.0] for i in range(24)]
        return [c for c in candles if c[0] >= since][:limit]


@pytest.fixture
def dl_env(tmp_path, monkeypatch):
    with open(DEFAULT_CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["symbols"] = ["BTC/USDT"]
    cfg["validation_symbols"] = ["ETH/USDT", "SOL/USDT"]
    cfg["timeframes"] = ["1h"]
    cfg["history"] = {"sources": ["binance", "bybit"], "start": "2021-01-01", "end": "2021-01-02"}
    cfg["backtest"]["data_source"] = "bybit"
    path = tmp_path / "dl.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")

    data_dir = tmp_path / "data"
    created, exchanges = [], {}

    def fake_create(exchange_id):
        created.append(exchange_id)
        exchanges[exchange_id] = FakeExchange()
        return exchanges[exchange_id]

    real_update = data.update_cache

    def update_in_tmp(*args, **kwargs):
        kwargs.update(data_dir=data_dir, current_ms=T0 + 100 * H, sleep=lambda s: None)
        return real_update(*args, **kwargs)

    monkeypatch.setattr(data, "create_exchange", fake_create)
    monkeypatch.setattr(data, "update_cache", update_in_tmp)
    return {"cfg": str(path), "data": data_dir, "created": created, "exchanges": exchanges}


def test_download_validation_creates_only_backtest_source_and_fetches_only_validation_coins(dl_env):
    assert main(["--config", dl_env["cfg"], "download", "--validation"]) == 0
    assert dl_env["created"] == ["bybit"]
    assert set(dl_env["exchanges"]["bybit"].calls) == {"ETH/USDT", "SOL/USDT"}
    assert (dl_env["data"] / "bybit" / "1h" / "ETH-USDT.csv").exists()
    assert (dl_env["data"] / "bybit" / "1h" / "SOL-USDT.csv").exists()
    assert not (dl_env["data"] / "bybit" / "1h" / "BTC-USDT.csv").exists()
    assert not (dl_env["data"] / "binance").exists()


def test_download_without_flag_keeps_old_behaviour(dl_env):
    assert main(["--config", dl_env["cfg"], "download"]) == 0
    assert dl_env["created"] == ["binance", "bybit"]
    for ex in dl_env["exchanges"].values():
        assert set(ex.calls) == {"BTC/USDT"}
    assert not (dl_env["data"] / "bybit" / "1h" / "ETH-USDT.csv").exists()


# ---------- real folders untouched ----------

def test_real_data_results_reports_untouched(env):
    real = [PROJECT_ROOT / "data", PROJECT_ROOT / "results", PROJECT_ROOT / "reports"]
    before = [snapshot(p) for p in real]
    main(["--config", env["cfg"], *BT, "--fee-mult", "2", "--delay", "1"])
    main(["--config", env["cfg"], "backtest", "--validation"])
    assert [snapshot(p) for p in real] == before
