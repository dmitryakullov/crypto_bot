"""Tests of the real-time bots (bot/runner.py), decision #25: each bot has its own ledger.
The exchange is fake everywhere, files only in temporary folders.

Numbers are computed by hand: fee 0.1%, slippage 0.05% (as in default.json):
a buy for 500 USDT at price 100 -> price 100.05, coins (500 - 0.5) / 100.05."""

import copy
import csv
import json
import types

import numpy as np
import pandas as pd
import pytest

from bot import runner
from bot.broker import BrokerError, PaperBroker
from bot.config import DEFAULT_CONFIG_PATH
from bot.data import date_to_ms
from bot.ledger import Ledger
from bot.runner import EQUITY_FIELDS, TRADE_FIELDS, MarketData, ledger_path, load_state, run_loop, run_once, save_state

H = 3_600_000
NOW = "2021-03-10 12:00"
BUY_AMOUNT = 499.5 / 100.05   # coins for 500 USDT at price 100

# ema_cross(fast=2, slow=3) signals were checked by hand on these series
UP = [100, 100, 100, 100, 110, 120]               # the last signal is 1
UP_LAST_ONLY = [100, 100, 100, 100, 100, 100, 150]  # signal 1 only on the last candle
DOWN_LAST_ONLY = [100, 100, 100, 100, 110, 120, 40]  # signal 1 on the second-to-last, 0 on the last
FLAT_DOWN = [100, 100, 100, 100, 100, 90]          # the last signal is 0


