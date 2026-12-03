"""Bots in real time (decisions #23 and #25).

One step (run_once) for all enabled bots in turn:
1. Emergency stop: the STOP file - do nothing; the STOP.<name> file - skip this bot.
2. Reconciliation: the sum of coins and cash across all ledgers is not above the real account balance.
3. For each bot and each of its pairs:
   - fresh CLOSED candles (time from the exchange clock); the candle is already processed - skip;
   - the signal from the last closed candle by the same function as in the backtest;
   - signal 1 and no own coins -> buy for min(own cash, bot equity x max_position_pct,
     real free USDT); signal 0 and own coins exist -> sell the bot's OWN coins.
   - daily loss limit relative to the bot's equity: buys are forbidden until the end of the UTC day.
4. Bot logs: logs/<mode>/<name>/trades.csv, equity.csv, events.log;
   state: state/<mode>/<name>/runner_state.json and ledger.json (the ledger).

Protection against a double buy: before an order a "pending order" is written to the bot's state
(the account balance and the sum of other bots' ledgers at that moment). If the order ended
with an error or the process crashed, on the next step the trade is restored from the balance change
minus the changes of other bots.
"""

import csv
import json
import time
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from bot.config import PROJECT_ROOT, strategy_id
from bot.ledger import DUST, Ledger, reconcile

STATE_DIR = PROJECT_ROOT / "state"
LOG_DIR = PROJECT_ROOT / "logs"
TRADE_FIELDS = ["time", "mode", "bot", "pair", "strategy", "symbol", "side", "amount", "price",
                "cost", "fee", "order_id", "base_delta", "quote_delta", "bot_cash_after",
                "signal_candle", "reason"]
EQUITY_FIELDS = ["time", "equity_usdt", "cash_usdt", "positions", "account_equity_usdt"]


class MarketData:
    """Candles and time from the exchange's public API (no keys). The cache is the same data/<exchange>/."""

    def __init__(self, exchange, exchange_id: str, history_start: str, data_dir=None):
        self.exchange = exchange
        self.exchange_id = exchange_id
        self.history_start = history_start
        self.data_dir = data_dir
        self._now: int | None = None
        self._candles: dict[tuple, pd.DataFrame] = {}

    def reset(self) -> None:
        """Start of a new step: the exchange time and candles must be requested again."""
        self._now = None
        self._candles = {}

    def now_ms(self) -> int:
        """Exchange time (not the computer's): so that an unclosed candle is not taken for a closed one."""
        if self._now is None:
            self._now = int(self.exchange.fetch_time())
        return self._now

    def candles(self, symbol: str, timeframe: str) -> pd.DataFrame:
        from bot.data import load_candles, update_cache
        key = (symbol, timeframe)
        if key not in self._candles:  # several bots on one coin - one download per step
            update_cache(self.exchange, self.exchange_id, symbol, timeframe, self.history_start,
                         None, data_dir=self.data_dir, current_ms=self.now_ms())
            self._candles[key] = load_candles(self.exchange_id, symbol, timeframe,
                                              data_dir=self.data_dir)
        return self._candles[key]

    def daily(self, symbol: str) -> pd.DataFrame:
        return self.candles(symbol, "1d")

    def price(self, symbol: str) -> float:
        return float(self.exchange.fetch_ticker(symbol)["last"])


# ---------- paths, state, logs ----------

def bot_state_dir(mode: str, bot_name: str, state_dir=None) -> Path:
    return Path(state_dir or STATE_DIR) / mode / bot_name


def ledger_path(mode: str, bot_name: str, state_dir=None) -> Path:
    return bot_state_dir(mode, bot_name, state_dir) / "ledger.json"


def load_ledger(mode: str, bot: dict, state_dir=None) -> Ledger:
    return Ledger.load(ledger_path(mode, bot["name"], state_dir), bot["capital_usdt"])


def load_state(mode: str, bot_name: str, state_dir=None) -> dict:
    path = bot_state_dir(mode, bot_name, state_dir) / "runner_state.json"
    if not path.exists():
        return {"pairs": {}, "day": None, "day_start_equity": None, "buys_blocked_day": None,
                "pending": None}
    state = json.loads(path.read_text(encoding="utf-8"))
    state.setdefault("pending", None)
    return state


