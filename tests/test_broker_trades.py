"""Exact price/fee from the order's trades (fetch_my_trades) and changes of the bot's wallet
(Fill.base_delta / quote_delta / deltas, decision #25). The exchange is fake everywhere."""

import pytest

from bot.broker import BybitDemoBroker, Fill, PaperBroker


class TradesExchange:
    """The order is executed with two trades; the buy fee is in BTC, the sell fee in USDT."""

    def __init__(self, trades_delay=0, sell_fee_currency="USDT", other_bot_btc=0.0):
        self.bal = {"USDT": 1000.0, "BTC": 0.0}
        self.trades = []
        self.trades_delay = trades_delay  # how many of the first trade requests return empty
        self.calls = 0
        self.sell_fee_currency = sell_fee_currency
        self.other_bot_btc = other_bot_btc  # someone else's buy by another bot during our order

    def load_markets(self):
        pass

    def milliseconds(self):
        return 1_700_000_000_000

    def fetch_balance(self):
        return {"free": dict(self.bal)}

    def fetch_ticker(self, symbol):
        return {"last": 50000.0}

    def market(self, symbol):
        return {"limits": {"cost": {"min": 5.0}, "amount": {"min": 0.00001}}}

    def cost_to_precision(self, symbol, cost):
        return f"{cost:.2f}"

    def amount_to_precision(self, symbol, amount):
        return f"{amount:.6f}"

    def create_market_buy_order_with_cost(self, symbol, cost):
        self.bal["USDT"] -= cost
        self.bal["BTC"] += 0.00999 + self.other_bot_btc  # after the fee in BTC
        self.trades = [
            {"order": "B1", "amount": 0.004, "cost": 200.0, "price": 50000.0,
             "fee": {"cost": 0.000004, "currency": "BTC"}},
            {"order": "B1", "amount": 0.006, "cost": 300.6, "price": 50100.0,
             "fee": {"cost": 0.000006, "currency": "BTC"}},
            {"order": "OTHER", "amount": 1.0, "cost": 50000.0, "price": 50000.0, "fee": None},
        ]
        return {"id": "B1", "average": None, "fee": None}

    def create_market_sell_order(self, symbol, amount):
        self.bal["BTC"] -= amount
        if self.sell_fee_currency == "USDT":
            self.bal["USDT"] += 499.5
            fee = {"cost": 0.5, "currency": "USDT"}
        else:  # fee in the coin: 0.00001 BTC
            self.bal["BTC"] -= 0.00001
            self.bal["USDT"] += 500.0
            fee = {"cost": 0.00001, "currency": "BTC"}
        self.trades = [{"order": "S1", "amount": amount, "cost": 500.0, "price": 500.0 / amount,
                        "fee": fee}]
        return {"id": "S1", "average": None, "fee": None}

    def fetch_my_trades(self, symbol, since=None, limit=None):
        self.calls += 1
        if self.calls <= self.trades_delay:
            return []
        return list(self.trades)


def broker(ex, **kw):
    return BybitDemoBroker(ex, sleep=lambda s: None, **kw)


# ---------- exact price and fee ----------

def test_buy_fill_from_order_trades():
    fill = broker(TradesExchange()).buy("BTC/USDT", 500.6)
    assert fill.order_id == "B1"
    assert fill.amount == pytest.approx(0.01)         # 0.004 + 0.006, the foreign trade OTHER is not counted
    assert fill.cost == pytest.approx(500.6)          # 200 + 300.6
    assert fill.price == pytest.approx(50060.0)       # 500.6 / 0.01
    # the fee in BTC is converted to USDT at the price of each trade
    assert fill.fee == pytest.approx(0.000004 * 50000 + 0.000006 * 50100)


def test_sell_fill_fee_in_quote():
    ex = TradesExchange()
    ex.bal["BTC"] = 0.01
    fill = broker(ex).sell("BTC/USDT", 0.01)
    assert fill.fee == pytest.approx(0.5)
    assert fill.cost == pytest.approx(500.0)


def test_trades_appear_with_delay():
    sleeps = []
    fill = BybitDemoBroker(TradesExchange(trades_delay=2), sleep=sleeps.append).buy("BTC/USDT", 500.6)
    assert fill.price == pytest.approx(50060.0)
    assert len(sleeps) == 2


def test_no_trades_falls_back_to_balance_fill():
    ex = TradesExchange(trades_delay=100)
    fill = BybitDemoBroker(ex, confirm_attempts=3, sleep=lambda s: None).buy("BTC/USDT", 500.6)
    assert fill.amount == pytest.approx(0.00999)       # from the balance change
    assert fill.price == pytest.approx(500.6 / 0.00999)


# ---------- changes of the bot's wallet ----------

def test_buy_deltas_fee_in_base_reduces_coins_and_cash_is_cost():
    fill = broker(TradesExchange()).buy("BTC/USDT", 500.6)
    # base_delta = 0.01 - fee 0.00001 BTC; quote_delta = -cost
    assert fill.base_delta == pytest.approx(0.00999)
    assert fill.quote_delta == pytest.approx(-500.6)
    assert fill.deltas() == (fill.base_delta, fill.quote_delta)


