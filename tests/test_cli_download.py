"""Tests of the download command and the main() start. No network and no writes to the real data/."""

import json

import pytest

from bot import data
from bot.__main__ import main
from bot.config import DEFAULT_CONFIG_PATH
from bot.data import date_to_ms

T0 = date_to_ms("2021-01-01")
H = 3_600_000


class FakeExchange:
    """1h candles for the day 2021-01-01. For symbols from bad_symbols it fails with an error."""

    def __init__(self, bad_symbols=()):
        self.bad_symbols = set(bad_symbols)
        self.calls = []

    def fetch_ohlcv(self, symbol, timeframe, since=None, limit=None):
        self.calls.append(symbol)
        if symbol in self.bad_symbols:
            raise ValueError("no such pair")
        step = {"1h": H, "4h": 4 * H}[timeframe]
        candles = [[T0 + i * step, 1.0, 2.0, 0.5, 1.5, 3.0] for i in range(24 * H // step)]
        return [c for c in candles if c[0] >= since][:limit]


@pytest.fixture
def cfg_path(tmp_path):
    """A copy of the main config with a short history: one day."""
    with open(DEFAULT_CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["symbols"] = ["BTC/USDT", "ETH/USDT"]
    cfg["timeframes"] = ["1h"]
    cfg["history"] = {"sources": ["bybit"], "start": "2021-01-01", "end": "2021-01-02"}
    cfg["backtest"]["data_source"] = "bybit"
    path = tmp_path / "cfg.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    return path


@pytest.fixture
def data_dir(tmp_path):
    return tmp_path / "data"


@pytest.fixture
def patch_data(monkeypatch, data_dir):
    """Replaces the exchange and redirects the cache to a temporary folder.

    DATA_DIR is baked into the default value of update_cache, so replacing bot.data.DATA_DIR
    would not work: we wrap update_cache and pass data_dir explicitly.
    """
    def install(exchange):
        monkeypatch.setattr(data, "create_exchange", lambda exchange_id: exchange)
        real_update = data.update_cache

        def update_in_tmp(*args, **kwargs):
            kwargs["data_dir"] = data_dir
            kwargs["current_ms"] = T0 + 100 * H
            kwargs["sleep"] = lambda s: None
            return real_update(*args, **kwargs)

        monkeypatch.setattr(data, "update_cache", update_in_tmp)
        return exchange

    return install


def test_download_success_returns_zero_and_writes_files(cfg_path, data_dir, patch_data, capsys):
    ex = patch_data(FakeExchange())
    code = main(["--config", str(cfg_path), "download"])
    assert code == 0
    assert (data_dir / "bybit" / "1h" / "BTC-USDT.csv").exists()
    assert (data_dir / "bybit" / "1h" / "ETH-USDT.csv").exists()
    assert set(ex.calls) == {"BTC/USDT", "ETH/USDT"}
    out = capsys.readouterr().out
    assert "BTC/USDT" in out and "ETH/USDT" in out


def test_download_from_several_sources_writes_separate_folders(tmp_path, data_dir, patch_data,
                                                               monkeypatch):
    # two source exchanges: each has its own folder data/<exchange>/<timeframe>/
    with open(DEFAULT_CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["symbols"] = ["BTC/USDT"]
    cfg["timeframes"] = ["1h"]
    cfg["history"] = {"sources": ["binance", "bybit"], "start": "2021-01-01", "end": "2021-01-02"}
    cfg["backtest"]["data_source"] = "binance"
    path = tmp_path / "multi.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")

    created = []

    def fake_create(exchange_id):
        created.append(exchange_id)
        return FakeExchange()

    patch_data(FakeExchange())
    monkeypatch.setattr(data, "create_exchange", fake_create)

    assert main(["--config", str(path), "download"]) == 0
    assert created == ["binance", "bybit"]
    assert (data_dir / "binance" / "1h" / "BTC-USDT.csv").exists()
    assert (data_dir / "bybit" / "1h" / "BTC-USDT.csv").exists()


def test_failing_exchange_creation_does_not_stop_other_sources(tmp_path, data_dir, patch_data,
                                                               monkeypatch, capsys):
    # the first exchange is not created (for example, a wrong name), the second one is still downloaded
    with open(DEFAULT_CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["symbols"] = ["BTC/USDT"]
    cfg["timeframes"] = ["1h"]
    cfg["history"] = {"sources": ["binance", "bybit"], "start": "2021-01-01", "end": "2021-01-02"}
    cfg["backtest"]["data_source"] = "binance"
    path = tmp_path / "multi.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")

    def fake_create(exchange_id):
        if exchange_id == "binance":
            raise AttributeError("no such exchange")
        return FakeExchange()

    patch_data(FakeExchange())
    monkeypatch.setattr(data, "create_exchange", fake_create)

    assert main(["--config", str(path), "download"]) == 1
    assert not (data_dir / "binance").exists()
    assert (data_dir / "bybit" / "1h" / "BTC-USDT.csv").exists()
    assert "ERROR creating the exchange" in capsys.readouterr().out


def test_download_one_failing_pair_does_not_stop_others(cfg_path, data_dir, patch_data, capsys):
    patch_data(FakeExchange(bad_symbols=["BTC/USDT"]))  # the first pair fails
    code = main(["--config", str(cfg_path), "download"])
    assert code == 1
    assert not (data_dir / "bybit" / "1h" / "BTC-USDT.csv").exists()
    assert (data_dir / "bybit" / "1h" / "ETH-USDT.csv").exists()  # the second pair is downloaded anyway
    assert "ERROR" in capsys.readouterr().out


def test_download_all_pairs_failing_returns_one(cfg_path, patch_data):
    patch_data(FakeExchange(bad_symbols=["BTC/USDT", "ETH/USDT"]))
    assert main(["--config", str(cfg_path), "download"]) == 1


def test_download_twice_is_idempotent(cfg_path, data_dir, patch_data):
    patch_data(FakeExchange())
    assert main(["--config", str(cfg_path), "download"]) == 0
    first = (data_dir / "bybit" / "1h" / "BTC-USDT.csv").read_text()
    assert main(["--config", str(cfg_path), "download"]) == 0
    assert (data_dir / "bybit" / "1h" / "BTC-USDT.csv").read_text() == first


def test_download_does_not_touch_real_data_dir(cfg_path, patch_data):
    before = sorted(data.DATA_DIR.rglob("*")) if data.DATA_DIR.exists() else []
    patch_data(FakeExchange())
    main(["--config", str(cfg_path), "download"])
    after = sorted(data.DATA_DIR.rglob("*")) if data.DATA_DIR.exists() else []
    assert before == after


def test_download_with_bad_config_returns_one(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    assert main(["--config", str(bad), "download"]) == 1
    assert "Config error" in capsys.readouterr().out


def test_main_without_command_runs_check():
    assert main([]) == 0


def test_main_check_returns_zero():
    assert main(["check"]) == 0


def test_main_unknown_command_exits_with_error():
    with pytest.raises(SystemExit):
        main(["frobnicate"])