def ms(text):
    return int(pd.Timestamp(text, tz="UTC").value // 10**6)


def make_df(closes, start="2021-01-01", freq="4h"):
    """Candles in the bot.data.load_candles format (UTC index)."""
    index = pd.date_range(start, periods=len(closes), freq=freq, tz="UTC", name="time")
    close = np.asarray(closes, dtype=float)
    return pd.DataFrame({"timestamp": (index.asi8 // 10**6), "open": close, "high": close,
                         "low": close, "close": close, "volume": 1.0}, index=index)


class FakeMarket:
    def __init__(self, candles, prices, now_ms, daily=None):
        self.candle_map = candles      # {(symbol, tf): DataFrame or Exception}
        self.prices = prices
        self.now = now_ms
        self.daily_map = daily or {}
        self.resets = 0
        self.price_calls = 0
        self.daily_calls = []

    def reset(self):
        self.resets += 1

    def now_ms(self):
        return self.now

    def candles(self, symbol, timeframe):
        value = self.candle_map[(symbol, timeframe)]
        if isinstance(value, Exception):
            raise value
        return value

    def daily(self, symbol):
        self.daily_calls.append(symbol)
        return self.daily_map[symbol]

    def price(self, symbol):
        self.price_calls += 1
        return self.prices[symbol]


class FlakyBroker:
    """A wrapper over PaperBroker: can refuse orders and counts the calls.

    fail_*        - raise an error BEFORE execution (the order did not go through);
    lose_reply_*  - the order IS EXECUTED, but then an error is raised (the reply is lost);
    on_order      - a hook called before the order (to look at the files)."""

    name = "paper"

    def __init__(self, inner):
        self.inner = inner
        self.fail_buy = self.fail_sell = False
        self.lose_reply_buy = self.lose_reply_sell = False
        self.buy_calls = self.sell_calls = 0
        self.on_order = None

    def balances(self):
        return self.inner.balances()

    def min_cost(self, symbol):
        return self.inner.min_cost(symbol)

    def buy(self, symbol, amount):
        self.buy_calls += 1
        if self.on_order:
            self.on_order("buy")
        if self.fail_buy:
            raise BrokerError("the exchange refused")
        fill = self.inner.buy(symbol, amount)
        if self.lose_reply_buy:
            raise BrokerError("timeout: reply lost")
        return fill

    def sell(self, symbol, amount):
        self.sell_calls += 1
        if self.on_order:
            self.on_order("sell")
        if self.fail_sell:
            raise BrokerError("the exchange refused")
        fill = self.inner.sell(symbol, amount)
        if self.lose_reply_sell:
            raise BrokerError("timeout: reply lost")
        return fill


STRATS = [
    {"id": "hold", "name": "always_in", "enabled": True, "params": {}},
    {"id": "ema", "name": "ema_cross", "enabled": True, "params": {"fast": 2, "slow": 3}},
    {"id": "bad", "name": "ema_cross", "enabled": True, "params": {"fast": 5, "slow": 3}},
]


def pair(strategy="hold", symbol="BTC/USDT", tf="4h"):
    return {"strategy": strategy, "symbol": symbol, "timeframe": tf}


def bot(name="alpha", pairs=None, capital=1000.0, **extra):
    return {"name": name, "capital_usdt": capital, "pairs": pairs or [pair()], **extra}


class Env:
    def __init__(self, tmp_path, bots, candles, prices, *, usdt, now, risk, daily=None):
        with open(DEFAULT_CONFIG_PATH, encoding="utf-8") as f:
            self.config = json.load(f)
        self.config["strategies"] = copy.deepcopy(STRATS)
        self.config["runtime"]["bots"] = bots
        self.config["risk"].update(risk)
        self.state_dir, self.log_dir = tmp_path / "state", tmp_path / "logs"
        self.market = FakeMarket(candles, prices, ms(now), daily)
        bt = self.config["backtest"]
        self.paper = PaperBroker(self.state_dir / "paper" / "account.json", self.market.price,
                                 initial_usdt=usdt, fee_rate=bt["fee_rate"],
                                 slippage_rate=bt["slippage_rate"], min_cost=5.0)
        self.broker = FlakyBroker(self.paper)
        self.lines = []

    @property
    def bots(self):
        return self.config["runtime"]["bots"]

    def run(self, bots=None, mode="paper"):
        """One step (run_once). Returns the full result."""
        return run_once(self.config, mode=mode, broker=self.broker, market=self.market,
                        bots=self.bots if bots is None else bots, state_dir=self.state_dir,
                        log_dir=self.log_dir, echo=self.lines.append)

    def step(self, name="alpha", mode="paper"):
        """A step of one bot; returns its summary."""
        bots = [b for b in self.bots if b["name"] == name]
        return self.run(bots, mode)["bots"][name]

    def set_account(self, balances):
        self.paper.path.parent.mkdir(parents=True, exist_ok=True)
        self.paper.path.write_text(json.dumps(balances), encoding="utf-8")

    def set_ledger(self, name, cash, mode="paper", **positions):
        cap = next(b["capital_usdt"] for b in self.bots if b["name"] == name)
        Ledger(cash=cash, initial_capital=cap, positions=positions).save(
            ledger_path(mode, name, self.state_dir))

    def ledger(self, name="alpha", mode="paper"):
        cap = next(b["capital_usdt"] for b in self.bots if b["name"] == name)
        return Ledger.load(ledger_path(mode, name, self.state_dir), cap)

    def state(self, name="alpha", mode="paper"):
        return load_state(mode, name, self.state_dir)

    def set_candles(self, closes, symbol="BTC/USDT", tf="4h", **kw):
        self.market.candle_map[(symbol, tf)] = make_df(closes, freq=tf, **kw)


@pytest.fixture
def make_env(tmp_path):
    def factory(bots=None, closes=None, prices=None, *, usdt=None, now=NOW, risk=None, daily=None):
        bots = bots or [bot()]
        closes = closes or {}
        candles = {(p["symbol"], p["timeframe"]): make_df(closes.get(p["symbol"], UP),
                                                          freq=p["timeframe"])
                   for b in bots for p in b["pairs"]}
        prices = prices or {"BTC/USDT": 100.0, "ETH/USDT": 50.0}
        if usdt is None:
            usdt = sum(b["capital_usdt"] for b in bots)  # as the CLI does for paper
        return Env(tmp_path, bots, candles, prices, usdt=usdt, now=now, risk=risk or {},
                   daily=daily)
    return factory


# ---------------------------------------------------------------- ledger and position size

def test_new_bot_gets_ledger_with_its_capital_and_buys_half(make_env):
    env = make_env()
    summary = env.step()
    assert summary["errors"] == []
    (trade,) = summary["trades"]
    assert trade["side"] == "buy" and float(trade["cost"]) == pytest.approx(500.0)  # 1000 * 0.5
    led = env.ledger()
    assert led.initial_capital == 1000.0
    assert led.cash == pytest.approx(500.0)
    assert led.position("BTC") == pytest.approx(BUY_AMOUNT)
    # one account: the bot and the exchange have the same thing (nobody else is there)
    bal = env.paper.balances()
    assert bal["USDT"] == pytest.approx(500.0) and bal["BTC"] == pytest.approx(BUY_AMOUNT)


def test_ledger_is_written_to_disk_under_mode_and_bot_name(make_env):
    env = make_env(bots=[bot("alpha"), bot("beta")])
    env.step("alpha")
    assert (env.state_dir / "paper" / "alpha" / "ledger.json").exists()
    assert not (env.state_dir / "paper" / "beta").exists()
    data = json.loads((env.state_dir / "paper" / "alpha" / "ledger.json").read_text(encoding="utf-8"))
    assert data["cash"] == pytest.approx(500.0) and data["positions"]["BTC"] == pytest.approx(BUY_AMOUNT)


def test_bot_max_position_pct_overrides_risk(make_env):
    env = make_env(bots=[bot(max_position_pct=0.2)])
    env.step()
    assert env.ledger().cash == pytest.approx(800.0)


def test_risk_max_position_pct_is_used_when_bot_has_none(make_env):
    env = make_env(risk={"max_position_pct": 0.2})
    env.step()
    assert env.ledger().cash == pytest.approx(800.0)


def test_position_size_is_percent_of_bot_capital_not_of_account(make_env):
    # the account has 100000 USDT, but the bot's capital is 1000: a buy of 500, not 50000
    env = make_env(usdt=100_000.0)
    (trade,) = env.step()["trades"]
    assert float(trade["cost"]) == pytest.approx(500.0)


def test_two_pairs_of_one_bot_each_use_half_of_start_equity(make_env):
    env = make_env(bots=[bot(pairs=[pair(symbol="BTC/USDT"), pair(symbol="ETH/USDT")])])
    summary = env.step()
    assert [t["symbol"] for t in summary["trades"]] == ["BTC/USDT", "ETH/USDT"]
    assert [float(t["cost"]) for t in summary["trades"]] == pytest.approx([500.0, 500.0])
    assert env.ledger().cash == pytest.approx(0.0, abs=1e-6)


def test_buy_is_capped_by_own_cash(make_env):
    # the bot has 300 free and ETH worth 700 (14 * 50): capital 1000, half is 500, but its own cash is only 300
    env = make_env(bots=[bot(pairs=[pair(symbol="BTC/USDT"), pair(symbol="ETH/USDT")])])
    env.set_account({"USDT": 5000.0, "ETH": 14.0})
    env.set_ledger("alpha", cash=300.0, ETH=14.0)
    summary = env.step()
    (trade,) = summary["trades"]
    assert trade["symbol"] == "BTC/USDT" and float(trade["cost"]) == pytest.approx(300.0)
    assert env.ledger().cash == pytest.approx(0.0, abs=1e-9)


def test_buy_is_capped_by_real_free_usdt_and_reconcile_warns(make_env):
    # the ledger says 1000, the account really has 200: we buy for 200, no more
    env = make_env(bots=[bot(max_position_pct=1.0)])
    env.set_account({"USDT": 200.0})
    env.set_ledger("alpha", cash=1000.0)
    result = env.run()
    (trade,) = result["bots"]["alpha"]["trades"]
    assert float(trade["cost"]) == pytest.approx(200.0)
    assert any("USDT" in w for w in result["warnings"])
    assert env.paper.balances()["USDT"] >= -1e-9


def test_buy_skipped_when_budget_below_min_cost(make_env):
    env = make_env(bots=[bot(capital=3.0)])
    summary = env.step()
    assert summary["trades"] == [] and summary["errors"] == []
    assert env.broker.buy_calls == 0
    assert env.paper.balances() == {"USDT": 3.0}


def test_ledger_cash_never_goes_negative_when_spending_everything(make_env):
    env = make_env(bots=[bot(max_position_pct=1.0)])
    env.step()
    assert env.ledger().cash >= -1e-9


# ---------------------------------------------------------------- signal and own position

def test_signal_zero_sells_own_coin_of_that_pair_only(make_env):
    env = make_env(bots=[bot(pairs=[pair("ema", "BTC/USDT"), pair("hold", "ETH/USDT")])],
                   closes={"BTC/USDT": FLAT_DOWN})
    env.set_account({"USDT": 800.0, "BTC": 2.0, "ETH": 1.0})
    env.set_ledger("alpha", cash=800.0, BTC=2.0, ETH=1.0)
    summary = env.step()
    sells = [t for t in summary["trades"] if t["side"] == "sell"]
    assert len(sells) == 1 and sells[0]["symbol"] == "BTC/USDT"
    net = 2 * 100 * 0.9995 * 0.999
    led = env.ledger()
    assert led.position("BTC") == 0.0 and led.position("ETH") == pytest.approx(1.0)
    assert led.cash == pytest.approx(800.0 + net)
    assert env.paper.balances()["USDT"] == pytest.approx(800.0 + net)


def test_signal_one_with_own_position_means_no_trade(make_env):
    env = make_env()
    env.set_account({"USDT": 500.0, "BTC": 5.0})
    env.set_ledger("alpha", cash=500.0, BTC=5.0)
    summary = env.step()
    assert summary["trades"] == [] and summary["errors"] == []
    assert env.broker.buy_calls == 0 and env.broker.sell_calls == 0


def test_signal_zero_without_own_position_means_no_trade(make_env):
    env = make_env(bots=[bot(pairs=[pair("ema")])], closes={"BTC/USDT": FLAT_DOWN})
    assert env.step()["trades"] == []
    assert env.broker.sell_calls == 0 and env.broker.buy_calls == 0


def test_foreign_coins_are_not_sold_on_signal_zero(make_env):
    # the account has 1 BTC that is in no ledger (the demo's starting coins): the bot does not touch it
    env = make_env(bots=[bot(pairs=[pair("ema")])], closes={"BTC/USDT": FLAT_DOWN})
    env.set_account({"USDT": 1000.0, "BTC": 1.0})
    summary = env.step()
    assert summary["trades"] == [] and summary["errors"] == []
    assert env.broker.sell_calls == 0
    assert env.paper.balances()["BTC"] == pytest.approx(1.0)


def test_foreign_coins_do_not_count_as_own_position_on_signal_one(make_env):
    env = make_env()
    env.set_account({"USDT": 1000.0, "BTC": 1.0})
    (trade,) = env.step()["trades"]
    assert trade["side"] == "buy" and float(trade["cost"]) == pytest.approx(500.0)
    assert env.ledger().position("BTC") == pytest.approx(BUY_AMOUNT)       # only what was bought
    assert env.paper.balances()["BTC"] == pytest.approx(1.0 + BUY_AMOUNT)  # someone else's 1 BTC stayed


def test_sell_takes_only_own_amount_when_account_has_more(make_env):
    env = make_env(bots=[bot(pairs=[pair("ema")])], closes={"BTC/USDT": FLAT_DOWN})
    env.set_account({"USDT": 0.0, "BTC": 3.0})   # 1 BTC is someone else's
    env.set_ledger("alpha", cash=0.0, BTC=2.0)
    summary = env.step()
    (trade,) = summary["trades"]
    assert float(trade["amount"]) == pytest.approx(2.0)
    assert env.paper.balances()["BTC"] == pytest.approx(1.0)
    assert env.ledger().position("BTC") == 0.0


def test_sell_is_limited_by_real_balance_and_warns(make_env):
    env = make_env(bots=[bot(pairs=[pair("ema")])], closes={"BTC/USDT": FLAT_DOWN})
    env.set_account({"USDT": 0.0, "BTC": 1.5})   # the ledger says 2, really 1.5
    env.set_ledger("alpha", cash=0.0, BTC=2.0)
    summary = env.step()
    (trade,) = summary["trades"]
    assert float(trade["amount"]) == pytest.approx(1.5)
    assert env.paper.balances()["BTC"] == pytest.approx(0.0, abs=1e-9)
    # changed: the missing 0.5 BTC is written off (before, it hung in the ledger, and with zero coins
    # on the account the bot got stuck with an error on every candle)
    assert env.ledger().position("BTC") == pytest.approx(0.0)
    assert any("WARNING" in line for line in env.lines)
    assert "remainder written off" in trade["reason"]


def test_own_position_but_no_coins_on_account_is_written_off_without_error(make_env):
    # the ledger says 2 BTC, the account has 0 (sold manually): the bot does not get stuck with an error
    env = make_env(bots=[bot(pairs=[pair("ema")])], closes={"BTC/USDT": FLAT_DOWN})
    env.set_account({"USDT": 0.0, "BTC": 0.0})
    env.set_ledger("alpha", cash=0.0, BTC=2.0)
    summary = env.step()
    assert summary["trades"] == [] and summary["errors"] == []
    assert env.broker.sell_calls == 0
    assert env.ledger().position("BTC") == 0.0
    assert any("written off" in line for line in env.lines)


def test_dust_below_min_cost_counts_as_no_position_for_sell(make_env):
    # 0.04 BTC * 100 = 4 USDT < min_cost 5: there is no position, nothing to sell, and there must be no error
    env = make_env(bots=[bot(pairs=[pair("ema")])], closes={"BTC/USDT": FLAT_DOWN})
    env.set_account({"USDT": 1000.0, "BTC": 0.04})
    env.set_ledger("alpha", cash=1000.0, BTC=0.04)
    summary = env.step()
    assert summary["trades"] == [] and summary["errors"] == []
    assert env.broker.sell_calls == 0


def test_dust_below_min_cost_counts_as_no_position_for_buy(make_env):
    env = make_env()
    env.set_account({"USDT": 1000.0, "BTC": 0.04})
    env.set_ledger("alpha", cash=1000.0, BTC=0.04)  # the bot's capital is 1004
    (trade,) = env.step()["trades"]
    assert trade["side"] == "buy"
    assert float(trade["cost"]) == pytest.approx(502.0)  # 1004 * 0.5


def test_own_position_exactly_at_min_cost_counts_as_position(make_env):
    env = make_env()
    env.set_account({"USDT": 1000.0, "BTC": 0.05})
    env.set_ledger("alpha", cash=1000.0, BTC=0.05)  # 0.05 * 100 = 5.0 = min_cost
    assert env.step()["trades"] == []


def test_signal_uses_last_candle_going_up_only_on_last(make_env):
    env = make_env(bots=[bot(pairs=[pair("ema")])], closes={"BTC/USDT": UP_LAST_ONLY})
    (trade,) = env.step()["trades"]
    assert trade["side"] == "buy"
    assert trade["signal_candle"] == "2021-01-02 00:00"  # the open of the 7th 4h candle


def test_signal_uses_last_candle_going_down_only_on_last(make_env):
    env = make_env(bots=[bot(pairs=[pair("ema")])], closes={"BTC/USDT": DOWN_LAST_ONLY})
    env.set_account({"USDT": 500.0, "BTC": 5.0})
    env.set_ledger("alpha", cash=500.0, BTC=5.0)
    (trade,) = env.step()["trades"]
    assert trade["side"] == "sell"


# ---------------------------------------------------------------- two bots on one coin

def test_two_bots_same_coin_each_trade_only_own_coins(make_env):
    bots = [bot("alpha", [pair("hold")]), bot("beta", [pair("ema")])]
    env = make_env(bots=bots)           # the account has 2000 = the sum of the capitals
    result = env.run()
    assert [len(result["bots"][n]["trades"]) for n in ("alpha", "beta")] == [1, 1]
    for name in ("alpha", "beta"):
        led = env.ledger(name)
        assert led.cash == pytest.approx(500.0) and led.position("BTC") == pytest.approx(BUY_AMOUNT)
    assert env.paper.balances()["BTC"] == pytest.approx(2 * BUY_AMOUNT)

    # a new candle: beta has signal 0 (sells its own), alpha still has 1 (holds)
    env.set_candles(UP + [40])
    result = env.run()
    assert result["warnings"] == []     # reconciliation is consistent
    assert [t["side"] for t in result["bots"]["beta"]["trades"]] == ["sell"]
    assert result["bots"]["alpha"]["trades"] == []
    net = BUY_AMOUNT * 100 * 0.9995 * 0.999
    assert env.ledger("beta").position("BTC") == 0.0
    assert env.ledger("beta").cash == pytest.approx(500.0 + net)
    assert env.ledger("alpha").position("BTC") == pytest.approx(BUY_AMOUNT)  # alpha's coins are intact
    assert env.paper.balances()["BTC"] == pytest.approx(BUY_AMOUNT)
    assert env.paper.balances()["USDT"] == pytest.approx(1000.0 + net)
    # and further everything is consistent
    assert env.run()["warnings"] == []


def test_bot_does_not_sell_coins_bought_by_other_bot_on_same_symbol(make_env):
    # beta signal 0, no own coins; alpha has 2 BTC on the account -> beta sells nothing
    bots = [bot("alpha", [pair("hold")]), bot("beta", [pair("ema")])]
    env = make_env(bots=bots, closes={"BTC/USDT": FLAT_DOWN})
    env.set_account({"USDT": 1800.0, "BTC": 2.0})
    env.set_ledger("alpha", cash=1000.0, BTC=2.0)
    result = env.run(bots=[bots[1]])
    assert result["bots"]["beta"]["trades"] == []
    assert env.broker.sell_calls == 0
    assert env.ledger("alpha").position("BTC") == 2.0


def test_each_bot_has_own_daily_state_and_candle_marks(make_env):
    bots = [bot("alpha"), bot("beta")]
    env = make_env(bots=bots)
    env.step("alpha")
    assert "hold|BTC/USDT|4h" in env.state("alpha")["pairs"]
    assert env.state("beta")["pairs"] == {}       # beta has not seen the candle yet
    assert len(env.step("beta")["trades"]) == 1   # and buys independently of alpha


# ---------------------------------------------------------------- idempotence

def test_repeated_step_without_new_candle_does_nothing(make_env):
    env = make_env()
    assert len(env.step()["trades"]) == 1
    ledger_bytes = ledger_path("paper", "alpha", env.state_dir).read_bytes()
    account = env.paper.path.read_text(encoding="utf-8")
    second = env.step()
    assert second["trades"] == [] and second["errors"] == [] and len(second["skipped"]) == 1
    assert env.broker.buy_calls == 1
    assert ledger_path("paper", "alpha", env.state_dir).read_bytes() == ledger_bytes
    assert env.paper.path.read_text(encoding="utf-8") == account


def test_repeated_step_after_no_trade_candle_is_also_skipped(make_env):
    env = make_env(bots=[bot(pairs=[pair("ema")])], closes={"BTC/USDT": FLAT_DOWN})
    env.step()
    assert len(env.step()["skipped"]) == 1


def test_new_candle_is_processed_again(make_env):
    env = make_env(bots=[bot(pairs=[pair("ema")])])
    assert env.step()["trades"][0]["side"] == "buy"
    env.set_candles(UP + [40])
    second = env.step()
    assert second["skipped"] == []
    assert [t["side"] for t in second["trades"]] == ["sell"]
    assert env.ledger().position("BTC") == 0.0


def test_new_candle_with_same_signal_marks_processed_without_trade(make_env):
    env = make_env()
    env.step()
    env.set_candles(UP + [130])
    second = env.step()
    assert second["skipped"] == [] and second["trades"] == []
    assert env.state()["pairs"]["hold|BTC/USDT|4h"]["last_candle"] == "2021-01-02 00:00"
    assert len(env.step()["skipped"]) == 1


def test_idempotency_survives_restart_via_state_file(make_env):
    env = make_env()
    env.step()
    again = env.step()  # the same state on disk: as after a process restart
    assert again["trades"] == [] and len(again["skipped"]) == 1


def test_each_step_resets_market_once_regardless_of_bot_count(make_env):
    env = make_env(bots=[bot("alpha"), bot("beta")])
    env.run()
    env.run()
    assert env.market.resets == 2


# ---------------------------------------------------------------- STOP

def test_stop_file_prevents_everything(make_env):
    env = make_env(bots=[bot("alpha"), bot("beta")])
    env.state_dir.mkdir(parents=True)
    (env.state_dir / "STOP").write_text("", encoding="utf-8")
    result = env.run()
    assert result["stopped"] is True and result["bots"] == {}
    assert env.broker.buy_calls == 0 and env.broker.sell_calls == 0
    assert env.market.price_calls == 0
    assert not env.paper.path.exists()
    assert not (env.state_dir / "paper" / "alpha").exists()
    assert not (env.log_dir / "paper" / "alpha").exists()


def test_stop_file_leaves_existing_files_byte_identical(make_env):
    env = make_env()
    env.step()
    files = [env.state_dir / "paper" / "alpha" / "runner_state.json",
             ledger_path("paper", "alpha", env.state_dir), env.paper.path]
    before = [p.read_bytes() for p in files]
    env.set_candles(DOWN_LAST_ONLY)
    (env.state_dir / "STOP").write_text("", encoding="utf-8")
    assert env.run()["stopped"] is True
    assert [p.read_bytes() for p in files] == before


def test_stop_file_stops_even_when_sell_is_due(make_env):
    env = make_env(bots=[bot(pairs=[pair("ema")])], closes={"BTC/USDT": FLAT_DOWN})
    env.set_account({"USDT": 0.0, "BTC": 5.0})
    env.set_ledger("alpha", cash=0.0, BTC=5.0)
    (env.state_dir).mkdir(parents=True, exist_ok=True)
    (env.state_dir / "STOP").write_text("", encoding="utf-8")
    assert env.run()["bots"] == {}
    assert env.paper.balances()["BTC"] == 5.0


def test_removing_stop_file_resumes_trading(make_env):
    env = make_env()
    env.state_dir.mkdir(parents=True)
    stop = env.state_dir / "STOP"
    stop.write_text("", encoding="utf-8")
    env.run()
    stop.unlink()
    assert len(env.run()["bots"]["alpha"]["trades"]) == 1


def test_stop_file_name_comes_from_config(make_env):
    env = make_env(risk={"stop_file": "HALT"})
    env.state_dir.mkdir(parents=True)
    (env.state_dir / "STOP").write_text("", encoding="utf-8")  # someone else's name must not interfere
    assert env.run()["stopped"] is False
    (env.state_dir / "HALT").write_text("", encoding="utf-8")
    assert env.run()["stopped"] is True


def test_bot_stop_file_pauses_only_that_bot(make_env):
    env = make_env(bots=[bot("alpha"), bot("beta")])
    env.state_dir.mkdir(parents=True)
    (env.state_dir / "STOP.alpha").write_text("", encoding="utf-8")
    result = env.run()
    assert result["stopped"] is False
    assert result["bots"]["alpha"]["stopped"] is True and result["bots"]["alpha"]["trades"] == []
    assert len(result["bots"]["beta"]["trades"]) == 1
    assert not (env.state_dir / "paper" / "alpha" / "runner_state.json").exists()
    assert env.broker.buy_calls == 1


def test_bot_stop_file_does_not_block_sell_for_others_and_removal_resumes(make_env):
    env = make_env(bots=[bot("alpha"), bot("beta")])
    env.state_dir.mkdir(parents=True)
    stop = env.state_dir / "STOP.alpha"
    stop.write_text("", encoding="utf-8")
    env.run()
    stop.unlink()
    result = env.run()
    assert len(result["bots"]["alpha"]["trades"]) == 1
    assert result["bots"]["alpha"]["stopped"] is False


def test_bot_stop_file_uses_stop_file_name_from_config(make_env):
    env = make_env(bots=[bot("alpha")], risk={"stop_file": "HALT"})
    env.state_dir.mkdir(parents=True)
    (env.state_dir / "STOP.alpha").write_text("", encoding="utf-8")  # the wrong name
    assert env.run()["bots"]["alpha"]["stopped"] is False
    (env.state_dir / "HALT.alpha").write_text("", encoding="utf-8")
    assert env.run()["bots"]["alpha"]["stopped"] is True


# ---------------------------------------------------------------- daily loss limit (relative to the bot's capital)

def preload_state(env, name="alpha", **kwargs):
    state = {"pairs": {}, "day": "2021-03-10", "day_start_equity": 1000.0,
             "buys_blocked_day": None, **kwargs}
    save_state(state, "paper", name, env.state_dir)


def test_daily_loss_limit_blocks_buys_for_the_rest_of_the_day(make_env):
    env = make_env(usdt=5000.0)
    preload_state(env)
    env.set_ledger("alpha", cash=900.0)  # -10% from the start of the day, the limit is 5%
    summary = env.step()
    assert summary["trades"] == [] and summary["errors"] == []
    assert env.broker.buy_calls == 0
    assert env.state()["buys_blocked_day"] == "2021-03-10"
    assert any("limit" in line.lower() for line in env.lines)


def test_daily_loss_exactly_at_limit_blocks_buys(make_env):
    env = make_env(usdt=5000.0)
    preload_state(env)
    env.set_ledger("alpha", cash=950.0)  # exactly -5%: the condition is ">="
    assert env.step()["trades"] == [] and env.broker.buy_calls == 0


def test_daily_loss_just_below_limit_allows_buys(make_env):
    env = make_env(usdt=5000.0)
    preload_state(env)
    env.set_ledger("alpha", cash=951.0)  # -4.9%
    (trade,) = env.step()["trades"]
    assert trade["side"] == "buy"
    assert env.state()["buys_blocked_day"] is None


def test_daily_loss_is_measured_on_bot_capital_not_account(make_env):
    # the account has a huge balance and it did not change, but the bot has a 10% loss -> buys are forbidden
    env = make_env(usdt=1_000_000.0)
    preload_state(env)
    env.set_ledger("alpha", cash=900.0)
    assert env.step()["trades"] == []


def test_other_bots_loss_does_not_block_this_bot(make_env):
    env = make_env(bots=[bot("alpha"), bot("beta")], usdt=5000.0)
    preload_state(env, "alpha")
    preload_state(env, "beta")
    env.set_ledger("alpha", cash=900.0)   # alpha has a 10% loss
    result = env.run()
    assert result["bots"]["alpha"]["trades"] == []
    assert [t["side"] for t in result["bots"]["beta"]["trades"]] == ["buy"]


def test_sells_are_allowed_when_daily_limit_hit(make_env):
    env = make_env(bots=[bot(pairs=[pair("ema")])], closes={"BTC/USDT": FLAT_DOWN})
    preload_state(env)
    env.set_account({"USDT": 0.0, "BTC": 9.0})
    env.set_ledger("alpha", cash=0.0, BTC=9.0)  # 9 * 100 = 900: -10%
    (trade,) = env.step()["trades"]
    assert trade["side"] == "sell"
    assert env.state()["buys_blocked_day"] == "2021-03-10"


def test_block_persists_within_day_even_if_equity_recovers(make_env):
    env = make_env(usdt=5000.0)
    preload_state(env)
    env.set_ledger("alpha", cash=900.0)
    env.step()
    env.set_ledger("alpha", cash=1000.0)  # the capital came back, but the day is still the same
    env.set_candles(UP + [130])
    summary = env.step()
    assert summary["trades"] == [] and env.broker.buy_calls == 0


def test_next_utc_day_resets_day_start_and_unblocks_buys(make_env):
    env = make_env(now="2021-03-11 00:30", usdt=5000.0)
    preload_state(env, day="2021-03-10", buys_blocked_day="2021-03-10")
    env.set_ledger("alpha", cash=900.0)
    (trade,) = env.step()["trades"]
    assert trade["side"] == "buy"
    state = env.state()
    assert state["day"] == "2021-03-11"
    assert state["day_start_equity"] == pytest.approx(900.0)  # a new day - a new reference point
    assert float(trade["cost"]) == pytest.approx(450.0)


def test_first_step_of_day_sets_day_start_equity_to_bot_capital(make_env):
    env = make_env(usdt=5000.0)
    env.step()
    state = env.state()
    assert state["day"] == "2021-03-10"
    assert state["day_start_equity"] == pytest.approx(1000.0)  # the bot's capital before the trades
    assert state["buys_blocked_day"] is None


def test_day_boundary_uses_exchange_clock_in_utc(make_env):
    env = make_env(now="2021-03-10 23:59")
    env.step()
    assert env.state()["day"] == "2021-03-10"
    env.market.now = ms("2021-03-11 00:00")
    env.set_candles(UP + [130])
    env.step()
    assert env.state()["day"] == "2021-03-11"


# ---------------------------------------------------------------- protection against a double trade (pending)

def test_pending_is_written_before_order_is_sent(make_env):
    env = make_env()
    seen = []

    def peek(side):
        seen.append(env.state()["pending"])

    env.broker.on_order = peek
    env.step()
    (pending,) = seen
    assert pending is not None and pending["side"] == "buy"
    assert env.state()["pending"] is None      # removed after a successful trade


def test_lost_reply_on_buy_is_recovered_and_not_bought_twice(make_env):
    # the order went through on the exchange, but the bot got an error
    env = make_env()
    env.broker.lose_reply_buy = True
    first = env.step()
    assert len(first["errors"]) == 1 and first["trades"] == []
    assert "hold|BTC/USDT|4h" not in env.state()["pairs"]      # the candle is not marked
    assert env.state()["pending"] is not None
    assert env.ledger().position("BTC") == 0.0                 # the ledger does not know yet
    assert env.paper.balances()["BTC"] == pytest.approx(BUY_AMOUNT)

    env.broker.lose_reply_buy = False
    second = env.step()
    assert second["errors"] == []
    assert env.broker.buy_calls == 1                            # no repeated buy
    assert second["trades"] == []
    led = env.ledger()
    assert led.position("BTC") == pytest.approx(BUY_AMOUNT)
    assert led.cash == pytest.approx(500.0)
    assert env.paper.balances()["USDT"] == pytest.approx(500.0)
    assert env.state()["pending"] is None
    assert "hold|BTC/USDT|4h" in env.state()["pairs"]
    assert any("restored" in line for line in env.lines)


def test_lost_reply_on_sell_is_recovered_and_not_sold_twice(make_env):
    env = make_env(bots=[bot(pairs=[pair("ema")])], closes={"BTC/USDT": FLAT_DOWN})
    env.set_account({"USDT": 0.0, "BTC": 5.0})
    env.set_ledger("alpha", cash=0.0, BTC=5.0)
    env.broker.lose_reply_sell = True
    first = env.step()
    assert len(first["errors"]) == 1
    env.broker.lose_reply_sell = False
    second = env.step()
    assert second["errors"] == []
    assert env.broker.sell_calls == 1
    net = 5 * 100 * 0.9995 * 0.999
    led = env.ledger()
    assert led.position("BTC") == 0.0
    assert led.cash == pytest.approx(net)


def test_failed_order_without_execution_is_cleared_and_retried(make_env):
    env = make_env()
    env.broker.fail_buy = True
    summary = env.step()
    assert len(summary["errors"]) == 1 and "hold|BTC/USDT|4h" in summary["errors"][0]
    assert summary["trades"] == []
    assert "hold|BTC/USDT|4h" not in env.state()["pairs"]
    assert env.paper.balances() == {"USDT": 1000.0}
    assert env.ledger().cash == pytest.approx(1000.0)
    env.broker.fail_buy = False
    retry = env.step()
    assert retry["skipped"] == [] and len(retry["trades"]) == 1   # "was not executed" -> acts on the signal
    assert env.broker.buy_calls == 2
    assert env.state()["pending"] is None
    assert any("was not executed" in line for line in env.lines)


def test_recovery_ignores_balance_changes_made_by_other_bots(make_env):
    # alpha: the order went through, the reply is lost. Between steps beta bought 2 BTC for 200 - that is not alpha's trade
    bots = [bot("alpha"), bot("beta")]
    env = make_env(bots=bots, usdt=2000.0)
    env.set_ledger("beta", cash=1000.0)
    env.broker.lose_reply_buy = True
    env.run(bots=[bots[0]])
    after_alpha = env.paper.balances()
    env.set_account({"USDT": after_alpha["USDT"] - 200.0, "BTC": after_alpha["BTC"] + 2.0})
    env.set_ledger("beta", cash=800.0, BTC=2.0)
    env.broker.lose_reply_buy = False
    env.run(bots=[bots[0]])
    led = env.ledger("alpha")
    assert led.position("BTC") == pytest.approx(BUY_AMOUNT)    # without beta's two coins
    assert led.cash == pytest.approx(500.0)                     # without beta's 200 USDT
    assert env.broker.buy_calls == 1


def test_other_bots_purchase_is_not_mistaken_for_executed_order(make_env):
    # alpha's order did NOT go through, and beta bought 2 BTC in the meantime: alpha must not record them as its own
    bots = [bot("alpha"), bot("beta")]
    env = make_env(bots=bots, usdt=2000.0)
    env.set_ledger("beta", cash=1000.0)
    env.broker.fail_buy = True
    env.run(bots=[bots[0]])
    before = env.paper.balances()
    env.set_account({"USDT": before["USDT"] - 200.0, "BTC": 2.0})
    env.set_ledger("beta", cash=800.0, BTC=2.0)
    env.broker.fail_buy = False
    result = env.run(bots=[bots[0]])
    assert env.broker.buy_calls == 2                 # alpha acts on the signal
    (trade,) = result["bots"]["alpha"]["trades"]
    assert env.ledger("alpha").position("BTC") == pytest.approx(float(trade["amount"]), rel=1e-6)
    assert env.ledger("alpha").position("BTC") == pytest.approx(BUY_AMOUNT)


# ---------------------------------------------------------------- errors

def test_broker_error_on_sell_is_reported_and_retried(make_env):
    env = make_env(bots=[bot(pairs=[pair("ema")])], closes={"BTC/USDT": FLAT_DOWN})
    env.set_account({"USDT": 0.0, "BTC": 5.0})
    env.set_ledger("alpha", cash=0.0, BTC=5.0)
    env.broker.fail_sell = True
    summary = env.step()
    assert len(summary["errors"]) == 1 and summary["trades"] == []
    assert env.paper.balances()["BTC"] == 5.0
    assert env.ledger().position("BTC") == 5.0
    env.broker.fail_sell = False
    assert [t["side"] for t in env.step()["trades"]] == ["sell"]


def test_order_error_stops_this_step_so_pending_is_not_overwritten(make_env):
    """Review #25: the BTC order went through, but the reply is lost. If the bot had bought ETH in the same step,
    the BTC mark would have been overwritten and the BTC buy would have vanished from the ledger -> a repeated buy.
    Now after an order error the bot ends the step; on the next step BTC is restored."""
    env = make_env(bots=[bot(pairs=[pair(symbol="BTC/USDT"), pair(symbol="ETH/USDT")])])
    real_buy = env.broker.buy

    def lose_btc_reply(symbol, amount):
        fill = real_buy(symbol, amount)
        if symbol == "BTC/USDT":
            raise BrokerError("timeout: reply lost")
        return fill

    env.broker.buy = lose_btc_reply
    summary = env.step()
    assert len(summary["errors"]) == 1
    assert summary["trades"] == []                       # ETH was not touched in this step
    assert env.state()["pending"]["base"] == "BTC"       # the BTC mark is intact
    env.broker.buy = real_buy
    summary = env.step()
    assert env.ledger().position("BTC") == pytest.approx(BUY_AMOUNT)   # BTC is restored
    assert [t["symbol"] for t in summary["trades"]] == ["ETH/USDT"]    # BTC was not bought again
    assert env.paper.balances()["BTC"] == pytest.approx(BUY_AMOUNT)


def test_crash_after_ledger_save_does_not_apply_trade_twice(make_env, monkeypatch):
    """Review #25: trades.csv was not written (for example, it is open in Excel) after the ledger
    was saved. The next step must not apply the same trade a second time."""
    env = make_env()
    real_trade = runner.Journal.trade

    def broken(self, row):
        raise PermissionError("trades.csv is open in another program")

    monkeypatch.setattr(runner.Journal, "trade", broken)
    env.step()
    after_first = env.ledger()
    assert after_first.position("BTC") == pytest.approx(BUY_AMOUNT)
    assert env.state()["pending"] is None
    monkeypatch.setattr(runner.Journal, "trade", real_trade)
    env.set_candles(UP + [130])                          # a new candle, signal 1, the position exists
    env.step()
    assert env.ledger().position("BTC") == pytest.approx(BUY_AMOUNT)
    assert env.ledger().cash == pytest.approx(after_first.cash)


def test_stale_pending_after_applied_trade_is_cleared_without_reapplying(make_env):
    """The mark remained, but the ledger had already changed after it (the process crashed between
    saving the ledger and removing the mark): the mark is removed, the trade is not duplicated."""
    env = make_env()
    env.step()                                            # bought
    led = env.ledger()
    state = env.state()
    # simulate "a mark left over from the time before the trade"
    state["pending"] = {"pair": "hold|BTC/USDT|4h", "side": "buy", "base": "BTC", "quote": "USDT",
                        "real_base": 0.0, "real_quote": 1000.0, "others_base": 0.0,
                        "others_cash": 0.0, "ledger_snapshot": {"cash": 1000.0, "position": 0.0},
                        "time": "x"}
    save_state(state, "paper", "alpha", env.state_dir)
    env.step()
    assert env.ledger().position("BTC") == pytest.approx(led.position("BTC"))
    assert env.ledger().cash == pytest.approx(led.cash)
    assert env.state()["pending"] is None
    assert any("already recorded" in line for line in env.lines)


def test_second_process_of_same_bot_skips_step_while_locked(make_env):
    env = make_env()
    lock = runner._acquire_lock("paper", "alpha", env.state_dir)
    assert lock is not None
    result = env.run()
    assert result["bots"]["alpha"].get("busy") is True
    assert env.broker.buy_calls == 0
    runner._release_lock(lock)
    env.run()
    assert env.broker.buy_calls == 1
    assert not (runner.bot_state_dir("paper", "alpha", env.state_dir) / ".lock").exists()


def test_stale_lock_from_crashed_process_is_taken_over(make_env):
    import os
    import time as _time
    env = make_env()
    path = runner.bot_state_dir("paper", "alpha", env.state_dir) / ".lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("pid=1", encoding="utf-8")
    old = _time.time() - runner.LOCK_STALE_SECONDS - 10
    os.utime(path, (old, old))
    env.run()
    assert env.broker.buy_calls == 1


def test_signal_error_goes_to_errors_and_other_pairs_are_processed(make_env):
    env = make_env(bots=[bot(pairs=[pair("bad", "BTC/USDT"), pair("hold", "ETH/USDT")])])
    summary = env.step()
    assert len(summary["errors"]) == 1 and "bad|BTC/USDT|4h" in summary["errors"][0]
    assert [t["symbol"] for t in summary["trades"]] == ["ETH/USDT"]
    assert "bad|BTC/USDT|4h" not in env.state()["pairs"]


def test_missing_candle_file_goes_to_errors_and_other_pair_continues(make_env):
    env = make_env(bots=[bot(pairs=[pair(symbol="BTC/USDT"), pair(symbol="ETH/USDT")])])
    env.market.candle_map[("BTC/USDT", "4h")] = FileNotFoundError("no BTC data")
    summary = env.step()
    assert len(summary["errors"]) == 1
    assert [t["symbol"] for t in summary["trades"]] == ["ETH/USDT"]


def test_single_candle_is_an_error_not_a_trade(make_env):
    env = make_env()
    env.set_candles([100])
    summary = env.step()
    assert len(summary["errors"]) == 1 and summary["trades"] == []


def test_empty_candles_are_an_error_not_a_crash(make_env):
    env = make_env()
    env.market.candle_map[("BTC/USDT", "4h")] = make_df([100, 100]).iloc[:0]
    summary = env.step()
    assert len(summary["errors"]) == 1 and summary["trades"] == []


def test_state_and_equity_are_saved_even_if_all_pairs_fail(make_env):
    env = make_env(bots=[bot(pairs=[pair("bad")])])
    summary = env.step()
    assert summary["errors"]
    assert summary["equity"] == pytest.approx(1000.0)
    assert (env.log_dir / "paper" / "alpha" / "equity.csv").exists()


def test_exception_in_one_bot_does_not_stop_other_bots(make_env):
    # the first bot has no ETH price -> an exception outside the pair handling; the second bot works
    bots = [bot("alpha", [pair(symbol="ETH/USDT")]), bot("beta", [pair(symbol="BTC/USDT")])]
    env = make_env(bots=bots, prices={"BTC/USDT": 100.0})
    result = env.run()
    assert result["bots"]["alpha"]["errors"] and result["bots"]["alpha"]["trades"] == []
    assert [t["side"] for t in result["bots"]["beta"]["trades"]] == ["buy"]


def test_run_once_runs_only_the_bots_passed(make_env):
    bots = [bot("alpha"), bot("beta")]
    env = make_env(bots=bots)
    result = env.run(bots=[bots[1]])
    assert list(result["bots"]) == ["beta"]
    assert not (env.state_dir / "paper" / "alpha").exists()


# ---------------------------------------------------------------- reconciliation

def test_reconcile_warning_goes_to_result_and_account_log(make_env):
    env = make_env()
    env.set_account({"USDT": 1000.0, "BTC": 1.0})
    env.set_ledger("alpha", cash=500.0, BTC=5.0)   # the ledger says 5 BTC, the account has 1
    result = env.run()
    assert any("BTC" in w for w in result["warnings"])
    text = (env.log_dir / "paper" / "account.log").read_text(encoding="utf-8")
    assert "BTC" in text and "[paper]" in text


def test_reconcile_includes_ledgers_of_bots_not_being_run(make_env):
    bots = [bot("alpha"), bot("beta")]
    env = make_env(bots=bots, usdt=2000.0)
    env.set_ledger("beta", cash=5000.0)             # beta has more cash than the account
    result = env.run(bots=[bots[0]])
    assert any("USDT" in w for w in result["warnings"])


def test_reconcile_clean_when_everything_fits(make_env):
    env = make_env(bots=[bot("alpha"), bot("beta")])
    assert env.run()["warnings"] == []
    assert env.run()["warnings"] == []
    assert not (env.log_dir / "paper" / "account.log").exists()


# ---------------------------------------------------------------- logs

def read_csv(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_trade_journal_has_all_columns_and_correct_values(make_env):
    env = make_env()
    env.step()
    path = env.log_dir / "paper" / "alpha" / "trades.csv"
    assert path.read_text(encoding="utf-8").splitlines()[0].split(",") == TRADE_FIELDS
    (row,) = read_csv(path)
    assert row["mode"] == "paper" and row["bot"] == "alpha" and row["side"] == "buy"
    assert row["pair"] == "hold|BTC/USDT|4h"
    assert row["strategy"] == "hold" and row["symbol"] == "BTC/USDT"
    assert float(row["cost"]) == pytest.approx(500.0)
    assert float(row["fee"]) == pytest.approx(0.5)
    assert float(row["price"]) == pytest.approx(100.05)
    assert float(row["amount"]) == pytest.approx(BUY_AMOUNT, rel=1e-6)
    assert float(row["base_delta"]) == pytest.approx(BUY_AMOUNT, rel=1e-6)
    assert float(row["quote_delta"]) == pytest.approx(-500.0)
    assert float(row["bot_cash_after"]) == pytest.approx(500.0)
    assert row["signal_candle"] == "2021-01-01 20:00"
    assert row["order_id"] and row["reason"]


def test_trade_journal_appends_rows_with_single_header(make_env):
    env = make_env(bots=[bot(pairs=[pair("ema")])])
    env.step()
    env.set_candles(UP + [40])
    env.step()
    path = env.log_dir / "paper" / "alpha" / "trades.csv"
    rows = read_csv(path)
    assert [r["side"] for r in rows] == ["buy", "sell"]
    assert path.read_text(encoding="utf-8").count("order_id") == 1
    assert float(rows[1]["base_delta"]) == pytest.approx(-BUY_AMOUNT, rel=1e-6)


def test_trade_journal_with_old_header_is_set_aside_not_overwritten(make_env):
    env = make_env()
    path = env.log_dir / "paper" / "alpha" / "trades.csv"
    path.parent.mkdir(parents=True)
    path.write_text("time,old_format\n1,2\n", encoding="utf-8")
    env.step()
    assert read_csv(path)[0]["bot"] == "alpha"
    old = list(path.parent.glob("trades.*.old.csv"))
    assert len(old) == 1 and "old_format" in old[0].read_text(encoding="utf-8")


def test_equity_journal_written_each_step_with_bot_and_account_equity(make_env):
    env = make_env(usdt=3000.0)       # the account has more than the bot
    env.step()
    env.step()
    path = env.log_dir / "paper" / "alpha" / "equity.csv"
    assert path.read_text(encoding="utf-8").splitlines()[0].split(",") == EQUITY_FIELDS
    rows = read_csv(path)
    assert len(rows) == 2
    # the bot: 500 + coins at price 100; the account: 2500 USDT + the same coins
    coin_value = BUY_AMOUNT * 100
    assert float(rows[0]["equity_usdt"]) == pytest.approx(500 + coin_value, abs=1e-3)
    assert float(rows[0]["cash_usdt"]) == pytest.approx(500.0)
    assert float(rows[0]["account_equity_usdt"]) == pytest.approx(2500 + coin_value, abs=1e-3)
    assert json.loads(rows[0]["positions"])["BTC"] == pytest.approx(BUY_AMOUNT, abs=1e-7)


def test_events_log_and_echo_mention_bot_trade_and_mode(make_env):
    env = make_env()
    env.step()
    text = (env.log_dir / "paper" / "alpha" / "events.log").read_text(encoding="utf-8")
    assert "[paper/alpha]" in text and "BUY" in text
    assert env.lines and all("[paper" in line for line in env.lines)


def test_journals_and_state_are_separated_by_mode_and_bot(make_env):
    env = make_env(bots=[bot("alpha"), bot("beta")])
    env.step("alpha", mode="demo")
    assert (env.log_dir / "demo" / "alpha" / "trades.csv").exists()
    assert (env.state_dir / "demo" / "alpha" / "runner_state.json").exists()
    assert not (env.log_dir / "paper").exists()
    assert not (env.state_dir / "paper" / "alpha").exists()
    assert not (env.log_dir / "demo" / "beta").exists()
    assert read_csv(env.log_dir / "demo" / "alpha" / "trades.csv")[0]["mode"] == "demo"


def test_state_file_is_valid_json_and_has_no_tmp_leftovers(make_env):
    env = make_env()
    env.step()
    folder = env.state_dir / "paper" / "alpha"
    data = json.loads((folder / "runner_state.json").read_text(encoding="utf-8"))
    assert data["pairs"]["hold|BTC/USDT|4h"] == {"last_candle": "2021-01-01 20:00", "last_signal": 1}
    assert not list(folder.glob("*.tmp"))


def test_summary_equity_matches_ledger(make_env):
    env = make_env()
    summary = env.step()
    led = env.ledger()
    assert summary["equity"] == pytest.approx(led.cash + led.position("BTC") * 100.0)
    assert summary["cash"] == pytest.approx(led.cash)
    assert summary["positions"]["BTC"] == pytest.approx(BUY_AMOUNT)


# ---------------------------------------------------------------- filter

def daily_df(closes):
    return make_df(closes, start="2021-01-01", freq="1D")


def test_filter_uses_market_daily_and_blocks_buy_in_bear_regime(make_env):
    env = make_env(daily={"BTC/USDT": daily_df(list(range(10, 0, -1)))})  # the daily BTC falls
    env.config["strategies"][0]["filter"] = {
        "name": "ma_regime", "params": {"period": 3, "reference_symbol": "BTC/USDT"}}
    env.market.candle_map[("BTC/USDT", "4h")] = make_df(UP, start="2021-01-12")
    summary = env.step()
    assert env.market.daily_calls == ["BTC/USDT"]
    assert summary["trades"] == [] and summary["errors"] == []


def test_filter_allows_buy_in_bull_regime_and_sells_when_it_turns_off(make_env):
    env = make_env(daily={"BTC/USDT": daily_df(list(range(1, 11)))})  # the daily BTC rises
    env.config["strategies"][0]["filter"] = {
        "name": "ma_regime", "params": {"period": 3, "reference_symbol": "BTC/USDT"}}
    env.market.candle_map[("BTC/USDT", "4h")] = make_df(UP, start="2021-01-12")
    assert [t["side"] for t in env.step()["trades"]] == ["buy"]
    env.market.daily_map["BTC/USDT"] = daily_df(list(range(1, 10)) + [1])
    env.market.candle_map[("BTC/USDT", "4h")] = make_df(UP + [130], start="2021-01-12")
    assert [t["side"] for t in env.step()["trades"]] == ["sell"]


# ---------------------------------------------------------------- MarketData

class FakeTimeExchange:
    """An exchange with a clock and 1h candles from 2021-01-01 00:00 (6 of them)."""

    def __init__(self, now_ms, count=6):
        self.now = now_ms
        self.count = count
        self.time_calls = 0
        self.ohlcv_calls = 0

    def fetch_time(self):
        self.time_calls += 1
        return self.now

    def fetch_ohlcv(self, symbol, timeframe, since=None, limit=None):
        self.ohlcv_calls += 1
        t0 = date_to_ms("2021-01-01")
        rows = [[t0 + i * H, 1.0, 2.0, 0.5, 1.5, 3.0] for i in range(self.count)]
        return [r for r in rows if r[0] >= since][:limit]

    def fetch_ticker(self, symbol):
        return {"last": 123.5}


def test_market_now_ms_is_cached_until_reset(tmp_path):
    ex = FakeTimeExchange(ms("2021-01-01 03:30"))
    market = MarketData(ex, "bybit", "2021-01-01", data_dir=tmp_path)
    assert market.now_ms() == market.now_ms() == ms("2021-01-01 03:30")
    assert ex.time_calls == 1
    ex.now = ms("2021-01-01 04:30")
    assert market.now_ms() == ms("2021-01-01 03:30")  # still the cache
    market.reset()
    assert market.now_ms() == ms("2021-01-01 04:30")
    assert ex.time_calls == 2


def test_market_candles_drop_candle_not_closed_by_exchange_clock(tmp_path):
    # by the exchange clock it is 03:30: the 03:00 candle is not closed yet (it closes at 04:00)
    ex = FakeTimeExchange(ms("2021-01-01 03:30"))
    market = MarketData(ex, "bybit", "2021-01-01", data_dir=tmp_path)
    df = market.candles("BTC/USDT", "1h")
    assert df.index[-1] == pd.Timestamp("2021-01-01 02:00", tz="UTC")
    assert len(df) == 3
    assert df.index.tz is not None


def test_market_candle_closing_exactly_at_exchange_time_is_included(tmp_path):
    ex = FakeTimeExchange(ms("2021-01-01 03:00"))  # the 02:00 candle has just closed
    market = MarketData(ex, "bybit", "2021-01-01", data_dir=tmp_path)
    assert market.candles("BTC/USDT", "1h").index[-1] == pd.Timestamp("2021-01-01 02:00", tz="UTC")


def test_market_new_candle_appears_after_reset_and_time_advance(tmp_path):
    ex = FakeTimeExchange(ms("2021-01-01 03:30"))
    market = MarketData(ex, "bybit", "2021-01-01", data_dir=tmp_path)
    assert len(market.candles("BTC/USDT", "1h")) == 3
    ex.now = ms("2021-01-01 05:05")
    market.reset()
    assert len(market.candles("BTC/USDT", "1h")) == 5  # the 03:00 and 04:00 candles have closed


def test_market_candles_use_time_fetched_once_per_step(tmp_path):
    ex = FakeTimeExchange(ms("2021-01-01 03:30"))
    market = MarketData(ex, "bybit", "2021-01-01", data_dir=tmp_path)
    market.candles("BTC/USDT", "1h")
    market.candles("ETH/USDT", "1h")
    assert ex.time_calls == 1


def test_market_candles_are_loaded_once_per_step_for_same_symbol_and_timeframe(tmp_path, monkeypatch):
    from bot import data
    ex = FakeTimeExchange(ms("2021-01-01 03:30"))
    market = MarketData(ex, "bybit", "2021-01-01", data_dir=tmp_path)
    updates = []
    real_update = data.update_cache
    monkeypatch.setattr(data, "update_cache",
                        lambda *a, **k: updates.append(a[2:4]) or real_update(*a, **k))
    first = market.candles("BTC/USDT", "1h")
    second = market.candles("BTC/USDT", "1h")     # another pair/bot on the same coin
    assert len(updates) == 1 and first is second
    market.candles("BTC/USDT", "4h")               # another timeframe - its own download
    assert len(updates) == 2
    market.reset()
    market.candles("BTC/USDT", "1h")
    assert len(updates) == 3                       # reset clears the cache


def test_market_daily_reads_1d_timeframe(tmp_path):
    class DailyExchange(FakeTimeExchange):
        def fetch_ohlcv(self, symbol, timeframe, since=None, limit=None):
            assert timeframe == "1d"
            return [[date_to_ms("2021-01-01") + i * 24 * H, 1, 2, 0.5, 1.5, 3] for i in range(3)
                    if date_to_ms("2021-01-01") + i * 24 * H >= since]
    ex = DailyExchange(ms("2021-01-03 12:00"))
    market = MarketData(ex, "bybit", "2021-01-01", data_dir=tmp_path)
    assert len(market.daily("BTC/USDT")) == 2  # the 3rd daily candle is not closed yet


def test_market_price_returns_last(tmp_path):
    market = MarketData(FakeTimeExchange(0), "bybit", "2021-01-01", data_dir=tmp_path)
    assert market.price("BTC/USDT") == 123.5


# ---------------------------------------------------------------- run_loop

def test_run_loop_survives_step_exceptions_and_stops_on_keyboard_interrupt(monkeypatch):
    sleeps, steps, out = [], [], []

    def fake_sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) == 2:
            raise KeyboardInterrupt

    monkeypatch.setattr(runner, "time", types.SimpleNamespace(sleep=fake_sleep))

    def step():
        steps.append(1)
        if len(steps) == 1:
            raise RuntimeError("network down")

    with pytest.raises(KeyboardInterrupt):
        run_loop(step, 42, echo=out.append)
    assert len(steps) == 2           # the loop survived the error of the first step
    assert sleeps == [42, 42]
    assert any("network down" in line for line in out)


def test_run_loop_does_not_swallow_keyboard_interrupt_from_step(monkeypatch):
    monkeypatch.setattr(runner, "time", types.SimpleNamespace(sleep=lambda s: None))

    def step():
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_loop(step, 1, echo=lambda s: None)