def test_sell_deltas_fee_in_quote():
    ex = TradesExchange()
    ex.bal["BTC"] = 0.01
    fill = broker(ex).sell("BTC/USDT", 0.01)
    assert fill.base_delta == pytest.approx(-0.01)
    assert fill.quote_delta == pytest.approx(500.0 - 0.5)


def test_sell_deltas_fee_in_base_coin_is_added_to_coins_leaving():
    ex = TradesExchange(sell_fee_currency="BTC")
    ex.bal["BTC"] = 0.01
    fill = broker(ex).sell("BTC/USDT", 0.01)
    assert fill.base_delta == pytest.approx(-(0.01 + 0.00001))
    assert fill.quote_delta == pytest.approx(500.0)   # the fee is not in USDT: cash without deduction


def test_deltas_come_from_order_trades_not_from_account_balance_change():
    # while our order was running, another bot bought 5 BTC: the account balance grew, but our bot has only its own trade
    fill = broker(TradesExchange(other_bot_btc=5.0)).buy("BTC/USDT", 500.6)
    assert fill.base_delta == pytest.approx(0.00999)
    assert fill.quote_delta == pytest.approx(-500.6)


def test_fallback_deltas_follow_account_balance_change_for_buy():
    ex = TradesExchange(trades_delay=100)
    fill = BybitDemoBroker(ex, confirm_attempts=2, sleep=lambda s: None).buy("BTC/USDT", 500.6)
    assert fill.base_delta == pytest.approx(0.00999)
    assert fill.quote_delta == pytest.approx(-500.6)


def test_fallback_deltas_follow_account_balance_change_for_sell():
    ex = TradesExchange(trades_delay=100)
    ex.bal["BTC"] = 0.01
    fill = BybitDemoBroker(ex, confirm_attempts=2, sleep=lambda s: None).sell("BTC/USDT", 0.01)
    assert fill.base_delta == pytest.approx(-0.01)
    assert fill.quote_delta == pytest.approx(499.5)


# ---------- Fill.deltas ----------

def test_fill_deltas_default_formulas_for_buy():
    f = Fill("BTC/USDT", "buy", amount=2.0, price=100.0, cost=200.0, fee=0.2, order_id="x")
    assert f.deltas() == (2.0, -200.0)    # cost of a buy already includes the fee


def test_fill_deltas_default_formulas_for_sell():
    f = Fill("BTC/USDT", "sell", amount=2.0, price=100.0, cost=200.0, fee=0.2, order_id="x")
    assert f.deltas() == (-2.0, pytest.approx(199.8))


def test_fill_explicit_deltas_win_over_formulas():
    f = Fill("BTC/USDT", "buy", 2.0, 100.0, 200.0, 0.2, "x", base_delta=1.5, quote_delta=-7.0)
    assert f.deltas() == (1.5, -7.0)


def test_fill_with_only_one_delta_set_uses_formulas():
    f = Fill("BTC/USDT", "buy", 2.0, 100.0, 200.0, 0.2, "x", base_delta=1.5)
    assert f.deltas() == (2.0, -200.0)


# ---------- paper ----------

def make_paper(tmp_path, initial=1000.0):
    return PaperBroker(tmp_path / "acc.json", lambda s: 100.0, initial_usdt=initial,
                       fee_rate=0.01, slippage_rate=0.01, min_cost=5.0)


def test_paper_buy_deltas(tmp_path):
    fill = make_paper(tmp_path).buy("BTC/USDT", 1000.0)
    # price 101, fee 10, coins (1000-10)/101
    assert fill.base_delta == pytest.approx(990 / 101)
    assert fill.quote_delta == pytest.approx(-1000.0)


def test_paper_sell_deltas(tmp_path):
    b = make_paper(tmp_path, initial=2000.0)
    b.buy("BTC/USDT", 1000.0)
    fill = b.sell("BTC/USDT", 2.0)
    # price 99, gross 198, fee 1.98
    assert fill.base_delta == pytest.approx(-2.0)
    assert fill.quote_delta == pytest.approx(196.02)


def test_paper_deltas_match_account_balance_change(tmp_path):
    b = make_paper(tmp_path)
    before = b.balances()
    fill = b.buy("BTC/USDT", 400.0)
    after = b.balances()
    assert after["BTC"] - before.get("BTC", 0.0) == pytest.approx(fill.base_delta)
    assert after["USDT"] - before["USDT"] == pytest.approx(fill.quote_delta)


def test_paper_order_ids_are_unique_after_recreating_broker(tmp_path):
    first = make_paper(tmp_path).buy("BTC/USDT", 10.0).order_id
    second = make_paper(tmp_path).buy("BTC/USDT", 10.0).order_id  # a new object: the counter starts from zero
    assert first != second
