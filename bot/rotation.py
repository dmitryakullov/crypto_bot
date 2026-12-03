"""Rotation between two coins by relative strength (decision #38, passport docs/strategies/rotation.md).

We hold one of two coins (A is the base one, usually BTC; B is the second, usually ETH) or USDT.
- Coin momentum at candle i: close_i / close_{i-L} - 1, L = lookback_days in candles (no future data).
- The leader is the coin with the higher momentum; on a tie, the one we hold (from USDT, A).
- cash_filter: hold the leader only if its momentum > 0, otherwise USDT ("dual momentum").
- Warm-up (momentum not yet computed) - USDT.

Execution as in bot/backtest.py: decision on closed candle i, trade at the open of candle i+1, 100% of capital.
- Entry from USDT / exit to USDT - via the USDT pairs: fee fee_rate and slippage slippage_rate.
- Switching A<->B with direct_switch=True is ONE trade via the cross pair (B/A, e.g. ETH/BTC):
  one fee and one slippage, rate = open_B / open_A (synthetic cross from the USDT pairs).
  With direct_switch=False - sell and buy via USDT: two fees and two slippages.
- A trade (a row of trades) is a holding period of one coin; switching A->B closes the A trade and opens B.
  entry_value / exit_value - value in USDT (for a direct switch the old exit_value = the new entry_value =
  new coin quantity x new open); pnl_pct = exit_value / entry_value - 1.

Backtest only: the live bot cannot do rotation.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from bot.backtest import (
    TRADE_COLUMNS,
    YEAR_MS,
    BacktestResult,
    Simulation,
    max_drawdown_pct,
    segment_metrics,
    sharpe_ratio,
    split_index,
    year_ranges,
)
from bot.data import timeframe_to_ms

CASH, ASSET_A, ASSET_B = 0, 1, 2
DAY_MS = 86_400_000
ROTATION_TRADE_COLUMNS = TRADE_COLUMNS + ["asset"]


@dataclass
class RotationResult:
    backtest: BacktestResult   # as for a regular backtest: journal, report, chart
    holding: pd.Series         # 0 = USDT, 1 = coin A, 2 = coin B (at candle close)
    n_switches: int            # A<->B switches
    benchmarks: dict           # part -> metrics of buy & hold B and 50/50
    time_share: dict           # part -> share of time in A, B, USDT (%)


# ---------- parameters and data ----------

def lookback_candles(lookback_days, timeframe: str) -> int:
    if isinstance(lookback_days, bool) or not isinstance(lookback_days, int) or lookback_days < 1:
        raise ValueError(f"rotation: lookback_days must be an integer >= 1, got {lookback_days!r}")
    step = timeframe_to_ms(timeframe)
    candles = lookback_days * DAY_MS // step
    if candles < 1:
        raise ValueError(f"rotation: a window of {lookback_days} days is shorter than one {timeframe} candle")
    return int(candles)


def align(a: pd.DataFrame, b: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Keeps only the candles both coins have (by open time)."""
    index = a.index.intersection(b.index).sort_values()
    if len(index) < 2:
        raise ValueError("rotation: the two coins have fewer than 2 common candles")
    return a.loc[index], b.loc[index]


# ---------- targets ----------

def targets(close_a: pd.Series, close_b: pd.Series, *, lookback: int, cash_filter: bool) -> pd.Series:
    """What to hold after candle i closes: CASH / ASSET_A / ASSET_B."""
    if not close_a.index.equals(close_b.index):
        raise ValueError("rotation: the indexes of the two coins do not match (align first)")
    if isinstance(lookback, bool) or not isinstance(lookback, int) or lookback < 1:
        raise ValueError(f"rotation: lookback must be an integer >= 1, got {lookback!r}")
    ca = close_a.to_numpy(dtype=float)
    cb = close_b.to_numpy(dtype=float)
    mom_a = np.full(len(ca), np.nan)
    mom_b = np.full(len(cb), np.nan)
    mom_a[lookback:] = ca[lookback:] / ca[:-lookback] - 1
    mom_b[lookback:] = cb[lookback:] / cb[:-lookback] - 1

    out = np.zeros(len(ca), dtype=int)
    held = CASH
    for i in range(len(ca)):
        if np.isnan(mom_a[i]) or np.isnan(mom_b[i]):
            held = CASH  # warm-up or a gap in the data
        else:
            if mom_a[i] > mom_b[i]:
                leader = ASSET_A
            elif mom_b[i] > mom_a[i]:
                leader = ASSET_B
            else:
                leader = held if held != CASH else ASSET_A
            mom = mom_a[i] if leader == ASSET_A else mom_b[i]
            held = CASH if cash_filter and mom <= 0 else leader
        out[i] = held
    return pd.Series(out, index=close_a.index)


