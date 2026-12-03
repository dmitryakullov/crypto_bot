"""Brokers: who executes the orders (decision #23).

- PaperBroker - a virtual account on disk (state/paper/account.json), real Bybit prices,
  fee and slippage as in the backtest. No keys needed.
- BybitDemoBroker - Bybit Demo Trading (virtual money on the exchange), keys from .env:
  BYBIT_DEMO_API_KEY / BYBIT_DEMO_API_SECRET.
- There is no real trading (live) here: it will be added separately and is started only by the user.

Spot only: buying a coin for USDT and selling a coin for USDT. No leverage and no withdrawals.
"""

import json
import os
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class Fill:
    symbol: str
    side: str          # "buy" / "sell"
    amount: float      # how much of the coin was bought/sold
    price: float       # average execution price
    cost: float        # trade value in USDT (paper buy: spent including the fee;
                       # other cases: price x amount, before the fee)
    fee: float         # fee in USDT (if the exchange took it in the coin, converted at the price)
    order_id: str
    # Changes of the bot's "wallet" from this trade (for the ledger, decision #25):
    # base_delta - how much coin was added (+) or removed (-) including the fee in coin;
    # quote_delta - how much USDT was added (+) or removed (-) including the fee in USDT.
    base_delta: float | None = None
    quote_delta: float | None = None

    def deltas(self) -> tuple[float, float]:
        """(base_delta, quote_delta). If the broker did not set them, use the paper broker's formulas."""
        if self.base_delta is not None and self.quote_delta is not None:
            return float(self.base_delta), float(self.quote_delta)
        if self.side == "buy":
            return self.amount, -self.cost
        return -self.amount, self.cost - self.fee

    def as_dict(self) -> dict:
        return asdict(self)


class BrokerError(RuntimeError):
    """The order was not executed (not enough funds, below the exchange minimum, exchange error)."""


# ---------- paper ----------

