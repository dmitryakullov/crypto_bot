"""Broker tests (bot/broker.py): PaperBroker, BybitDemoBroker, load_demo_keys. No network."""

import json
import math

import pytest

from bot.broker import BrokerError, BybitDemoBroker, Fill, PaperBroker, create_demo_exchange, load_demo_keys

KEY_VAR, SECRET_VAR = "BYBIT_DEMO_API_KEY", "BYBIT_DEMO_API_SECRET"


# ---------------------------------------------------------------- PaperBroker

def make_paper(tmp_path, price=100.0, *, initial=1000.0, fee=0.01, slip=0.01, min_cost=5.0):
    """Round numbers (fee and slippage 1% each) to compute by hand."""
    prices = {"BTC/USDT": price, "ETH/USDT": 50.0}
    broker = PaperBroker(tmp_path / "state" / "account.json", lambda s: prices[s],
                         initial_usdt=initial, fee_rate=fee, slippage_rate=slip, min_cost=min_cost)
    return broker, prices


def test_paper_new_account_has_only_initial_usdt_and_no_file(tmp_path):
    broker, _ = make_paper(tmp_path)
    assert broker.balances() == {"USDT": 1000.0}
    assert not broker.path.exists()  # the file appears only after a trade


def test_paper_buy_matches_hand_calculation(tmp_path):
    broker, _ = make_paper(tmp_path)
    fill = broker.buy("BTC/USDT", 1000.0)
    # price 100*1.01=101; fee 10; 990 goes into the coin -> 990/101 BTC
    assert isinstance(fill, Fill)
    assert (fill.symbol, fill.side) == ("BTC/USDT", "buy")
    assert fill.price == pytest.approx(101.0)
    assert fill.fee == pytest.approx(10.0)
    assert fill.cost == pytest.approx(1000.0)
    assert fill.amount == pytest.approx(990 / 101)
    assert fill.order_id
    bal = broker.balances()
    assert bal["USDT"] == pytest.approx(0.0, abs=1e-9)
    assert bal["BTC"] == pytest.approx(990 / 101)


def test_paper_sell_matches_hand_calculation(tmp_path):
    broker, _ = make_paper(tmp_path, initial=2000.0)
    broker.buy("BTC/USDT", 1000.0)
    fill = broker.sell("BTC/USDT", 2.0)
    # price 100*0.99=99; gross 198; fee 1.98; 196.02 arrives in USDT
    assert fill.side == "sell"
    assert fill.price == pytest.approx(99.0)
    assert fill.cost == pytest.approx(198.0)
    assert fill.fee == pytest.approx(1.98)
    assert fill.amount == pytest.approx(2.0)
    bal = broker.balances()
    assert bal["USDT"] == pytest.approx(1000.0 + 196.02)
    assert bal["BTC"] == pytest.approx(990 / 101 - 2.0)


def test_paper_round_trip_loses_fees_and_slippage(tmp_path):
    # bought and immediately sold everything at the same price: less is left than there was
    broker, _ = make_paper(tmp_path, initial=2000.0)
    broker.buy("BTC/USDT", 1000.0)
    broker.sell("BTC/USDT", broker.balances()["BTC"])
    bal = broker.balances()
    assert bal["BTC"] == pytest.approx(0.0, abs=1e-9)
    # 1000 + (990/101)*99*0.99
    assert bal["USDT"] == pytest.approx(1000.0 + (990 / 101) * 99 * 0.99)
    assert bal["USDT"] < 2000.0


def test_paper_uses_price_of_requested_symbol(tmp_path):
    broker, _ = make_paper(tmp_path)
    fill = broker.buy("ETH/USDT", 100.0)
    assert fill.price == pytest.approx(50.0 * 1.01)


def test_paper_account_file_written_atomically_without_tmp_leftovers(tmp_path):
    broker, _ = make_paper(tmp_path)
    broker.buy("BTC/USDT", 100.0)
    assert broker.path.exists()
    assert json.loads(broker.path.read_text(encoding="utf-8"))["USDT"] == pytest.approx(900.0)
    assert [p.name for p in broker.path.parent.iterdir()] == ["account.json"]


def test_paper_balance_survives_new_object(tmp_path):
    broker, prices = make_paper(tmp_path)
    broker.buy("BTC/USDT", 400.0)
    again = PaperBroker(broker.path, lambda s: prices[s], initial_usdt=99999.0,
                        fee_rate=0.01, slippage_rate=0.01)
    assert again.balances() == pytest.approx(broker.balances())
    assert again.balances()["USDT"] == pytest.approx(600.0)  # initial_usdt does not matter after the first trade


