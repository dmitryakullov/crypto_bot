"""Unconfirmed order execution on Bybit Demo: the coin balance did not change -> BrokerError."""

import pytest

from bot.broker import BrokerError, BybitDemoBroker


class StuckExchange:
    """The order is "accepted" but the balance does not change (the exchange did not reflect the execution)."""

    def __init__(self):
        self.orders = 0

    def load_markets(self):
        pass

    def fetch_balance(self):
        return {"free": {"USDT": 1000.0, "BTC": 0.0}}

    def fetch_ticker(self, symbol):
        return {"last": 50000.0}

    def market(self, symbol):
        return {"limits": {"cost": {"min": 5.0}, "amount": {"min": 0.0001}}}

    def cost_to_precision(self, symbol, cost):
        return f"{cost:.2f}"

    def amount_to_precision(self, symbol, amount):
        return f"{amount:.6f}"

    def create_market_buy_order_with_cost(self, symbol, cost):
        self.orders += 1
        return {"id": "1", "average": None, "fee": None}


def test_unconfirmed_fill_raises_after_retries_without_extra_orders():
    sleeps = []
    ex = StuckExchange()
    broker = BybitDemoBroker(ex, confirm_attempts=3, sleep=sleeps.append)
    with pytest.raises(BrokerError, match="not confirmed"):
        broker.buy("BTC/USDT", 100.0)
    assert ex.orders == 1          # the order was sent exactly once, without repeats
    assert len(sleeps) == 3        # the balance was rechecked with pauses
