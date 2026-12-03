"""Significance of a result (decision #24, step 3b): is it just chance?

1. Block bootstrap. We take the candle returns of the strategy and of buy & hold over a part of the history,
   many times assemble an "alternative history" of the same length from random pieces (blocks),
   and compute Sharpe. We get a range (5%-95%), not a single number. Blocks, not single
   candles, to preserve trends and periods of high volatility. The strategy and buy & hold
   are rebuilt with the SAME blocks (paired), so they can be compared fairly.

2. Random strategies. We take the strategy's real signals over a part of the history and randomly
   shuffle the "in position" and "out of position" periods (their lengths are kept). This gives
   strategies with the same number of trades and the same time in position, but with random
   entry moments. If the real strategy is not better than almost all random ones, its
   "edge" may be just luck.

Journal: results/significance.csv (one row per analysis, append only).
"""

import numpy as np
import pandas as pd

from bot.backtest import YEAR_MS, sharpe_ratio, simulate
from bot.data import timeframe_to_ms

SIGNIFICANCE_FIELDS = [
    "run_time", "git_commit", "strategy", "params", "symbol", "timeframe", "data_source",
    "part", "range_start", "range_end", "n", "block_days", "seed",
    "sharpe", "sharpe_p05", "sharpe_p50", "sharpe_p95",
    "bh_sharpe", "bh_sharpe_p05", "bh_sharpe_p95",
    "p_sharpe_above_bh", "excess_cagr_p05", "excess_cagr_p50", "excess_cagr_p95",
    "random_n", "entries", "sharpe_scratch", "return_pct", "return_percentile",
    "sharpe_percentile",
]

# with fewer entries than this, permutations give too few distinct variants,
# and the "better than random" percentile moves in big steps
MIN_ENTRIES_FOR_RANDOM = 8


def _segment_returns(series: pd.Series, start: int, end: int, base: float) -> np.ndarray:
    curve = np.concatenate([[base], series.iloc[start:end].to_numpy(dtype=float)])
    return np.diff(curve) / curve[:-1]