def test_paper_order_ids_are_unique(tmp_path):
    broker, _ = make_paper(tmp_path)
    ids = {broker.buy("BTC/USDT", 10.0).order_id for _ in range(3)}
    assert len(ids) == 3


def test_paper_buy_below_min_cost_rejected_and_balance_unchanged(tmp_path):
    broker, _ = make_paper(tmp_path)
    with pytest.raises(BrokerError):
        broker.buy("BTC/USDT", 4.99)
    assert broker.balances() == {"USDT": 1000.0}


def test_paper_buy_exactly_min_cost_is_allowed(tmp_path):
    broker, _ = make_paper(tmp_path)
    fill = broker.buy("BTC/USDT", 5.0)  # boundary: exactly the minimum
    assert fill.cost == pytest.approx(5.0)


def test_paper_buy_more_than_free_usdt_rejected(tmp_path):
    broker, _ = make_paper(tmp_path)
    with pytest.raises(BrokerError):
        broker.buy("BTC/USDT", 1000.01)
    assert broker.balances() == {"USDT": 1000.0}


def test_paper_buy_with_all_usdt_leaves_zero_not_negative(tmp_path):
    broker, _ = make_paper(tmp_path)
    broker.buy("BTC/USDT", 1000.0)
    assert broker.balances()["USDT"] >= -1e-9


def test_paper_second_buy_cannot_spend_money_twice(tmp_path):
    broker, _ = make_paper(tmp_path)
    broker.buy("BTC/USDT", 800.0)
    with pytest.raises(BrokerError):
        broker.buy("BTC/USDT", 300.0)  # 200 left
    assert broker.balances()["USDT"] == pytest.approx(200.0)


def test_paper_sell_more_than_balance_rejected(tmp_path):
    broker, _ = make_paper(tmp_path)
    broker.buy("BTC/USDT", 1000.0)
    before = broker.balances()
    with pytest.raises(BrokerError):
        broker.sell("BTC/USDT", before["BTC"] * 1.01)
    assert broker.balances() == pytest.approx(before)


def test_paper_sell_without_coin_rejected(tmp_path):
    broker, _ = make_paper(tmp_path)
    with pytest.raises(BrokerError):
        broker.sell("BTC/USDT", 1.0)


@pytest.mark.parametrize("amount", [0, 0.0, -1.0])
def test_paper_sell_zero_or_negative_rejected(tmp_path, amount):
    broker, _ = make_paper(tmp_path)
    broker.buy("BTC/USDT", 1000.0)
    before = broker.balances()
    with pytest.raises(BrokerError):
        broker.sell("BTC/USDT", amount)
    assert broker.balances() == pytest.approx(before)


def test_paper_sell_below_min_cost_rejected(tmp_path):
    broker, _ = make_paper(tmp_path)
    broker.buy("BTC/USDT", 1000.0)
    before = broker.balances()
    with pytest.raises(BrokerError):
        broker.sell("BTC/USDT", 0.04)  # 0.04 * 99 = 3.96 < 5
    assert broker.balances() == pytest.approx(before)


def test_paper_min_cost_method_returns_configured_value(tmp_path):
    broker, _ = make_paper(tmp_path, min_cost=7.5)
    assert broker.min_cost("BTC/USDT") == 7.5


def test_paper_balances_returns_floats(tmp_path):
    broker, _ = make_paper(tmp_path)
    broker.buy("BTC/USDT", 100.0)
    assert all(isinstance(v, float) for v in broker.balances().values())


# ---------------------------------------------------------------- BybitDemoBroker

