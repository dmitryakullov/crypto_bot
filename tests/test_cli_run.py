"""Tests of the run / status / demo-check commands (bot.__main__), decision #25 (several bots).
No network and no real data/, state/, logs/, .env: everything is replaced and lives in temporary folders."""

import argparse
import csv
import json
import math

import pytest

from bot import __main__ as cli
from bot import broker as broker_module
from bot import config as config_module
from bot import data, runner
from bot.__main__ import _check_mode, main
from bot.config import DEFAULT_CONFIG_PATH, ConfigError

H = 3_600_000
T0 = data.date_to_ms("2021-01-01")
NOW = T0 + 10 * H + H // 2          # 10:30 by the exchange clock: candles 00:00 ... 09:00 are closed
FAKE_KEY, FAKE_SECRET = "FAKEKEYAAA111", "FAKESECRETBBB222"
REAL_ROOT = config_module.PROJECT_ROOT  # remember before the replacement in the sandbox


def real_tree():
    """A list of files in the real data/, state/, logs/, results/, reports/ (must not change)."""
    files = set()
    for name in ("data", "state", "logs", "results", "reports"):
        folder = REAL_ROOT / name
        if folder.exists():
            files.update((str(p), p.stat().st_mtime_ns) for p in folder.rglob("*") if p.is_file())
    return files


class FakePublicExchange:
    """Public API: time, 1h candles (12 of them, the last one is not closed yet), ticker."""

    def __init__(self, price=100.0):
        self.price = price
        self.ohlcv_symbols = []

    def fetch_time(self):
        return NOW

    def fetch_ohlcv(self, symbol, timeframe, since=None, limit=None):
        self.ohlcv_symbols.append(symbol)
        rows = [[T0 + i * H, 1.0, 2.0, 0.5, 1.5, 3.0] for i in range(12)]
        return [r for r in rows if r[0] >= since][:limit]

    def fetch_ticker(self, symbol):
        return {"last": self.price}