# ---------- simulation ----------

def simulate_rotation(a: pd.DataFrame, b: pd.DataFrame, target: pd.Series, *,
                      initial_capital: float, fee_rate: float, slippage_rate: float,
                      direct_switch: bool = True) -> tuple[Simulation, np.ndarray, int]:
    """Returns (Simulation, what we hold at each candle close, number of A<->B switches)."""
    n = len(a)
    if n == 0:
        raise ValueError("No candles for the backtest")
    if not (a.index.equals(b.index) and target.index.equals(a.index)):
        raise ValueError("rotation: the candle and target indexes do not match")
    tgt = target.to_numpy()
    if not np.isin(tgt, [CASH, ASSET_A, ASSET_B]).all():
        raise ValueError("rotation: the target must be 0 (USDT), 1 (A) or 2 (B)")

    opens = {ASSET_A: a["open"].to_numpy(dtype=float), ASSET_B: b["open"].to_numpy(dtype=float)}
    closes = {ASSET_A: a["close"].to_numpy(dtype=float), ASSET_B: b["close"].to_numpy(dtype=float)}
    times = a.index

    cash, qty, state = float(initial_capital), 0.0, CASH
    equity = np.empty(n)
    holding = np.zeros(n, dtype=int)
    trades: list[dict] = []
    entry: dict | None = None
    orders = switches = 0

    def buy(asset: int, i: int, money: float) -> float:
        price = opens[asset][i] * (1 + slippage_rate)
        return (money - money * fee_rate) / price

    def sell(asset: int, i: int, amount: float) -> float:
        gross = amount * opens[asset][i] * (1 - slippage_rate)
        return gross - gross * fee_rate

    def close_trade(i: int, exit_price: float, exit_value: float) -> None:
        assert entry is not None, "a trade is closed only while one is open"
        trades.append({**entry, "exit_time": times[i], "exit_price": exit_price,
                       "exit_value": exit_value,
                       "pnl_pct": (exit_value / entry["entry_value"] - 1) * 100})

    for i in range(n):
        want = int(tgt[i - 1]) if i > 0 else CASH  # decision based on the previous closed candle
        if want != state:
            if state == CASH:
                qty = buy(want, i, cash)
                entry = {"entry_time": times[i], "entry_price": opens[want][i] * (1 + slippage_rate),
                         "entry_value": cash, "asset": want}
                cash = 0.0
                orders += 1
            elif want == CASH:
                cash = sell(state, i, qty)
                close_trade(i, opens[state][i] * (1 - slippage_rate), cash)
                qty, entry = 0.0, None
                orders += 1
            else:
                # coin switch A<->B
                if direct_switch:
                    # one trade at the cross rate open_new / open_old: one fee, one slippage
                    new_qty = (qty * opens[state][i] / opens[want][i]
                               * (1 - slippage_rate) * (1 - fee_rate))
                    orders += 1
                else:
                    new_qty = buy(want, i, sell(state, i, qty))
                    orders += 2
                value = new_qty * opens[want][i]  # value in USDT at the open of the new coin
                close_trade(i, opens[state][i], value)
                entry = {"entry_time": times[i], "entry_price": opens[want][i],
                         "entry_value": value, "asset": want}
                qty = new_qty
                switches += 1
            state = want
        equity[i] = cash + (qty * closes[state][i] if state != CASH else 0.0)
        holding[i] = state

    bh_qty = initial_capital * (1 - fee_rate) / (opens[ASSET_A][0] * (1 + slippage_rate))
    held = (holding != CASH)
    sim = Simulation(
        equity=pd.Series(equity, index=times),
        buy_hold=pd.Series(bh_qty * closes[ASSET_A], index=times),
        in_position=pd.Series(held.astype(int), index=times),
        trades=pd.DataFrame(trades, columns=ROTATION_TRADE_COLUMNS),
        open_trade=entry,
        initial_capital=float(initial_capital),
        weight=pd.Series(held.astype(float), index=times),
        orders=orders,
    )
    return sim, holding, switches