class FakeDemoExchange:
    """A fake exchange with its own balance state. No fee: easier to compute by hand."""

    def __init__(self, free=None, price=50000.0, cost_min=5, amount_min=0.0001):
        self.free = dict(free if free is not None else {"USDT": 1000.0})
        self.price = price
        self.cost_min, self.amount_min = cost_min, amount_min
        self.loaded = 0
        self.buys, self.sells = [], []
        self.buy_error = self.sell_error = None
        self.average = "price"      # what to return in order["average"]; None = the exchange did not report
        self.order_extra = {}

    def load_markets(self):
        self.loaded += 1

    def fetch_balance(self):
        return {"free": dict(self.free)}

    def fetch_ticker(self, symbol):
        return {"last": self.price}

    def market(self, symbol):
        return {"limits": {"cost": {"min": self.cost_min}, "amount": {"min": self.amount_min}}}

    def cost_to_precision(self, symbol, value):
        return f"{value:.2f}"

    def amount_to_precision(self, symbol, value):
        return f"{math.floor(value * 1e4) / 1e4:.4f}"

    def create_market_buy_order_with_cost(self, symbol, cost):
        if self.buy_error:
            raise self.buy_error
        self.buys.append((symbol, cost))
        base, quote = symbol.split("/")
        self.free[quote] -= cost
        self.free[base] = self.free.get(base, 0.0) + cost / self.price
        avg = self.price if self.average == "price" else self.average
        return {"id": "buy-1", "average": avg, **self.order_extra}

    def create_market_sell_order(self, symbol, amount):
        if self.sell_error:
            raise self.sell_error
        self.sells.append((symbol, amount))
        base, quote = symbol.split("/")
        self.free[base] -= amount
        self.free[quote] = self.free.get(quote, 0.0) + amount * self.price
        avg = self.price if self.average == "price" else self.average
        return {"id": "sell-1", "average": avg, **self.order_extra}


def test_demo_constructor_loads_markets():
    ex = FakeDemoExchange()
    BybitDemoBroker(ex)
    assert ex.loaded == 1


def test_demo_balances_skip_zero_and_empty_values():
    ex = FakeDemoExchange(free={"USDT": "100.5", "BTC": 0, "ETH": None})
    assert BybitDemoBroker(ex).balances() == {"USDT": 100.5}


def test_demo_balances_without_free_section_is_empty():
    ex = FakeDemoExchange()
    ex.fetch_balance = lambda: {"free": None}
    assert BybitDemoBroker(ex).balances() == {}


def test_demo_min_cost_uses_cost_limit_and_amount_limit_times_price():
    assert BybitDemoBroker(FakeDemoExchange(cost_min=5, amount_min=0.0001)).min_cost("BTC/USDT") == 5
    # amount.min 0.001 * 50000 = 50 > cost.min
    assert BybitDemoBroker(FakeDemoExchange(cost_min=5, amount_min=0.001)).min_cost("BTC/USDT") == 50


def test_demo_min_cost_never_below_one_usdt_even_without_limits():
    ex = FakeDemoExchange()
    ex.market = lambda symbol: {"limits": {}}
    assert BybitDemoBroker(ex).min_cost("BTC/USDT") == 1.0


def test_demo_buy_below_min_cost_rejected_without_order():
    ex = FakeDemoExchange()
    broker = BybitDemoBroker(ex)
    with pytest.raises(BrokerError):
        broker.buy("BTC/USDT", 4.99)
    assert ex.buys == []


def test_demo_buy_sends_rounded_cost_and_builds_fill_from_balance_change():
    ex = FakeDemoExchange(free={"USDT": 1000.0})
    fill = BybitDemoBroker(ex).buy("BTC/USDT", 100.456)
    assert ex.buys == [("BTC/USDT", pytest.approx(100.46))]  # rounded by cost_to_precision
    assert fill.side == "buy" and fill.symbol == "BTC/USDT"
    assert fill.amount == pytest.approx(100.46 / 50000)       # from the BTC balance change
    assert fill.cost == pytest.approx(100.46)                  # from the USDT change
    assert fill.price == pytest.approx(50000.0)                # order["average"]
    assert fill.order_id == "buy-1"


def test_demo_buy_price_falls_back_to_balance_ratio_when_average_missing():
    ex = FakeDemoExchange()
    ex.average = None
    fill = BybitDemoBroker(ex).buy("BTC/USDT", 100.0)
    assert fill.price == pytest.approx(100.0 / (100.0 / 50000))  # 50000


def test_demo_fee_in_base_currency_is_converted_to_quote():
    ex = FakeDemoExchange()
    ex.order_extra = {"fee": {"cost": 0.00001, "currency": "BTC"}}
    fill = BybitDemoBroker(ex).buy("BTC/USDT", 100.0)
    assert fill.fee == pytest.approx(0.00001 * 50000)  # 0.5 USDT


def test_demo_fee_in_quote_currency_kept_as_is():
    ex = FakeDemoExchange()
    ex.order_extra = {"fee": {"cost": 0.1, "currency": "USDT"}}
    assert BybitDemoBroker(ex).buy("BTC/USDT", 100.0).fee == pytest.approx(0.1)


def test_demo_buy_exchange_error_becomes_broker_error_with_text():
    ex = FakeDemoExchange()
    ex.buy_error = ValueError("insufficient balance 170131")
    with pytest.raises(BrokerError, match="insufficient balance 170131"):
        BybitDemoBroker(ex).buy("BTC/USDT", 100.0)