def block_bootstrap(sim, start: int, end: int, timeframe: str, *, n: int = 1000,
                    block_days: int = 30, seed: int = 42) -> dict:
    """Paired circular block bootstrap of strategy and buy & hold returns over candles [start, end)."""
    if n < 1:
        raise ValueError("n must be >= 1")
    if not 0 <= start < end <= len(sim.equity):
        raise ValueError(f"Invalid part boundaries: {start}..{end}")
    step = timeframe_to_ms(timeframe)
    ppy = YEAR_MS / step
    base_eq = sim.initial_capital if start == 0 else sim.equity.iloc[start - 1]
    base_bh = sim.initial_capital if start == 0 else sim.buy_hold.iloc[start - 1]
    r_s = _segment_returns(sim.equity, start, end, base_eq)
    r_b = _segment_returns(sim.buy_hold, start, end, base_bh)
    length = len(r_s)
    if length < 3:
        raise ValueError("Too few candles for the bootstrap")
    block = max(1, min(length, int(block_days * 86_400_000 // step)))

    rng = np.random.default_rng(seed)
    n_blocks = -(-length // block)  # round up
    sharpe_s, sharpe_b, excess = np.empty(n), np.empty(n), np.empty(n)
    years = length / ppy
    for k in range(n):
        starts = rng.integers(0, length, size=n_blocks)
        idx = ((starts[:, None] + np.arange(block)[None, :]) % length).ravel()[:length]
        rs, rb = r_s[idx], r_b[idx]
        sharpe_s[k] = _sharpe_from_returns(rs, ppy)
        sharpe_b[k] = _sharpe_from_returns(rb, ppy)
        growth_s, growth_b = np.prod(1 + rs), np.prod(1 + rb)
        excess[k] = (_cagr(growth_s, years) - _cagr(growth_b, years)) * 100

    def pct(a, q):
        return float(np.percentile(a, q))

    return {
        "n": n, "block_days": block_days, "seed": seed, "block_candles": block,
        "sharpe": _sharpe_from_returns(r_s, ppy),
        "sharpe_p05": pct(sharpe_s, 5), "sharpe_p50": pct(sharpe_s, 50), "sharpe_p95": pct(sharpe_s, 95),
        "bh_sharpe": _sharpe_from_returns(r_b, ppy),
        "bh_sharpe_p05": pct(sharpe_b, 5), "bh_sharpe_p95": pct(sharpe_b, 95),
        "p_sharpe_above_bh": float((sharpe_s > sharpe_b).mean() * 100),
        "excess_cagr_p05": pct(excess, 5), "excess_cagr_p50": pct(excess, 50),
        "excess_cagr_p95": pct(excess, 95),
    }


def _sharpe_from_returns(returns: np.ndarray, periods_per_year: float) -> float:
    curve = np.concatenate([[1.0], np.cumprod(1 + returns)])
    return sharpe_ratio(curve, periods_per_year)


def _cagr(growth: float, years: float) -> float:
    if years <= 0 or growth <= 0:
        return -1.0
    return growth ** (1 / years) - 1


def runs(signal: np.ndarray) -> list[tuple[int, int]]:
    """[(value, length)] of consecutive equal values: [1,1,0,1] -> [(1,2),(0,1),(1,1)]."""
    result: list[tuple[int, int]] = []
    for value in signal:
        if result and result[-1][0] == value:
            result[-1] = (value, result[-1][1] + 1)
        else:
            result.append((int(value), 1))
    return result


def shuffled_signal(signal: np.ndarray, rng) -> np.ndarray:
    """Random permutation: lengths of "in position" periods are shuffled among themselves,
    lengths of "out of position" periods among themselves; the alternation and the first value are kept.
    Result: the same number of entries and the same time in position, but different moments."""
    parts = runs(signal)
    ones = [length for value, length in parts if value == 1]
    zeros = [length for value, length in parts if value == 0]
    rng.shuffle(ones)
    rng.shuffle(zeros)
    out, i1, i0 = [], 0, 0
    for value, _ in parts:
        if value == 1:
            out.extend([1] * ones[i1])
            i1 += 1
        else:
            out.extend([0] * zeros[i0])
            i0 += 1
    return np.array(out, dtype=int)


def random_strategies(candles: pd.DataFrame, signals: pd.Series, start: int, end: int,
                      timeframe: str, *, initial_capital: float, fee_rate: float,
                      slippage_rate: float, n: int = 500, seed: int = 42,
                      sizing_weights: pd.Series | None = None,
                      rebalance_threshold: float = 0.0) -> dict:
    """Compare the real strategy with random ones over candles [start, end) (own run from scratch).

    sizing_weights - position size layer weights (decision #35): both the real and the random
    strategies get weight = own 0/1 signal x the same layer weights. Only the
    entry and exit moments are shuffled; the position size at each moment is the same."""
    if n < 1:
        raise ValueError("n must be >= 1")
    part = candles.iloc[start:end]
    real_sig = signals.iloc[start:end]
    if len(part) < 3:
        raise ValueError("Too few candles to compare with random strategies")
    ppy = YEAR_MS / timeframe_to_ms(timeframe)
    part_sizing = None if sizing_weights is None else sizing_weights.iloc[start:end]

    def stats(sig: pd.Series) -> tuple[float, float]:
        target = sig if part_sizing is None else sig.astype(float) * part_sizing
        sim = simulate(part, target, initial_capital=initial_capital, fee_rate=fee_rate,
                       slippage_rate=slippage_rate, rebalance_threshold=rebalance_threshold)
        curve = np.concatenate([[initial_capital], sim.equity.to_numpy()])
        return (curve[-1] / curve[0] - 1) * 100, sharpe_ratio(curve, ppy)

    real_ret, real_sharpe = stats(real_sig)
    rng = np.random.default_rng(seed)
    base = real_sig.to_numpy(dtype=int)
    entries = sum(1 for value, _ in runs(base) if value == 1)
    rets, sharpes = np.empty(n), np.empty(n)
    for k in range(n):
        rets[k], sharpes[k] = stats(pd.Series(shuffled_signal(base, rng), index=part.index))
    return {
        "random_n": n,
        "entries": entries,       # number of "in position" periods in the part (~ number of entries)
        "return_pct": real_ret,
        "sharpe": real_sharpe,    # real strategy, run FROM SCRATCH on the part (like the random ones)
        "return_percentile": float((rets < real_ret).mean() * 100),
        "sharpe_percentile": float((sharpes < real_sharpe).mean() * 100),
        "random_return_p50": float(np.median(rets)),
        "random_sharpe_p50": float(np.median(sharpes)),
    }


def save_significance(row: dict, *, results_dir=None) -> None:
    """Appends a row to results/significance.csv (the header is checked)."""
    import csv
    from pathlib import Path

    from bot import runs as runs_module

    results_dir = Path(results_dir or runs_module.RESULTS_DIR)
    log = results_dir / "significance.csv"
    if log.exists():
        with open(log, encoding="utf-8", newline="") as f:
            if next(csv.reader(f), None) != SIGNIFICANCE_FIELDS:
                raise ValueError(f"Columns of {log} do not match the expected ones. The journal was not changed.")
    results_dir.mkdir(parents=True, exist_ok=True)
    new_file = not log.exists()
    with open(log, "a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=SIGNIFICANCE_FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerow({k: row.get(k, "") for k in SIGNIFICANCE_FIELDS})