def _buy_hold_curve(candles: pd.DataFrame, capital: float, fee_rate: float,
                    slippage_rate: float) -> np.ndarray:
    qty = capital * (1 - fee_rate) / (candles["open"].iloc[0] * (1 + slippage_rate))
    return qty * candles["close"].to_numpy(dtype=float)


def _curve_metrics(curve: np.ndarray, initial: float, start: int, end: int, ppy: float) -> dict:
    base = initial if start == 0 else curve[start - 1]
    c = np.concatenate([[base], curve[start:end]])
    return {"return_pct": (c[-1] / c[0] - 1) * 100, "max_dd_pct": max_drawdown_pct(c),
            "sharpe": sharpe_ratio(c, ppy)}


# ---------- full run ----------

def run_rotation(a: pd.DataFrame, b: pd.DataFrame, *, timeframe: str, lookback_days: int,
                 cash_filter: bool, initial_capital: float, fee_rate: float, slippage_rate: float,
                 train_ratio: float, direct_switch: bool = True, delay: int = 0) -> RotationResult:
    if isinstance(delay, bool) or not isinstance(delay, int) or delay < 0:
        raise ValueError(f"delay must be an integer >= 0, got {delay!r}")
    if not isinstance(cash_filter, bool) or not isinstance(direct_switch, bool):
        raise ValueError("rotation: cash_filter and direct_switch must be true/false")
    a, b = align(a, b)
    target = targets(a["close"], b["close"], lookback=lookback_candles(lookback_days, timeframe),
                     cash_filter=cash_filter)
    if delay:
        target = target.shift(delay, fill_value=CASH).astype(int)
    sim, holding, switches = simulate_rotation(a, b, target, initial_capital=initial_capital,
                                               fee_rate=fee_rate, slippage_rate=slippage_rate,
                                               direct_switch=direct_switch)
    n = len(a)
    split = split_index(n, train_ratio)
    parts = {"full": (0, n), "train": (0, split), "test": (split, n)}
    segments = {k: segment_metrics(sim, s, e, timeframe) for k, (s, e) in parts.items()}
    years = [{"year": year, **segment_metrics(sim, s, e, timeframe)}
             for year, s, e in year_ranges(a.index)]

    ppy = YEAR_MS / timeframe_to_ms(timeframe)
    bh_b = _buy_hold_curve(b, initial_capital, fee_rate, slippage_rate)
    fifty = (_buy_hold_curve(a, initial_capital / 2, fee_rate, slippage_rate)
             + _buy_hold_curve(b, initial_capital / 2, fee_rate, slippage_rate))
    benchmarks, time_share = {}, {}
    for k, (s, e) in parts.items():
        benchmarks[k] = {"bh_b": _curve_metrics(bh_b, initial_capital, s, e, ppy),
                         "fifty": _curve_metrics(fifty, initial_capital, s, e, ppy)}
        h = holding[s:e]
        time_share[k] = {"a": float((h == ASSET_A).mean() * 100), "b": float((h == ASSET_B).mean() * 100),
                         "cash": float((h == CASH).mean() * 100)}

    result = BacktestResult(simulation=sim, signals=pd.Series((holding != CASH).astype(int), index=a.index),
                            weights=pd.Series((holding != CASH).astype(float), index=a.index),
                            sizing_weights=None, rebalance_threshold=0.0, segments=segments,
                            years=years, split_time=a.index[split])
    return RotationResult(backtest=result, holding=pd.Series(holding, index=a.index),
                          n_switches=switches, benchmarks=benchmarks, time_share=time_share)
