"""Bot ledger (decision #25): the bot's own cash and its own coin amounts.

File: state/<mode>/<bot name>/ledger.json
  {"cash": 1000.0, "positions": {"BTC": 0.0123}, "initial_capital": 1000.0, "created": "..."}

The bot buys only with its own cash and sells only its own coins (positions).
Cash and coins on the exchange account that are not in any ledger are left untouched by the bot.
"""

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

DUST = 1e-12  # a coin amount below this is treated as zero (float rounding errors)


@dataclass
class Ledger:
    cash: float
    initial_capital: float
    positions: dict = field(default_factory=dict)
    created: str = ""

    # ---------- storage ----------

    @classmethod
    def load(cls, path: Path, initial_capital: float) -> "Ledger":
        """Read the ledger; if there is no file, create a new one with cash = initial_capital."""
        path = Path(path)
        if not path.exists():
            return cls(cash=float(initial_capital), initial_capital=float(initial_capital),
                       positions={}, created=datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S"))
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(cash=float(data["cash"]), initial_capital=float(data["initial_capital"]),
                   positions={k: float(v) for k, v in data.get("positions", {}).items()},
                   created=data.get("created", ""))

    def save(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"cash": self.cash, "initial_capital": self.initial_capital,
                                   "positions": {k: v for k, v in self.positions.items()
                                                 if abs(v) > DUST},
                                   "created": self.created}, indent=2), encoding="utf-8")
        tmp.replace(path)

    # ---------- calculations ----------

    def position(self, base: str) -> float:
        return max(0.0, self.positions.get(base, 0.0))

    def equity(self, prices: dict) -> float:
        """Bot equity in USDT: own cash + own coins at the current price."""
        return float(self.cash + sum(self.position(b) * p for b, p in prices.items()))

    def apply(self, base: str, base_delta: float, quote_delta: float) -> None:
        """Record a trade: changes of own coins and own cash (signed)."""
        self.positions[base] = self.positions.get(base, 0.0) + base_delta
        if abs(self.positions[base]) <= DUST or self.positions[base] < 0:
            # sold everything (or slightly more because of the fee in coin) - no position left
            self.positions[base] = 0.0
        self.cash += quote_delta


def reconcile(ledgers: dict, balances: dict, quote: str, tolerance: float = 1e-6) -> list[str]:
    """Reconcile all ledgers with the real account. Returns a list of warnings.

    ledgers is {bot name: Ledger}. The sum of coins across all ledgers must not exceed
    the real coin balance, and the sum of cash must not exceed the real quote balance."""
    warnings = []
    coins: set[str] = set()
    for ledger in ledgers.values():
        coins.update(b for b, q in ledger.positions.items() if q > DUST)
    for coin in sorted(coins):
        booked = sum(ledger.position(coin) for ledger in ledgers.values())
        real = balances.get(coin, 0.0)
        if booked > real * (1 + tolerance) + DUST:
            warnings.append(f"{coin}: bot ledgers hold {booked:.8f}, but the account has {real:.8f}")
    cash = sum(max(0.0, ledger.cash) for ledger in ledgers.values())
    real_cash = balances.get(quote, 0.0)
    if cash > real_cash * (1 + tolerance) + 0.01:
        warnings.append(f"{quote}: bots hold {cash:.2f}, but the account has {real_cash:.2f}")
    return warnings