class FakeDemoExchange:
    """Demo Trading: balance 10000 USDT (or custom), fee 0.1%, price 100."""

    def __init__(self, fail_balance=None, free=None):
        self.free = dict(free or {"USDT": 10000.0})
        self.fail_balance = fail_balance
        self.buy_orders = []

    def load_markets(self):
        pass

    def fetch_balance(self):
        if self.fail_balance:
            raise self.fail_balance
        return {"free": dict(self.free)}

    def fetch_ticker(self, symbol):
        return {"last": 100.0}

    def market(self, symbol):
        return {"limits": {"cost": {"min": 5}, "amount": {"min": 0.0001}}}

    def cost_to_precision(self, symbol, value):
        return f"{value:.2f}"

    def amount_to_precision(self, symbol, value):
        return f"{math.floor(value * 1e4) / 1e4:.4f}"

    def create_market_buy_order_with_cost(self, symbol, cost):
        self.buy_orders.append((symbol, cost))
        self.free["USDT"] -= cost
        self.free["BTC"] = self.free.get("BTC", 0.0) + cost * 0.999 / 100.0
        return {"id": "demo-1", "average": 100.0}

    def create_market_sell_order(self, symbol, amount):
        raise AssertionError("there must be no sells in these tests")


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """All data, state and log paths, as well as the project root, go to a temporary folder."""
    monkeypatch.setattr(data, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(runner, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(runner, "LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(runner, "PROJECT_ROOT", tmp_path)  # STOP is looked for here, not in the real root
    monkeypatch.setattr(config_module, "PROJECT_ROOT", tmp_path)  # .env is looked for here
    for var in ("BYBIT_DEMO_API_KEY", "BYBIT_DEMO_API_SECRET", "LIVE_TRADING"):
        monkeypatch.setenv(var, "tmp")  # remember the original state for rollback
        monkeypatch.delenv(var)
    return tmp_path


@pytest.fixture
def cfg_path(sandbox):
    with open(DEFAULT_CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["history"] = {"sources": ["bybit"], "start": "2021-01-01", "end": None}
    cfg["backtest"]["data_source"] = "bybit"
    cfg["strategies"] = [{"id": "hold", "name": "always_in", "enabled": True, "params": {}}]
    cfg["runtime"]["bots"] = [{"name": "alpha", "capital_usdt": 1000, "pairs": [
        {"strategy": "hold", "symbol": "BTC/USDT", "timeframe": "1h"}]}]
    path = sandbox / "cfg.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    return path


def edit_config(path, fn):
    cfg = json.loads(path.read_text(encoding="utf-8"))
    fn(cfg)
    path.write_text(json.dumps(cfg), encoding="utf-8")


def add_bot(cfg, name, capital=500, symbol="BTC/USDT", **extra):
    cfg["runtime"]["bots"].append({"name": name, "capital_usdt": capital, "pairs": [
        {"strategy": "hold", "symbol": symbol, "timeframe": "1h"}], **extra})


@pytest.fixture
def public_exchange(monkeypatch):
    ex = FakePublicExchange()
    monkeypatch.setattr(data, "create_exchange", lambda exchange_id: ex)
    return ex


@pytest.fixture
def trap(monkeypatch):
    """A trap: if the bot tried to create a broker or an exchange, the test fails."""
    created = []

    def boom(name):
        def _(*a, **k):
            created.append(name)
            raise AssertionError(f"{name} must not be called")
        return _

    monkeypatch.setattr(cli, "_make_trading", boom("_make_trading"))
    monkeypatch.setattr(broker_module, "PaperBroker", boom("PaperBroker"))
    monkeypatch.setattr(broker_module, "BybitDemoBroker", boom("BybitDemoBroker"))
    monkeypatch.setattr(broker_module, "create_demo_exchange", boom("create_demo_exchange"))
    monkeypatch.setattr(data, "create_exchange", boom("create_exchange"))
    return created


def read_rows(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def account(sandbox):
    return json.loads((sandbox / "state" / "paper" / "account.json").read_text(encoding="utf-8"))


def ledger_of(sandbox, name, mode="paper"):
    return json.loads((sandbox / "state" / mode / name / "ledger.json").read_text(encoding="utf-8"))


def run_paper(cfg_path, *extra):
    return main(["--config", str(cfg_path), "run", "--mode", "paper", "--once", *extra])


# ---------------------------------------------------------------- live is forbidden

def test_run_live_flag_returns_one_and_creates_no_broker(cfg_path, trap, capsys):
    assert main(["--config", str(cfg_path), "run", "--live", "--once"]) == 1
    assert "live" in capsys.readouterr().out.lower()
    assert trap == []


def test_live_flag_is_refused_even_if_live_trading_set_in_env(cfg_path, trap, monkeypatch, capsys):
    monkeypatch.setenv("LIVE_TRADING", "yes")
    assert main(["--config", str(cfg_path), "run", "--live"]) == 1
    assert trap == []


def test_live_flag_with_demo_mode_is_refused(cfg_path, trap):
    assert main(["--config", str(cfg_path), "run", "--mode", "demo", "--live"]) == 1
    assert trap == []


def test_live_flag_with_bot_flag_is_refused(cfg_path, trap):
    assert main(["--config", str(cfg_path), "run", "--bot", "alpha", "--live", "--once"]) == 1
    assert trap == []


def test_mode_live_is_not_accepted_and_creates_no_broker(cfg_path, trap):
    try:
        code = main(["--config", str(cfg_path), "run", "--mode", "live"])
    except SystemExit as e:  # argparse rejects the value before the start - also safe
        code = e.code
    assert code not in (0, None)
    assert trap == []


def test_config_with_live_mode_is_rejected_before_anything_starts(cfg_path, trap, capsys):
    edit_config(cfg_path, lambda c: c["runtime"].update(mode="live"))
    assert main(["--config", str(cfg_path), "run", "--once"]) == 1
    assert trap == []
    assert "Config error" in capsys.readouterr().out


def test_status_live_flag_refused_without_broker(cfg_path, trap):
    assert main(["--config", str(cfg_path), "status", "--live"]) == 1
    assert trap == []


def test_status_live_flag_refused_even_with_bot_flag(cfg_path, trap):
    assert main(["--config", str(cfg_path), "status", "--live", "--bot", "alpha"]) == 1
    assert trap == []


def test_check_mode_unit():
    cfg = {"runtime": {"mode": "paper"}}
    ns = lambda **kw: argparse.Namespace(**{"mode": None, "live": False, **kw})  # noqa: E731
    assert _check_mode(cfg, ns()) == "paper"
    assert _check_mode(cfg, ns(mode="demo")) == "demo"
    assert _check_mode({"runtime": {"mode": "demo"}}, ns()) == "demo"
    assert _check_mode(cfg, ns(live=True)) is None
    assert _check_mode(cfg, ns(mode="live")) is None
    assert _check_mode({"runtime": {"mode": "live"}}, ns()) is None


# ---------------------------------------------------------------- bots: run --mode paper

def test_run_paper_once_buys_and_writes_ledger_state_and_logs(cfg_path, public_exchange, sandbox, capsys):
    before = real_tree()
    assert run_paper(cfg_path) == 0
    out = capsys.readouterr().out
    assert "Bot alpha: equity" in out

    acc = account(sandbox)
    assert acc["USDT"] == pytest.approx(500.0)        # 1000 * max_position_pct 0.5
    assert acc["BTC"] == pytest.approx(499.5 / (100.0 * 1.0005))
    led = ledger_of(sandbox, "alpha")
    assert led["cash"] == pytest.approx(500.0) and led["initial_capital"] == 1000
    assert led["positions"]["BTC"] == pytest.approx(499.5 / (100.0 * 1.0005))
    logs = sandbox / "logs" / "paper" / "alpha"
    assert (logs / "trades.csv").exists() and (logs / "equity.csv").exists()
    assert (logs / "events.log").exists()
    assert (sandbox / "state" / "paper" / "alpha" / "runner_state.json").exists()
    (row,) = read_rows(logs / "trades.csv")
    assert row["side"] == "buy" and row["bot"] == "alpha" and row["signal_candle"] == "2021-01-01 09:00"
    # the data was downloaded into a temporary folder; the 10:00 candle (not closed by the exchange clock) is not included
    cached = (sandbox / "data" / "bybit" / "1h" / "BTC-USDT.csv").read_text(encoding="utf-8")
    assert len(cached.strip().splitlines()) == 1 + 10
    assert real_tree() == before  # the real data/, state/, logs/ are untouched


def test_run_paper_once_twice_does_not_trade_twice(cfg_path, public_exchange, sandbox, capsys):
    assert run_paper(cfg_path) == 0
    account_path = sandbox / "state" / "paper" / "account.json"
    before = account_path.read_text(encoding="utf-8")
    capsys.readouterr()
    assert run_paper(cfg_path) == 0
    assert "already processed" in capsys.readouterr().out
    assert account_path.read_text(encoding="utf-8") == before
    assert len(read_rows(sandbox / "logs" / "paper" / "alpha" / "trades.csv")) == 1


def test_default_mode_is_paper_from_config(cfg_path, public_exchange, sandbox):
    assert main(["--config", str(cfg_path), "run", "--once"]) == 0
    assert (sandbox / "state" / "paper" / "account.json").exists()
    assert not (sandbox / "state" / "demo").exists()


def test_paper_account_is_created_with_sum_of_all_bot_capitals(cfg_path, public_exchange, sandbox):
    # alpha 1000 + beta 500 (disabled, but its cash is also in the common account)
    edit_config(cfg_path, lambda c: add_bot(c, "beta", 500, enabled=False))
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    broker, _ = cli._make_trading(cfg, "paper")
    assert broker.balances() == {"USDT": 1500.0}
    assert run_paper(cfg_path) == 0
    assert account(sandbox)["USDT"] == pytest.approx(1500.0 - 500.0)  # alpha spent 500


def test_two_bots_on_same_coin_have_separate_ledgers_and_reconcile_is_clean(
        cfg_path, public_exchange, sandbox, capsys):
    edit_config(cfg_path, lambda c: add_bot(c, "beta", 500))
    assert run_paper(cfg_path) == 0
    out = capsys.readouterr().out
    assert "Bot alpha" in out and "Bot beta" in out
    a, b = ledger_of(sandbox, "alpha"), ledger_of(sandbox, "beta")
    assert a["cash"] == pytest.approx(500.0) and b["cash"] == pytest.approx(250.0)  # 1000*0.5, 500*0.5
    assert a["positions"]["BTC"] == pytest.approx(499.5 / 100.05)
    assert b["positions"]["BTC"] == pytest.approx(249.75 / 100.05)
    assert account(sandbox)["BTC"] == pytest.approx(a["positions"]["BTC"] + b["positions"]["BTC"])
    assert main(["--config", str(cfg_path), "status", "--mode", "paper"]) == 0
    assert "all consistent" in capsys.readouterr().out


def test_run_without_bot_flag_skips_disabled_bots(cfg_path, public_exchange, sandbox):
    edit_config(cfg_path, lambda c: add_bot(c, "beta", 500, enabled=False))
    assert run_paper(cfg_path) == 0
    assert (sandbox / "state" / "paper" / "alpha" / "ledger.json").exists()
    assert not (sandbox / "state" / "paper" / "beta").exists()
    assert not (sandbox / "logs" / "paper" / "beta").exists()


def test_run_bot_flag_runs_only_that_bot(cfg_path, public_exchange, sandbox, capsys):
    edit_config(cfg_path, lambda c: add_bot(c, "beta", 500))
    assert run_paper(cfg_path, "--bot", "beta") == 0
    assert (sandbox / "state" / "paper" / "beta" / "ledger.json").exists()
    assert not (sandbox / "state" / "paper" / "alpha").exists()
    out = capsys.readouterr().out
    assert "Bot beta" in out and "Bot alpha" not in out


def test_run_bot_flag_runs_disabled_bot_when_named(cfg_path, public_exchange, sandbox):
    edit_config(cfg_path, lambda c: add_bot(c, "beta", 500, enabled=False))
    assert run_paper(cfg_path, "--bot", "beta") == 0
    assert (sandbox / "state" / "paper" / "beta" / "ledger.json").exists()


def test_run_unknown_bot_returns_one_and_creates_no_exchange(cfg_path, sandbox, monkeypatch, capsys):
    made = []
    monkeypatch.setattr(data, "create_exchange", lambda i: made.append(i))
    assert run_paper(cfg_path, "--bot", "ghost") == 1
    assert "ghost" in capsys.readouterr().out
    assert made == []
    assert not (sandbox / "state" / "paper").exists()


def test_run_with_all_bots_disabled_returns_one(cfg_path, sandbox, monkeypatch, capsys):
    edit_config(cfg_path, lambda c: c["runtime"]["bots"][0].update(enabled=False))
    made = []
    monkeypatch.setattr(data, "create_exchange", lambda i: made.append(i))
    assert run_paper(cfg_path) == 1
    assert "ERROR" in capsys.readouterr().out
    assert made == []


def test_run_once_with_root_stop_file_does_nothing(cfg_path, public_exchange, sandbox, capsys):
    (sandbox / "STOP").write_text("", encoding="utf-8")
    assert run_paper(cfg_path) == 0
    assert not (sandbox / "state" / "paper" / "account.json").exists()
    assert not (sandbox / "state" / "paper" / "alpha").exists()
    assert not (sandbox / "logs" / "paper" / "alpha" / "trades.csv").exists()
    assert "equity" not in capsys.readouterr().out


def test_run_once_with_bot_stop_file_pauses_only_that_bot(cfg_path, public_exchange, sandbox):
    edit_config(cfg_path, lambda c: add_bot(c, "beta", 500))
    (sandbox / "STOP.alpha").write_text("", encoding="utf-8")
    assert run_paper(cfg_path) == 0
    assert not (sandbox / "logs" / "paper" / "alpha" / "trades.csv").exists()
    assert (sandbox / "logs" / "paper" / "beta" / "trades.csv").exists()


def test_run_once_returns_one_when_pair_has_error(cfg_path, public_exchange, sandbox, capsys):
    # a strategy with wrong parameters: a signal error -> code 1, no trades
    def break_strategy(c):
        c["strategies"] = [{"id": "hold", "name": "ema_cross", "enabled": True,
                            "params": {"fast": 9, "slow": 3}}]
    edit_config(cfg_path, break_strategy)
    assert run_paper(cfg_path) == 1
    assert not (sandbox / "logs" / "paper" / "alpha" / "trades.csv").exists()


def test_run_with_unknown_strategy_returns_one_with_message(cfg_path, monkeypatch, capsys):
    edit_config(cfg_path, lambda c: c["runtime"]["bots"][0]["pairs"][0].update(strategy="nope"))
    made = []
    monkeypatch.setattr(data, "create_exchange", lambda i: made.append(i))
    assert run_paper(cfg_path) == 1
    out = capsys.readouterr().out
    assert "ERROR" in out and "nope" in out
    assert made == []  # the exchange is not created before the bots are checked


def test_run_with_unknown_symbol_returns_one(cfg_path, monkeypatch, capsys):
    edit_config(cfg_path, lambda c: c["runtime"]["bots"][0]["pairs"][0].update(symbol="DOGE/USDT"))
    made = []
    monkeypatch.setattr(data, "create_exchange", lambda i: made.append(i))
    assert run_paper(cfg_path) == 1
    assert made == []


def test_old_config_without_bots_is_rejected(cfg_path, sandbox, capsys):
    edit_config(cfg_path, lambda c: c["runtime"].pop("bots"))
    assert run_paper(cfg_path) == 1
    assert "Config error" in capsys.readouterr().out


def test_make_trading_paper_builds_paper_broker_and_market(cfg_path, public_exchange, sandbox):
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    broker, market = cli._make_trading(cfg, "paper")
    assert broker.name == "paper"
    assert broker.balances() == {"USDT": 1000.0}
    assert market.price("BTC/USDT") == 100.0


def test_make_trading_unknown_mode_raises_value_error(cfg_path, public_exchange):
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    with pytest.raises(ValueError):
        cli._make_trading(cfg, "live")


def test_make_trading_validates_bots_before_creating_exchange(cfg_path, monkeypatch):
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg["runtime"]["bots"][0]["pairs"][0]["strategy"] = "nope"
    made = []
    monkeypatch.setattr(data, "create_exchange", lambda i: made.append(i))
    with pytest.raises(ConfigError):
        cli._make_trading(cfg, "paper")
    assert made == []


# ---------------------------------------------------------------- status

def test_status_paper_prints_each_bot_before_and_after_run(cfg_path, public_exchange, sandbox, capsys):
    assert main(["--config", str(cfg_path), "status", "--mode", "paper"]) == 0
    out = capsys.readouterr().out
    assert "Bot alpha: equity 1000.00 USDT" in out
    assert "not started yet" in out
    assert "own cash: 1000.00" in out
    assert "Reconciliation with the exchange: all consistent" in out
    assert not (sandbox / "state" / "paper" / "account.json").exists()  # status writes nothing
    assert not (sandbox / "state" / "paper" / "alpha").exists()

    run_paper(cfg_path)
    capsys.readouterr()
    assert main(["--config", str(cfg_path), "status", "--mode", "paper"]) == 0
    out = capsys.readouterr().out
    assert "equity 999.25 USDT" in out        # 500 + 499.5/100.05*100
    assert "own cash: 500.00" in out
    assert "own coins: BTC" in out
    assert "trades in total: 1" in out
    assert "BTC/USDT buy" in out
    assert "Reconciliation with the exchange: all consistent" in out


def test_status_shows_all_bots_and_marks_disabled(cfg_path, public_exchange, sandbox, capsys):
    edit_config(cfg_path, lambda c: add_bot(c, "beta", 500, enabled=False))
    assert main(["--config", str(cfg_path), "status", "--mode", "paper"]) == 0
    out = capsys.readouterr().out
    assert "Bot alpha" in out and "Bot beta [disabled]" in out


def test_status_bot_flag_limits_output_and_unknown_bot_is_error(cfg_path, public_exchange, sandbox, capsys):
    edit_config(cfg_path, lambda c: add_bot(c, "beta", 500))
    assert main(["--config", str(cfg_path), "status", "--mode", "paper", "--bot", "beta"]) == 0
    out = capsys.readouterr().out
    assert "Bot beta" in out and "Bot alpha" not in out
    assert main(["--config", str(cfg_path), "status", "--mode", "paper", "--bot", "ghost"]) == 1


def test_status_reconcile_warns_when_ledgers_exceed_account(cfg_path, public_exchange, sandbox, capsys):
    ledger_dir = sandbox / "state" / "paper" / "alpha"
    ledger_dir.mkdir(parents=True)
    (ledger_dir / "ledger.json").write_text(json.dumps(
        {"cash": 5000.0, "initial_capital": 1000.0, "positions": {}, "created": ""}), encoding="utf-8")
    assert main(["--config", str(cfg_path), "status", "--mode", "paper"]) == 0
    out = capsys.readouterr().out
    assert "Reconciliation with the exchange" in out and "all consistent" not in out
    assert "USDT" in out.split("Reconciliation with the exchange")[1]


def test_status_ignores_foreign_coins_on_account(cfg_path, public_exchange, sandbox, capsys):
    (sandbox / "state" / "paper").mkdir(parents=True)
    (sandbox / "state" / "paper" / "account.json").write_text(
        json.dumps({"USDT": 1000.0, "BTC": 1.0}), encoding="utf-8")
    assert main(["--config", str(cfg_path), "status", "--mode", "paper"]) == 0
    out = capsys.readouterr().out
    assert "own coins: none" in out and "all consistent" in out
    assert "equity 1000.00 USDT" in out        # someone else's BTC is not part of the bot's equity


# ---------------------------------------------------------------- demo-check and demo mode

def test_demo_check_without_keys_returns_one_with_clear_message(sandbox, cfg_path, trap, capsys):
    assert main(["--config", str(cfg_path), "demo-check"]) == 1
    out = capsys.readouterr().out
    assert "ERROR" in out and "BYBIT_DEMO_API_KEY" in out
    assert trap == []  # the exchange was not created


def test_demo_check_with_empty_keys_in_env_file_returns_one(sandbox, cfg_path, trap, capsys):
    (sandbox / ".env").write_text("BYBIT_DEMO_API_KEY=\nBYBIT_DEMO_API_SECRET=\n", encoding="utf-8")
    assert main(["--config", str(cfg_path), "demo-check"]) == 1
    assert trap == []


def test_demo_check_success_shows_balance_and_hides_keys(sandbox, cfg_path, monkeypatch, capsys):
    monkeypatch.setattr(broker_module, "load_demo_keys", lambda *a, **k: (FAKE_KEY, FAKE_SECRET))
    seen = []
    ex = FakeDemoExchange()
    monkeypatch.setattr(broker_module, "create_demo_exchange",
                        lambda key, secret: seen.append((key, secret)) or ex)
    assert main(["--config", str(cfg_path), "demo-check"]) == 0
    captured = capsys.readouterr()
    assert "USDT 10000" in captured.out
    assert FAKE_KEY not in captured.out + captured.err
    assert FAKE_SECRET not in captured.out + captured.err
    assert seen == [(FAKE_KEY, FAKE_SECRET)]
    assert ex.buy_orders == []  # only reading the balance, no orders


def test_demo_check_exchange_failure_returns_one_without_keys_in_output(sandbox, cfg_path,
                                                                        monkeypatch, capsys):
    monkeypatch.setattr(broker_module, "load_demo_keys", lambda *a, **k: (FAKE_KEY, FAKE_SECRET))
    ex = FakeDemoExchange(fail_balance=PermissionError("invalid api key"))
    monkeypatch.setattr(broker_module, "create_demo_exchange", lambda key, secret: ex)
    assert main(["--config", str(cfg_path), "demo-check"]) == 1
    captured = capsys.readouterr()
    assert "ERROR" in captured.out
    assert FAKE_KEY not in captured.out + captured.err
    assert FAKE_SECRET not in captured.out + captured.err


def test_run_demo_without_keys_returns_one(sandbox, cfg_path, public_exchange, capsys):
    assert main(["--config", str(cfg_path), "run", "--mode", "demo", "--once"]) == 1
    assert "ERROR" in capsys.readouterr().out
    assert not (sandbox / "logs" / "demo").exists()


def test_status_demo_without_keys_returns_one(sandbox, cfg_path, public_exchange, capsys):
    assert main(["--config", str(cfg_path), "status", "--mode", "demo"]) == 1
    assert "ERROR" in capsys.readouterr().out


def test_run_demo_once_buys_with_bot_capital_ignoring_foreign_coins_and_leaks_no_keys(
        sandbox, cfg_path, public_exchange, monkeypatch, capsys):
    monkeypatch.setattr(broker_module, "load_demo_keys", lambda *a, **k: (FAKE_KEY, FAKE_SECRET))
    # the demo account has 10000 USDT and a starting 1 BTC that is in no ledger
    ex = FakeDemoExchange(free={"USDT": 10000.0, "BTC": 1.0})
    monkeypatch.setattr(broker_module, "create_demo_exchange", lambda key, secret: ex)
    assert main(["--config", str(cfg_path), "run", "--mode", "demo", "--once"]) == 0
    # buy from the bot's equity (1000 * 0.5), not from the account; someone else's BTC does not count as a position
    assert ex.buy_orders == [("BTC/USDT", pytest.approx(500.0))]
    (row,) = read_rows(sandbox / "logs" / "demo" / "alpha" / "trades.csv")
    assert row["mode"] == "demo" and row["side"] == "buy" and row["bot"] == "alpha"
    assert float(row["cost"]) == pytest.approx(500.0)
    led = ledger_of(sandbox, "alpha", "demo")
    assert led["positions"]["BTC"] == pytest.approx(500 * 0.999 / 100.0)  # only what was bought, without someone else's 1 BTC
    assert led["cash"] == pytest.approx(500.0)
    assert not (sandbox / "state" / "paper").exists()
    # a second run without a new candle does not repeat the order
    assert main(["--config", str(cfg_path), "run", "--mode", "demo", "--once"]) == 0
    assert len(ex.buy_orders) == 1
    # reconciliation is consistent despite the foreign coin
    capsys.readouterr()
    assert main(["--config", str(cfg_path), "status", "--mode", "demo"]) == 0
    status_out = capsys.readouterr()
    assert "Reconciliation with the exchange: all consistent" in status_out.out
    # the keys did not get into the output or the files
    assert FAKE_KEY not in status_out.out + status_out.err
    assert FAKE_SECRET not in status_out.out + status_out.err
    for path in sandbox.rglob("*"):
        if path.is_file() and path.name != "cfg.json":
            text = path.read_text(encoding="utf-8", errors="ignore")
            assert FAKE_KEY not in text and FAKE_SECRET not in text, path


def test_run_demo_refuses_non_bybit_exchange(sandbox, cfg_path, public_exchange, monkeypatch, capsys):
    edit_config(cfg_path, lambda c: c["exchange"].update(id="binance"))
    monkeypatch.setattr(broker_module, "load_demo_keys", lambda *a, **k: (FAKE_KEY, FAKE_SECRET))
    assert main(["--config", str(cfg_path), "run", "--mode", "demo", "--once"]) == 1