class PaperBroker:
    """Virtual account. prices(symbol) -> current price (usually the last Bybit ticker price)."""

    name = "paper"

    def __init__(self, account_path: Path, prices: Callable[[str], float], *,
                 initial_usdt: float, fee_rate: float, slippage_rate: float,
                 quote: str = "USDT", min_cost: float = 5.0):
        self.path = Path(account_path)
        self.prices = prices
        self.initial_usdt = float(initial_usdt)
        self.fee_rate = fee_rate
        self.slippage_rate = slippage_rate
        self.quote = quote
        self.min_cost_value = min_cost
        self._counter = 0

    def _load(self) -> dict:
        if not self.path.exists():
            return {self.quote: self.initial_usdt}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _save(self, balances: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(balances, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def balances(self) -> dict[str, float]:
        return {k: float(v) for k, v in self._load().items()}

    def price(self, symbol: str) -> float:
        return float(self.prices(symbol))

    def min_cost(self, symbol: str) -> float:
        return self.min_cost_value

    def _order_id(self, side: str) -> str:
        import uuid
        self._counter += 1
        # uuid, not time: the Windows clock is coarse, and two consecutive orders got the same id
        return f"paper-{side}-{uuid.uuid4().hex[:12]}-{self._counter}"

    def buy(self, symbol: str, quote_amount: float) -> Fill:
        base, quote = symbol.split("/")
        bal = self._load()
        if quote_amount < self.min_cost_value:
            raise BrokerError(f"Amount {quote_amount:.2f} is below the minimum {self.min_cost_value}")
        if quote_amount > bal.get(quote, 0.0) + 1e-9:
            raise BrokerError(f"Not enough {quote}: need {quote_amount:.2f}, have {bal.get(quote, 0):.2f}")
        price = self.price(symbol) * (1 + self.slippage_rate)
        fee = quote_amount * self.fee_rate
        amount = (quote_amount - fee) / price
        bal[quote] = bal.get(quote, 0.0) - quote_amount
        bal[base] = bal.get(base, 0.0) + amount
        self._save(bal)
        return Fill(symbol, "buy", amount, price, quote_amount, fee, self._order_id("buy"),
                    base_delta=amount, quote_delta=-quote_amount)

    def sell(self, symbol: str, amount: float) -> Fill:
        base, quote = symbol.split("/")
        bal = self._load()
        if amount <= 0 or amount > bal.get(base, 0.0) + 1e-12:
            raise BrokerError(f"Not enough {base}: need {amount}, have {bal.get(base, 0)}")
        price = self.price(symbol) * (1 - self.slippage_rate)
        gross = amount * price
        if gross < self.min_cost_value:
            raise BrokerError(f"Sell amount {gross:.2f} is below the minimum {self.min_cost_value}")
        fee = gross * self.fee_rate
        bal[base] = bal.get(base, 0.0) - amount
        bal[quote] = bal.get(quote, 0.0) + gross - fee
        self._save(bal)
        return Fill(symbol, "sell", amount, price, gross, fee, self._order_id("sell"),
                    base_delta=-amount, quote_delta=gross - fee)


# ---------- Bybit Demo Trading ----------

def load_demo_keys(env_path: Path | None = None) -> tuple[str, str]:
    """Reads the Demo Trading keys from .env. The keys themselves are never printed."""
    from dotenv import load_dotenv

    from bot.config import PROJECT_ROOT
    load_dotenv(env_path or PROJECT_ROOT / ".env")
    key = os.getenv("BYBIT_DEMO_API_KEY", "").strip()
    secret = os.getenv("BYBIT_DEMO_API_SECRET", "").strip()
    if not key or not secret:
        raise BrokerError("BYBIT_DEMO_API_KEY / BYBIT_DEMO_API_SECRET are missing in .env. "
                          "Copy .env.example to .env and fill in the Demo Trading keys.")
    return key, secret


def create_demo_exchange(api_key: str, secret: str):
    import ccxt
    exchange = ccxt.bybit({"apiKey": api_key, "secret": secret, "enableRateLimit": True,
                           "options": {"defaultType": "spot"}})
    exchange.enable_demo_trading(True)  # all requests go to api-demo.bybit.com
    return exchange


class BybitDemoBroker:
    """Orders on Bybit Demo Trading via ccxt. A ready exchange object can be passed in (for tests)."""

    name = "demo"

    def __init__(self, exchange, quote: str = "USDT", *, confirm_attempts: int = 5,
                 sleep: Callable[[float], None] | None = None):
        import time
        self.exchange = exchange
        self.quote = quote
        self.confirm_attempts = confirm_attempts
        self.sleep = sleep or time.sleep
        self.exchange.load_markets()

    def _balances_after(self, symbol: str, before: dict) -> dict:
        """Balance after the order: wait until the exchange shows the coin change (up to confirm_attempts times).
        If there is no change, BrokerError. Retrying on the bot's next step is safe: the bot first
        looks at the real balance and will not buy a second time if the order did execute after all."""
        base = symbol.split("/")[0]
        for _ in range(self.confirm_attempts):
            after = self.balances()
            if abs(after.get(base, 0.0) - before.get(base, 0.0)) > 0:
                return after
            self.sleep(1.0)
        raise BrokerError(f"Execution of the order for {symbol} is not confirmed by the exchange balance. "
                          "Check the trades on the exchange; on the next step the bot will reconcile with the balance.")

    def balances(self) -> dict[str, float]:
        bal = self.exchange.fetch_balance()
        free = bal.get("free") or {}
        return {k: float(v) for k, v in free.items() if v}

    def price(self, symbol: str) -> float:
        return float(self.exchange.fetch_ticker(symbol)["last"])

    def min_cost(self, symbol: str) -> float:
        limits = self.exchange.market(symbol).get("limits", {})
        cost_min = (limits.get("cost") or {}).get("min") or 0.0
        amount_min = (limits.get("amount") or {}).get("min") or 0.0
        return max(float(cost_min), float(amount_min) * self.price(symbol), 1.0)

    def _fill_from_balances(self, symbol, side, before, after, order) -> Fill:
        base, quote = symbol.split("/")
        amount = abs(after.get(base, 0.0) - before.get(base, 0.0))
        quote_delta = abs(after.get(quote, 0.0) - before.get(quote, 0.0))
        price = float(order.get("average") or 0) or (quote_delta / amount if amount else 0.0)
        fee_info = order.get("fee") or {}
        fee = float(fee_info.get("cost") or 0.0)
        if fee and fee_info.get("currency") == base:
            fee *= price
        # fallback: wallet changes from the change in the account balance
        return Fill(symbol, side, amount, price, quote_delta, fee, str(order.get("id", "")),
                    base_delta=after.get(base, 0.0) - before.get(base, 0.0),
                    quote_delta=after.get(quote, 0.0) - before.get(quote, 0.0))

    def _exact_fill(self, fallback: Fill, since_ms: int | None) -> Fill:
        """Exact price and fee from the order's trades (fetch_my_trades). Trades on the exchange may
        appear with a delay - several attempts. If none are found, keep the balance-based calculation."""
        symbol, order_id = fallback.symbol, fallback.order_id
        base, quote = symbol.split("/")
        for _ in range(self.confirm_attempts):
            try:
                trades = self.exchange.fetch_my_trades(symbol, since=since_ms, limit=50)
            except Exception:
                return fallback
            mine = [t for t in trades if str(t.get("order")) == order_id]
            if mine:
                amount = sum(float(t["amount"]) for t in mine)
                cost = sum(float(t["cost"]) for t in mine)
                price = cost / amount if amount else fallback.price
                fee = fee_base = fee_quote = 0.0
                for t in mine:
                    f = t.get("fee") or {}
                    if f.get("cost") is None:
                        continue
                    if f.get("currency") == base:
                        fee_base += float(f["cost"])
                        fee += float(f["cost"]) * float(t["price"])
                    elif f.get("currency") == quote:
                        fee_quote += float(f["cost"])
                        fee += float(f["cost"])
                # wallet changes of the bot from exactly THIS order (not from the account balance, where
                # simultaneous trades of other bots may be present)
                if fallback.side == "buy":
                    base_delta, quote_delta = amount - fee_base, -(cost + fee_quote)
                else:
                    base_delta, quote_delta = -(amount + fee_base), cost - fee_quote
                return Fill(symbol, fallback.side, amount, price, cost, fee, order_id,
                            base_delta=base_delta, quote_delta=quote_delta)
            self.sleep(1.0)
        return fallback

    def buy(self, symbol: str, quote_amount: float) -> Fill:
        if quote_amount < self.min_cost(symbol):
            raise BrokerError(f"Amount {quote_amount:.2f} is below the exchange minimum")
        cost = float(self.exchange.cost_to_precision(symbol, quote_amount))
        before = self.balances()
        since = int(self.exchange.milliseconds()) - 60_000 if hasattr(self.exchange, "milliseconds") else None
        try:
            order = self.exchange.create_market_buy_order_with_cost(symbol, cost)
        except Exception as e:
            raise BrokerError(f"The exchange rejected the buy: {type(e).__name__}: {e}") from e
        fill = self._fill_from_balances(symbol, "buy", before, self._balances_after(symbol, before),
                                        order)
        return self._exact_fill(fill, since)

    def sell(self, symbol: str, amount: float) -> Fill:
        amount = float(self.exchange.amount_to_precision(symbol, amount))
        if amount <= 0:
            raise BrokerError("Amount to sell after rounding = 0")
        before = self.balances()
        since = int(self.exchange.milliseconds()) - 60_000 if hasattr(self.exchange, "milliseconds") else None
        try:
            order = self.exchange.create_market_sell_order(symbol, amount)
        except Exception as e:
            raise BrokerError(f"The exchange rejected the sell: {type(e).__name__}: {e}") from e
        fill = self._fill_from_balances(symbol, "sell", before, self._balances_after(symbol, before),
                                        order)
        return self._exact_fill(fill, since)
