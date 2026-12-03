"""Backtester: runs a strategy over historical candles.

Rules (see CLAUDE.md, "Honest backtest"):
- a signal on a CLOSED candle i is executed at the OPEN price of candle i+1;
- every trade pays the fee fee_rate and slippage slippage_rate
  (we buy above the open and sell below it);
- in position = 100% of capital (decision #16), spot only: hold the coin or USDT;
  with a "position size" layer (decision #35) the target weight is 0..1: we add to or partly
  sell the position when the weight drifts from the target by more than the rebalance threshold;
- account value is computed at the close price of every candle.

One run over the whole history; the parts (train, test, years) are slices
of that run: a position at a part boundary carries over, as in real life.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from bot.data import timeframe_to_ms
from bot.strategy import compute_signals

YEAR_MS = 365 * 86_400_000  # crypto trades 24/7


@dataclass
class Simulation:
    equity: pd.Series      # strategy account value at each candle close
    buy_hold: pd.Series    # buy & hold account value at each candle close
    in_position: pd.Series  # 1 if we hold the coin at the candle close
    trades: pd.DataFrame   # closed trades
    open_trade: dict | None  # trade still open at the end of the data
    initial_capital: float
    weight: pd.Series | None = None  # share of capital in the coin at candle close (0..1)
    orders: int = 0        # total orders, including add-ons and partial sells


@dataclass
class BacktestResult:
    simulation: Simulation
    signals: pd.Series      # 0/1: strategy x filter (shifted by delay)
    weights: pd.Series      # target weight 0..1 that the backtester executed
    sizing_weights: pd.Series | None  # position size layer weights (without the signal) or None
    rebalance_threshold: float
    segments: dict          # "full" / "train" / "test" -> metrics
    years: list             # metrics by calendar year
    split_time: pd.Timestamp  # start of the test part


TRADE_COLUMNS = ["entry_time", "entry_price", "entry_value",
                 "exit_time", "exit_price", "exit_value", "pnl_pct"]


# ---------- simulation ----------

def simulate(candles: pd.DataFrame, signals: pd.Series, *, initial_capital: float,
             fee_rate: float, slippage_rate: float,
             rebalance_threshold: float = 0.0) -> Simulation:
    """signals - target share of capital in the coin after the candle closes: 0/1 (all or nothing)
    or fractional 0..1 (position size layer). For 0/1 the result is the same as "buy with everything /
    sell everything".

    A trade (a row of trades) goes from entry from zero to full exit. Add-ons and partial sells
    belong to it: entry_value is the total invested, exit_value is the total received
    from sells (after fees), pnl_pct = exit_value / entry_value - 1.
    """
    n = len(candles)
    if n == 0:
        raise ValueError("No candles for the backtest")
    if not signals.index.equals(candles.index):
        raise ValueError("The signals index does not match the candles index")
    target_w = signals.to_numpy(dtype=float)
    if not np.isfinite(target_w).all() or (target_w < 0).any() or (target_w > 1).any():
        raise ValueError("The target position weight must be a number from 0 to 1 (no leverage)")
    if (isinstance(rebalance_threshold, bool) or not isinstance(rebalance_threshold, (int, float))
            or not 0 <= rebalance_threshold < 1):
        raise ValueError(f"rebalance_threshold must be in [0, 1), got {rebalance_threshold!r}")

    opens = candles["open"].to_numpy(dtype=float)
    closes = candles["close"].to_numpy(dtype=float)
    times = candles.index

    cash, qty = float(initial_capital), 0.0
    equity = np.empty(n)
    held = np.zeros(n, dtype=int)
    weight = np.zeros(n)
    trades = []
    entry: dict | None = None  # open trade; entry_value is the total invested
    proceeds = 0.0      # received from partial sells inside the open trade
    orders = 0

    for i in range(n):
        target = target_w[i - 1] if i > 0 else 0.0  # decision based on the previous closed candle
        if target == 0 and qty > 0:
            # full exit
            assert entry is not None, "a coin position always has an open trade"
            price = opens[i] * (1 - slippage_rate)
            gross = qty * price
            cash += gross - gross * fee_rate
            proceeds += gross - gross * fee_rate
            trades.append({**entry, "exit_time": times[i], "exit_price": price,
                           "exit_value": proceeds,
                           "pnl_pct": (proceeds / entry["entry_value"] - 1) * 100})
            qty, entry, proceeds = 0.0, None, 0.0
            orders += 1
        elif target > 0:
            value = cash + qty * opens[i]                    # account value at the open
            current = qty * opens[i] / value if value > 0 else 0.0
            if qty == 0 or abs(target - current) > rebalance_threshold:
                diff = target * value - qty * opens[i]       # by how many USDT to change the position
                if diff > 0:
                    # buy (entry or add-on)
                    spend = min(diff, cash)
                    if spend > 0:
                        price = opens[i] * (1 + slippage_rate)
                        qty += (spend - spend * fee_rate) / price
                        cash -= spend
                        if entry is None:
                            entry = {"entry_time": times[i], "entry_price": price, "entry_value": 0.0}
                        entry["entry_value"] += spend
                        orders += 1
                elif diff < 0:
                    # partial sell (target > 0, so the coin stays)
                    sell_qty = min(qty, -diff / opens[i])
                    price = opens[i] * (1 - slippage_rate)
                    gross = sell_qty * price
                    cash += gross - gross * fee_rate
                    proceeds += gross - gross * fee_rate
                    qty -= sell_qty
                    orders += 1
        equity[i] = cash + qty * closes[i]
        held[i] = 1 if qty > 0 else 0
        weight[i] = qty * closes[i] / equity[i] if equity[i] > 0 else 0.0

    # buy & hold: buy at the open of the first candle with the same fee and slippage
    bh_qty = initial_capital * (1 - fee_rate) / (opens[0] * (1 + slippage_rate))

    return Simulation(
        equity=pd.Series(equity, index=times),
        buy_hold=pd.Series(bh_qty * closes, index=times),
        in_position=pd.Series(held, index=times),
        trades=pd.DataFrame(trades, columns=TRADE_COLUMNS),
        open_trade=entry,
        initial_capital=float(initial_capital),
        weight=pd.Series(weight, index=times),
        orders=orders,
    )


# ---------- metrics ----------

def max_drawdown_pct(curve: np.ndarray) -> float:
    """Largest drop from the peak in %, a negative number (or 0)."""
    peak = np.maximum.accumulate(curve)
    return float(((curve / peak) - 1).min() * 100)


def sharpe_ratio(curve: np.ndarray, periods_per_year: float) -> float:
    """Annualized Sharpe from candle returns (no risk-free rate)."""
    if len(curve) < 3:
        return 0.0
    returns = np.diff(curve) / curve[:-1]
    std = returns.std(ddof=1)
    if std == 0 or np.isnan(std):
        return 0.0
    return float(returns.mean() / std * np.sqrt(periods_per_year))


def segment_metrics(sim: Simulation, start: int, end: int, timeframe: str) -> dict:
    """Metrics of a run part: candles with indices [start, end)."""
    if not 0 <= start < end <= len(sim.equity):
        raise ValueError(f"Invalid part boundaries: {start}..{end}")
    step = timeframe_to_ms(timeframe)

    def curve(series):
        base = sim.initial_capital if start == 0 else series.iloc[start - 1]
        return np.concatenate([[base], series.iloc[start:end].to_numpy()])

    eq, bh = curve(sim.equity), curve(sim.buy_hold)
    t_start, t_end = sim.equity.index[start], sim.equity.index[end - 1]
    trades = sim.trades[(sim.trades["exit_time"] >= t_start) & (sim.trades["exit_time"] <= t_end)]
    years = (end - start) * step / YEAR_MS
    total = eq[-1] / eq[0] - 1

    return {
        "start": t_start,
        "end": t_end,
        "candles": end - start,
        "return_pct": total * 100,
        "cagr_pct": ((1 + total) ** (1 / years) - 1) * 100 if years > 0 and total > -1 else -100.0,
        "buy_hold_pct": (bh[-1] / bh[0] - 1) * 100,
        "max_dd_pct": max_drawdown_pct(eq),
        "bh_max_dd_pct": max_drawdown_pct(bh),
        "sharpe": sharpe_ratio(eq, YEAR_MS / step),
        "bh_sharpe": sharpe_ratio(bh, YEAR_MS / step),
        "n_trades": len(trades),
        "win_rate_pct": float((trades["pnl_pct"] > 0).mean() * 100) if len(trades) else 0.0,
        # average share of capital in the coin; for "all or nothing" = share of time in position
        "exposure_pct": float((sim.weight if sim.weight is not None else sim.in_position)
                              .iloc[start:end].mean() * 100),
    }


def split_index(n: int, train_ratio: float) -> int:
    """Index of the first candle of the test part. Both parts are non-empty."""
    if n < 2:
        raise ValueError("At least 2 candles are needed to split into parts")
    return min(max(int(n * train_ratio), 1), n - 1)


def year_ranges(index: pd.DatetimeIndex) -> list[tuple[int, int, int]]:
    """[(year, start, end)] - calendar year boundaries as candle indices."""
    years = index.year.to_numpy()
    ranges = []
    start = 0
    for i in range(1, len(years) + 1):
        if i == len(years) or years[i] != years[start]:
            ranges.append((int(years[start]), start, i))
            start = i
    return ranges


# ---------- full run ----------

def run_backtest(candles: pd.DataFrame, strategy: str, params: dict, *, timeframe: str,
                 initial_capital: float, fee_rate: float, slippage_rate: float,
                 train_ratio: float, filter: dict | None = None,
                 load_daily=None, delay: int = 0, sizing: dict | None = None) -> BacktestResult:
    """filter = {"name": ..., "params": {...}} - market regime filter (decision #19), optional.
    load_daily(symbol) -> daily candles, needed by filters that look at the daily chart.
    delay - stress test (decision #24): the signal is executed delay candles later.
    sizing = {"name": ..., "params": {...}} - position size layer (decision #35), optional:
    target weight = signal x layer weight."""
    if isinstance(delay, bool) or not isinstance(delay, int) or delay < 0:
        raise ValueError(f"delay must be an integer >= 0, got {delay!r}")
    signals = compute_signals(strategy, candles, params)
    if filter:
        from bot.filters import compute_filter
        signals = signals * compute_filter(filter, candles, timeframe, load_daily)
    sizing_weights, threshold = None, 0.0
    weights = signals.astype(float)
    if sizing:
        from bot.sizing import compute_sizing
        sizing_weights, threshold = compute_sizing(sizing, candles, timeframe)
        weights = weights * sizing_weights
    if delay:
        signals = signals.shift(delay, fill_value=0).astype(int)
        weights = weights.shift(delay, fill_value=0.0)
        if sizing_weights is not None:
            sizing_weights = sizing_weights.shift(delay, fill_value=0.0)
    sim = simulate(candles, weights, initial_capital=initial_capital,
                   fee_rate=fee_rate, slippage_rate=slippage_rate,
                   rebalance_threshold=threshold)
    n = len(candles)
    split = split_index(n, train_ratio)
    segments = {
        "full": segment_metrics(sim, 0, n, timeframe),
        "train": segment_metrics(sim, 0, split, timeframe),
        "test": segment_metrics(sim, split, n, timeframe),
    }
    years = [{"year": year, **segment_metrics(sim, s, e, timeframe)}
             for year, s, e in year_ranges(candles.index)]
    return BacktestResult(simulation=sim, signals=signals, weights=weights,
                          sizing_weights=sizing_weights, rebalance_threshold=threshold,
                          segments=segments, years=years, split_time=candles.index[split])