def test_demo_sell_rounds_amount_and_builds_fill():
    ex = FakeDemoExchange(free={"USDT": 0.0, "BTC": 0.5})
    fill = BybitDemoBroker(ex).sell("BTC/USDT", 0.123456)
    assert ex.sells == [("BTC/USDT", pytest.approx(0.1234))]  # rounded down to 4 decimals
    assert fill.side == "sell"
    assert fill.amount == pytest.approx(0.1234)
    assert fill.cost == pytest.approx(0.1234 * 50000)
    assert fill.price == pytest.approx(50000.0)


def test_demo_sell_amount_rounding_to_zero_rejected_without_order():
    ex = FakeDemoExchange(free={"BTC": 0.5})
    with pytest.raises(BrokerError):
        BybitDemoBroker(ex).sell("BTC/USDT", 0.00001)
    assert ex.sells == []


def test_demo_sell_exchange_error_becomes_broker_error_with_text():
    ex = FakeDemoExchange(free={"BTC": 0.5})
    ex.sell_error = RuntimeError("market closed")
    with pytest.raises(BrokerError, match="market closed"):
        BybitDemoBroker(ex).sell("BTC/USDT", 0.1)


# ---------------------------------------------------------------- load_demo_keys

@pytest.fixture
def clean_env(monkeypatch):
    """Removes the keys from the environment so that after the test the environment is back as it was
    (load_dotenv writes to os.environ)."""
    for var in (KEY_VAR, SECRET_VAR):
        monkeypatch.setenv(var, "tmp")  # remember the original state for rollback
        monkeypatch.delenv(var)


def write_env(tmp_path, text):
    path = tmp_path / ".env"
    path.write_text(text, encoding="utf-8")
    return path


def test_load_demo_keys_returns_values_and_prints_nothing(tmp_path, clean_env, capsys):
    path = write_env(tmp_path, f"{KEY_VAR}=FAKEKEY123\n{SECRET_VAR}=FAKESECRET456\n")
    assert load_demo_keys(path) == ("FAKEKEY123", "FAKESECRET456")
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == ""


def test_load_demo_keys_strips_whitespace(tmp_path, clean_env):
    path = write_env(tmp_path, f'{KEY_VAR}="  FAKEKEY123  "\n{SECRET_VAR}="  FAKESECRET456 "\n')
    assert load_demo_keys(path) == ("FAKEKEY123", "FAKESECRET456")


def test_load_demo_keys_missing_file_raises_broker_error(tmp_path, clean_env):
    with pytest.raises(BrokerError):
        load_demo_keys(tmp_path / "no_such.env")


def test_load_demo_keys_empty_values_raise_broker_error(tmp_path, clean_env):
    with pytest.raises(BrokerError):
        load_demo_keys(write_env(tmp_path, f"{KEY_VAR}=\n{SECRET_VAR}=\n"))


def test_load_demo_keys_blank_values_raise_broker_error(tmp_path, clean_env):
    with pytest.raises(BrokerError):
        load_demo_keys(write_env(tmp_path, f'{KEY_VAR}="   "\n{SECRET_VAR}="  "\n'))


@pytest.mark.parametrize("text", [
    f"{KEY_VAR}=ONLYKEY999\n{SECRET_VAR}=\n",
    f"{KEY_VAR}=\n{SECRET_VAR}=ONLYSECRET888\n",
    f"{KEY_VAR}=ONLYKEY999\n",
])
def test_load_demo_keys_partial_keys_error_does_not_leak_values(tmp_path, clean_env, capsys, text):
    # only one of the two keys is set: there is an error, the key value is not in the error text
    with pytest.raises(BrokerError) as info:
        load_demo_keys(write_env(tmp_path, text))
    shown = str(info.value) + repr(info.value)
    assert "ONLYKEY999" not in shown and "ONLYSECRET888" not in shown
    captured = capsys.readouterr()
    assert "ONLYKEY999" not in captured.out + captured.err
    assert "ONLYSECRET888" not in captured.out + captured.err


def test_create_demo_exchange_points_to_demo_host_without_network():
    # ccxt creates the object without requests; we check only the addresses
    ex = create_demo_exchange("FAKEKEY123", "FAKESECRET456")
    urls = json.dumps(ex.urls["api"], default=str)
    assert "api-demo" in urls
    assert "api.bybit.com" not in urls
