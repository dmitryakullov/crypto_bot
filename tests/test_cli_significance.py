"""Tests of the significance command. Only temporary folders, no network."""

import csv
import json
import os

import pytest

from bot import data, runs
from bot.__main__ import main
from bot.config import DEFAULT_CONFIG_PATH, PROJECT_ROOT
from bot.significance import SIGNIFICANCE_FIELDS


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


def write_daily(data_dir, symbol, candles):
    path = data_dir / "bybit" / "1d" / (symbol.replace("/", "-") + ".csv")
    path.parent.mkdir(parents=True, exist_ok=True)
    candles[["timestamp", "open", "high", "low", "close", "volume"]].to_csv(path, index=False)


@pytest.fixture
def env(tmp_path, monkeypatch, make_random_candles):
    """BTC (trading) and ETH (validation) with 120 daily candles each."""
    data_dir = tmp_path / "data"
    write_daily(data_dir, "BTC/USDT", make_random_candles(120, seed=4, start="2021-01-01"))
    write_daily(data_dir, "ETH/USDT", make_random_candles(120, seed=5, start="2021-01-01"))

    with open(DEFAULT_CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["symbols"] = ["BTC/USDT"]
    cfg["validation_symbols"] = ["ETH/USDT"]
    cfg["timeframes"] = ["1d"]
    cfg["history"] = {"sources": ["bybit"], "start": "2021-01-01", "end": None}
    cfg["backtest"]["data_source"] = "bybit"
    cfg["strategies"] = [{"name": "ema_cross", "enabled": True, "params": {"fast": 3, "slow": 8}}]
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


SIG = ["significance", "--strategy", "ema_cross", "--symbol", "BTC/USDT", "--timeframe", "1d",
       "--part", "test", "--count", "50", "--random-count", "20"]


def test_significance_prints_table_and_returns_0(env, capsys):
    assert main(["--config", env["cfg"], *SIG, "--no-save"]) == 0
    out = capsys.readouterr().out
    assert "Strategy" in out and "ema_cross" in out and "BTC" in out


def test_significance_passes_sizing_to_random_strategies(env, monkeypatch, capsys):
    # a strategy with a layer: the CLI must pass the layer's shares and threshold to the comparison with random strategies
    import bot.significance as significance

    cfg = json.loads(open(env["cfg"], encoding="utf-8").read())
    cfg["strategies"].append({
        "id": "ema_vol", "name": "ema_cross", "enabled": True, "params": {"fast": 3, "slow": 8},
        "sizing": {"name": "vol_target", "params": {"target_vol": 0.4, "lookback_days": 10,
                                                    "rebalance_threshold": 0.05}}})
    with open(env["cfg"], "w", encoding="utf-8") as f:
        json.dump(cfg, f)
    calls = []
    original = significance.random_strategies

    def spy(*args, **kwargs):
        calls.append(kwargs)
        return original(*args, **kwargs)

    monkeypatch.setattr(significance, "random_strategies", spy)
    args = [a if a != "ema_cross" else "ema_vol" for a in SIG]
    assert main(["--config", env["cfg"], *args, "--no-save"]) == 0
    (kw,) = calls
    assert kw["sizing_weights"] is not None and kw["sizing_weights"].max() > 0
    assert kw["rebalance_threshold"] == 0.05

    calls.clear()
    assert main(["--config", env["cfg"], *SIG, "--no-save"]) == 0  # without a layer - None
    assert calls[0]["sizing_weights"] is None and calls[0]["rebalance_threshold"] == 0.0


def test_significance_no_save_writes_nothing(env):
    assert main(["--config", env["cfg"], *SIG, "--no-save"]) == 0
    assert not env["results"].exists()
    assert not env["reports"].exists()


def test_significance_saves_one_row_with_expected_columns(env):
    assert main(["--config", env["cfg"], *SIG]) == 0
    path = env["results"] / "significance.csv"
    with open(path, encoding="utf-8", newline="") as f:
        assert next(csv.reader(f)) == SIGNIFICANCE_FIELDS
    rows = read_rows(path)
    assert len(rows) == 1
    r = rows[0]
    assert r["strategy"] == "ema_cross" and r["symbol"] == "BTC/USDT" and r["timeframe"] == "1d"
    assert r["part"] == "test" and r["data_source"] == "bybit" and r["git_commit"] == "abc1234"
    assert r["n"] == "50" and r["random_n"] == "20" and r["seed"] == "42"
    assert r["range_start"] == "2021-03-26" and r["range_end"] == "2021-04-30"  # test part
    assert 0 <= float(r["p_sharpe_above_bh"]) <= 100
    assert 0 <= float(r["sharpe_percentile"]) <= 100
    assert float(r["sharpe_p05"]) <= float(r["sharpe_p50"]) <= float(r["sharpe_p95"])
    assert "stress" not in json.loads(r["params"])


def test_significance_second_run_appends_row(env):
    main(["--config", env["cfg"], *SIG])
    main(["--config", env["cfg"], *SIG])
    assert len(read_rows(env["results"] / "significance.csv")) == 2


def test_significance_same_seed_same_numbers(env):
    main(["--config", env["cfg"], *SIG, "--seed", "7"])
    main(["--config", env["cfg"], *SIG, "--seed", "7"])
    a, b = read_rows(env["results"] / "significance.csv")
    for k in ("sharpe", "sharpe_p50", "p_sharpe_above_bh", "sharpe_percentile", "return_percentile"):
        assert a[k] == b[k]


def test_significance_part_all_starts_from_first_candle(env):
    args = list(SIG)
    args[args.index("--part") + 1] = "all"
    assert main(["--config", env["cfg"], *args]) == 0
    r = read_rows(env["results"] / "significance.csv")[0]
    assert r["part"] == "all" and r["range_start"] == "2021-01-01"


def test_significance_validation_uses_validation_symbols(env):
    args = ["significance", "--strategy", "ema_cross", "--validation", "--part", "test",
            "--count", "30", "--random-count", "10"]
    assert main(["--config", env["cfg"], *args]) == 0
    rows = read_rows(env["results"] / "significance.csv")
    assert [r["symbol"] for r in rows] == ["ETH/USDT"]


def test_significance_without_validation_uses_symbols(env):
    assert main(["--config", env["cfg"], "significance", "--strategy", "ema_cross", "--part",
                 "test", "--count", "30", "--random-count", "10"]) == 0
    assert [r["symbol"] for r in read_rows(env["results"] / "significance.csv")] == ["BTC/USDT"]


def test_significance_stress_flags_are_recorded_in_params(env):
    assert main(["--config", env["cfg"], *SIG, "--delay", "1", "--fee-mult", "2"]) == 0
    params = json.loads(read_rows(env["results"] / "significance.csv")[0]["params"])
    assert params["stress"] == {"fee_mult": 2.0, "delay": 1}


def test_significance_unknown_strategy_returns_1(env):
    assert main(["--config", env["cfg"], "significance", "--strategy", "magic", "--no-save"]) == 1
    assert not env["results"].exists()


def test_significance_missing_data_returns_1(env, capsys):
    code = main(["--config", env["cfg"], *SIG[:-8], "--symbol", "SOL/USDT", "--no-save"])
    assert code == 1
    assert "ERROR" in capsys.readouterr().out


def test_significance_block_longer_than_part_still_works_or_fails_cleanly(env):
    # a 365-day block is longer than the 36 candles of the test part: the block is truncated to the part's length
    assert main(["--config", env["cfg"], *SIG, "--block-days", "365", "--no-save"]) == 0
    rows_code = main(["--config", env["cfg"], *SIG, "--block-days", "365"])
    assert rows_code == 0
    assert read_rows(env["results"] / "significance.csv")[0]["block_days"] == "365"


def test_significance_foreign_journal_header_returns_1_and_keeps_file(env):
    env["results"].mkdir(parents=True)
    path = env["results"] / "significance.csv"
    path.write_text("a,b\n1,2\n", encoding="utf-8")
    assert main(["--config", env["cfg"], *SIG]) == 1
    assert path.read_text(encoding="utf-8") == "a,b\n1,2\n"


def test_significance_does_not_touch_real_folders(env):
    real = [PROJECT_ROOT / "data", PROJECT_ROOT / "results", PROJECT_ROOT / "reports"]
    before = [snapshot(p) for p in real]
    main(["--config", env["cfg"], *SIG])
    main(["--config", env["cfg"], "significance", "--validation", "--count", "10",
          "--random-count", "5"])
    assert [snapshot(p) for p in real] == before