def save_state(state: dict, mode: str, bot_name: str, state_dir=None) -> None:
    path = bot_state_dir(mode, bot_name, state_dir) / "runner_state.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _append_csv(path: Path, fields: list[str], row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        with open(path, encoding="utf-8", newline="") as f:
            header = next(csv.reader(f), None)
        if header != fields:
            # the log format changed: do not spoil the old file, move it aside
            stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
            path.replace(path.with_name(f"{path.stem}.{stamp}.old{path.suffix}"))
    new = not path.exists()
    with open(path, "a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        if new:
            writer.writeheader()
        writer.writerow(row)


class Journal:
    """Bot log (logs/<mode>/<name>/) or the common account log (name=None: logs/<mode>/)."""

    def __init__(self, mode: str, name: str | None = None, log_dir=None, echo=print):
        self.mode = mode
        self.name = name
        self.dir = Path(log_dir or LOG_DIR) / mode / (name or "")
        self.echo = echo

    def event(self, text: str) -> None:
        tag = f"{self.mode}/{self.name}" if self.name else self.mode
        line = f"{datetime.now(UTC):%Y-%m-%d %H:%M:%S} UTC [{tag}] {text}"
        self.echo(line)
        self.dir.mkdir(parents=True, exist_ok=True)
        with open(self.dir / ("events.log" if self.name else "account.log"), "a",
                  encoding="utf-8") as f:
            f.write(line + "\n")

    def trade(self, row: dict) -> None:
        _append_csv(self.dir / "trades.csv", TRADE_FIELDS, row)

    def equity(self, time_str: str, ledger: Ledger, equity: float, account_equity: float) -> None:
        _append_csv(self.dir / "equity.csv", EQUITY_FIELDS, {
            "time": time_str, "equity_usdt": round(equity, 4), "cash_usdt": round(ledger.cash, 4),
            "positions": json.dumps({k: round(v, 8) for k, v in ledger.positions.items() if v > DUST}),
            "account_equity_usdt": round(account_equity, 4)})


# ---------- calculations ----------

def account_equity(balances: dict, prices: dict, quote: str = "USDT") -> float:
    """The whole account in USDT: USDT + coins (from prices) at the current price."""
    return float(balances.get(quote, 0.0) + sum(balances.get(b, 0.0) * p for b, p in prices.items()))


def compute_target(config: dict, pair: dict, market: MarketData) -> tuple[int, pd.Timestamp]:
    """Signal from the last closed candle: (0/1, open time of that candle)."""
    from bot.filters import compute_filter
    from bot.strategy import compute_signals

    strat = next(s for s in config["strategies"] if strategy_id(s) == pair["strategy"])
    if strat.get("sizing"):
        # second line of defence after validate_bots: the bot cannot handle partial positions (decision #35)
        raise ValueError(f"Strategy {pair['strategy']} with a sizing layer is for the backtest only")
    candles = market.candles(pair["symbol"], pair["timeframe"])
    if len(candles) < 2:
        raise ValueError(f"Too few candles for {pair['symbol']} {pair['timeframe']}")
    signals = compute_signals(strat["name"], candles, strat["params"])
    if strat.get("filter"):
        signals = signals * compute_filter(strat["filter"], candles, pair["timeframe"], market.daily)
    return int(signals.iloc[-1]), candles.index[-1]


def _others_totals(config: dict, mode: str, exclude: str, base: str, state_dir=None) -> tuple:
    """(coins of base, cash) in the ledgers of all OTHER bots from the config."""
    coins = cash = 0.0
    for other in config["runtime"]["bots"]:
        if other["name"] == exclude:
            continue
        path = ledger_path(mode, other["name"], state_dir)
        if path.exists():
            led = Ledger.load(path, other["capital_usdt"])
            coins += led.position(base)
            cash += led.cash
    return coins, cash


def _recover_pending(config, bot, mode, state, ledger, broker, journal, state_dir) -> None:
    """Pending order from the previous step: restore the trade from the account balance change
    minus the changes in other bots' ledgers."""
    p = state.get("pending")
    if not p:
        return
    snap = p.get("ledger_snapshot")
    if snap is not None and (abs(ledger.cash - snap["cash"]) > 1e-9
                             or abs(ledger.position(p["base"]) - snap["position"]) > DUST):
        # the ledger already changed after the mark - the trade was recorded, but the mark was not
        # removed in time (the process was interrupted). Do not apply again.
        journal.event(f"{p['pair']}: the trade is already recorded in the ledger, removing the old mark.")
        state["pending"] = None
        save_state(state, mode, bot["name"], state_dir)
        return
    balances = broker.balances()
    others_base, others_cash = _others_totals(config, mode, bot["name"], p["base"], state_dir)
    d_base = (balances.get(p["base"], 0.0) - p["real_base"]) - (others_base - p["others_base"])
    d_quote = (balances.get(p["quote"], 0.0) - p["real_quote"]) - (others_cash - p["others_cash"])
    executed = (p["side"] == "buy" and d_base > DUST) or (p["side"] == "sell" and d_base < -DUST)
    if executed:
        ledger.apply(p["base"], d_base, d_quote)
        ledger.save(ledger_path(mode, bot["name"], state_dir))
        journal.event(f"{p['pair']}: pending order {p['side']} restored from the balance: "
                      f"coins {d_base:+.8f}, USDT {d_quote:+.2f}. Check the trade on the exchange.")
    else:
        journal.event(f"{p['pair']}: pending order {p['side']} was not executed (the balance did not change).")
    state["pending"] = None
    save_state(state, mode, bot["name"], state_dir)


def run_bot_once(config: dict, bot: dict, *, mode: str, broker, market: MarketData,
                 state_dir=None, log_dir=None, echo=print) -> dict:
    """One step of one bot. Returns a short summary."""
    journal = Journal(mode, bot["name"], log_dir, echo)
    risk = config["risk"]
    quote = config["quote_currency"]
    name = bot["name"]
    max_pct = bot.get("max_position_pct", risk["max_position_pct"])
    summary = {"bot": name, "trades": [], "skipped": [], "errors": [], "stopped": False}

    state = load_state(mode, name, state_dir)
    lpath = ledger_path(mode, name, state_dir)
    ledger = Ledger.load(lpath, bot["capital_usdt"])
    if not lpath.exists():
        ledger.save(lpath)
        journal.event(f"New bot: capital {bot['capital_usdt']} {quote}")
    _recover_pending(config, bot, mode, state, ledger, broker, journal, state_dir)

    pairs = bot["pairs"]
    bases = [p["symbol"].split("/")[0] for p in pairs]
    prices = {b: market.price(p["symbol"]) for b, p in zip(bases, pairs)}
    equity = ledger.equity(prices)
    now = datetime.fromtimestamp(market.now_ms() / 1000, tz=UTC)
    today = now.strftime("%Y-%m-%d")

    # daily loss limit - relative to the bot's equity
    if state.get("day") != today or state.get("day_start_equity") is None:
        state["day"], state["day_start_equity"] = today, equity
    loss = 1 - equity / state["day_start_equity"] if state["day_start_equity"] else 0.0
    if loss >= risk["daily_loss_limit_pct"] and state.get("buys_blocked_day") != today:
        state["buys_blocked_day"] = today
        journal.event(f"Daily loss {loss:.1%} >= limit {risk['daily_loss_limit_pct']:.0%}: "
                      f"buys are forbidden until the end of the day (UTC).")
    buys_blocked = state.get("buys_blocked_day") == today

    for pair, base in zip(pairs, bases):
        key = f"{pair['strategy']}|{pair['symbol']}|{pair['timeframe']}"
        try:
            target, candle_time = compute_target(config, pair, market)
        except Exception as e:  # data/network errors for one coin must not stop other pairs
            summary["errors"].append(f"{key}: {e}")
            journal.event(f"{key}: signal calculation ERROR: {type(e).__name__}: {e}")
            continue
        candle_str = f"{candle_time:%Y-%m-%d %H:%M}"
        if state["pairs"].get(key, {}).get("last_candle") == candle_str:
            summary["skipped"].append(f"{name} {key}: candle {candle_str} already processed")
            continue

        min_cost = broker.min_cost(pair["symbol"])
        own_qty = ledger.position(base)
        holding = own_qty * prices[base] >= min_cost
        fill, reason = None, None
        try:
            if target == 1 and not holding:
                if buys_blocked:
                    reason = "buy skipped: daily loss limit"
                else:
                    real_free = broker.balances().get(quote, 0.0)
                    amount = min(ledger.cash, equity * max_pct, real_free)
                    if amount < min_cost:
                        reason = (f"buy skipped: available {amount:.2f} {quote} "
                                  f"(own {ledger.cash:.2f}, on the account {real_free:.2f}) < minimum {min_cost:.2f}")
                    else:
                        _mark_pending(config, bot, mode, state, key, "buy", base, quote, broker, state_dir,
                                      ledger)
                        fill = broker.buy(pair["symbol"], amount)
                        reason = "signal 1: uptrend"
            elif target == 0 and holding:
                real_qty = broker.balances().get(base, 0.0)
                qty = min(own_qty, real_qty)
                shortfall = qty < own_qty * (1 - 1e-6)
                if shortfall:
                    journal.event(f"{key}: WARNING: own {base} {own_qty:.8f}, but the account has only "
                                  f"{real_qty:.8f} (were the coins sold or transferred manually?). "
                                  f"Selling what exists, writing the remainder off the ledger.")
                if qty * prices[base] < min_cost:
                    # nothing to sell (below the exchange minimum): otherwise the bot would get stuck with an error
                    ledger.positions[base] = 0.0
                    ledger.save(lpath)
                    reason = f"position written off: the account has {real_qty:.8f} {base}, nothing to sell"
                else:
                    _mark_pending(config, bot, mode, state, key, "sell", base, quote, broker, state_dir,
                                  ledger)
                    fill = broker.sell(pair["symbol"], qty)
                    reason = "signal 0: downtrend or the filter forbids"
                    if shortfall:
                        reason += "; remainder written off (the account had fewer coins)"
            else:
                reason = f"no trade: signal {target}, own position {'exists' if holding else 'absent'}"
        except Exception as e:  # BrokerError or network during the order
            summary["errors"].append(f"{key}: {e}")
            journal.event(f"{key}: order ERROR: {type(e).__name__}: {e}. On the next step the bot "
                          f"will check the balance and restore the trade if needed.")
            # do not touch the other pairs in this step: there is one "pending order" mark per bot,
            # and a new trade would overwrite it (decision #25, review)
            break

        if fill is not None:
            base_delta, quote_delta = fill.deltas()
            ledger.apply(base, base_delta, quote_delta)
            if fill.side == "sell" and reason.endswith("remainder written off (the account had fewer coins)"):
                ledger.positions[base] = 0.0  # sold everything there was; the missing part is written off
            ledger.save(lpath)          # first the ledger...
            state["pending"] = None     # ...immediately remove the mark and save the state -
            state["pairs"][key] = {"last_candle": candle_str, "last_signal": target}
            save_state(state, mode, name, state_dir)  # before the logs, which may fail
            row = {"time": f"{now:%Y-%m-%d %H:%M:%S}", "mode": mode, "bot": name, "pair": key,
                   "strategy": pair["strategy"], "symbol": pair["symbol"], "side": fill.side,
                   "amount": round(fill.amount, 8), "price": round(fill.price, 8),
                   "cost": round(fill.cost, 8), "fee": round(fill.fee, 8), "order_id": fill.order_id,
                   "base_delta": round(base_delta, 8), "quote_delta": round(quote_delta, 8),
                   "bot_cash_after": round(ledger.cash, 4), "signal_candle": candle_str,
                   "reason": reason}
            summary["trades"].append(row)
            try:
                journal.trade(row)
            except OSError as e:  # for example trades.csv is open in Excel - the trade is already in the ledger
                summary["errors"].append(f"{key}: trade log not written: {e}")
                echo(f"WARNING: the trade was executed and recorded in the ledger, but trades.csv was not "
                     f"written ({e}). Trade data: {row}")
            journal.event(f"{key}: {fill.side.upper()} {fill.amount:.6f} {base} at {fill.price:.2f} "
                          f"({fill.cost:.2f} {quote}, fee {fill.fee:.4f}) - {reason}")
        else:
            journal.event(f"{key}: candle {candle_str}, {reason}")
        state["pairs"][key] = {"last_candle": candle_str, "last_signal": target}
        save_state(state, mode, name, state_dir)

    equity = ledger.equity(prices)
    balances = broker.balances()
    journal.equity(f"{now:%Y-%m-%d %H:%M:%S}", ledger, equity,
                   account_equity(balances, prices, quote))
    summary["equity"] = equity
    summary["cash"] = ledger.cash
    summary["positions"] = {k: v for k, v in ledger.positions.items() if v > DUST}
    save_state(state, mode, name, state_dir)
    return summary


def _mark_pending(config, bot, mode, state, key, side, base, quote, broker, state_dir,
                  ledger: Ledger) -> None:
    """Before an order: remember the account balance, other bots' ledgers and a snapshot of its own
    ledger (protection against a double trade and against being applied twice)."""
    balances = broker.balances()
    others_base, others_cash = _others_totals(config, mode, bot["name"], base, state_dir)
    state["pending"] = {"pair": key, "side": side, "base": base, "quote": quote,
                        "real_base": balances.get(base, 0.0), "real_quote": balances.get(quote, 0.0),
                        "others_base": others_base, "others_cash": others_cash,
                        "ledger_snapshot": {"cash": ledger.cash, "position": ledger.position(base)},
                        "time": datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")}
    save_state(state, mode, bot["name"], state_dir)


def run_once(config: dict, *, mode: str, broker, market: MarketData, bots: list[dict],
             state_dir=None, log_dir=None, echo=print) -> dict:
    """One step of all given bots in turn. Returns {name: summary} and common fields."""
    account = Journal(mode, None, log_dir, echo)
    stop_root = PROJECT_ROOT if state_dir is None else Path(state_dir)
    stop_file = stop_root / config["risk"]["stop_file"]
    result: dict = {"stopped": False, "bots": {}, "warnings": []}
    if stop_file.exists():
        account.event(f"File {stop_file.name} found: emergency stop, doing nothing.")
        result["stopped"] = True
        return result

    market.reset()
    quote = config["quote_currency"]
    # reconciliation of all ledgers from the config with the real account
    ledgers = {b["name"]: load_ledger(mode, b, state_dir) for b in config["runtime"]["bots"]
               if ledger_path(mode, b["name"], state_dir).exists()}
    warnings = reconcile(ledgers, broker.balances(), quote)
    for w in warnings:
        account.event(f"RECONCILIATION: {w}. Buys are limited by the real balance.")
    result["warnings"] = warnings

    for bot in bots:
        bot_stop = stop_root / f"{config['risk']['stop_file']}.{bot['name']}"
        if bot_stop.exists():
            Journal(mode, bot["name"], log_dir, echo).event(
                f"File {bot_stop.name} found: the bot is paused.")
            result["bots"][bot["name"]] = {"bot": bot["name"], "stopped": True, "trades": [],
                                           "skipped": [], "errors": []}
            continue
        lock = None
        try:
            lock = _acquire_lock(mode, bot["name"], state_dir)
            if lock is None:
                Journal(mode, bot["name"], log_dir, echo).event(
                    "The bot is already running in another process (a .lock lock exists) - step skipped.")
                result["bots"][bot["name"]] = {"bot": bot["name"], "stopped": False, "busy": True,
                                               "trades": [], "skipped": [], "errors": []}
                continue
            result["bots"][bot["name"]] = run_bot_once(
                config, bot, mode=mode, broker=broker, market=market, state_dir=state_dir,
                log_dir=log_dir, echo=echo)
        except Exception as e:  # one bot must not stop the others
            Journal(mode, bot["name"], log_dir, echo).event(f"Step ERROR: {type(e).__name__}: {e}")
            result["bots"][bot["name"]] = {"bot": bot["name"], "stopped": False, "trades": [],
                                           "skipped": [], "errors": [str(e)]}
        finally:
            if lock is not None:
                _release_lock(lock)
    return result


LOCK_STALE_SECONDS = 30 * 60  # a step lasts seconds; a lock older than 30 minutes belongs to a crashed process


def _acquire_lock(mode: str, bot_name: str, state_dir=None) -> Path | None:
    """Bot lock: one process per bot. Returns the lock path, or None if the bot is busy.
    A lock from a crashed process (older than LOCK_STALE_SECONDS) is taken over."""
    import os
    path = bot_state_dir(mode, bot_name, state_dir) / ".lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(f"pid={os.getpid()} time={time.time():.0f}")
            return path
        except FileExistsError:
            try:
                age = time.time() - path.stat().st_mtime
            except FileNotFoundError:
                continue  # the lock was just released - try again
            if age < LOCK_STALE_SECONDS:
                return None
            path.unlink(missing_ok=True)  # the old lock of a crashed process
    return None


def _release_lock(path: Path) -> None:
    Path(path).unlink(missing_ok=True)


def run_loop(make_step, poll_seconds: int, echo=print) -> None:
    """Repeats the step every poll_seconds seconds. Stop - Ctrl+C or the STOP file."""
    echo(f"Bots started, checking every {poll_seconds} s. Stop: Ctrl+C or the STOP file "
         f"(one bot: STOP.<name>).")
    while True:
        try:
            make_step()
        except KeyboardInterrupt:
            raise
        except Exception as e:  # the network went down etc. - do not crash, try on the next step
            echo(f"Step ERROR: {type(e).__name__}: {e}")
        time.sleep(poll_seconds)
