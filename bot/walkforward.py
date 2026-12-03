"""Walk-forward with parameter selection (decisions #18 and #21).

Scheme (rolling window):
  [train: train_days][test: test_days]
                [train: train_days][test: test_days]
                               ...
At each step:
  1) on the train segment we pick the best parameter combination by the metric (Sharpe);
  2) we look at how THIS combination did on the next test segment;
  3) we shift by test_days.
The test segments are stitched into one curve "as if every half year we
re-selected the parameters". We compare it with the fixed parameters from the config
("textbook") and with buy & hold over the same segments.

Each combination is run ONCE over the whole history (signals are causal, no future data),
and the segments are slices of that run (as in bot.backtest.segment_metrics).

Known simplifications (see the review):
- Switching the combination at a step boundary is free: the position of the new combination is "inherited" without
  a fee. A bias in favor of the selection, about 0.15-0.3% of capital per switch.
- On the first step the training includes indicator warm-up: long periods are slightly underestimated.
- Windows are counted in candles, not by calendar: gaps in the 2017-2019 data (1h/4h) slightly
  shift the step boundaries.
- The "fixed parameters" (baseline) were chosen by a human who saw the whole history, so they are
  NOT out-of-sample. The fair comparison: selection against buy & hold.
"""

import itertools
from dataclasses import dataclass
from datetime import UTC

import numpy as np
import pandas as pd

from bot.backtest import YEAR_MS, max_drawdown_pct, segment_metrics, sharpe_ratio, simulate
from bot.data import timeframe_to_ms
from bot.strategy import compute_signals

METRICS = ("sharpe", "return_pct")


@dataclass
class Combo:
    params: dict
    filter: dict | None

    def key(self) -> str:
        """Short label: fast=20 slow=50 filter.period=200."""
        parts = [f"{k}={v}" for k, v in sorted(self.params.items())]
        if self.filter:
            parts += [f"filter.{k}={v}" for k, v in sorted(self.filter.get("params", {}).items())]
        return " ".join(parts) or "—"


@dataclass
class WalkForwardResult:
    folds: pd.DataFrame        # one row per step
    summary: dict              # result over the stitched test segments
    curves: dict               # "chosen" / "baseline" / "buy_hold" -> pd.Series (stitched curve)
    choice_counts: dict        # how often each combination was chosen


def expand_grid(base_params: dict, base_filter: dict | None, grid: dict) -> list[Combo]:
    """All grid combinations. Grid keys: a strategy parameter name or 'filter.<parameter>'.
    Parameters that are not in the grid are taken from base_params / base_filter."""
    if not grid:
        raise ValueError("The parameter grid is empty")
    for key, values in grid.items():
        if not isinstance(values, list) or not values:
            raise ValueError(f"grid.{key} must be a non-empty list")
        if key.startswith("filter.") and not base_filter:
            raise ValueError(f"grid.{key}: the strategy has no filter")
    keys = list(grid)
    combos = []
    for values in itertools.product(*(grid[k] for k in keys)):
        params = dict(base_params)
        flt = None if base_filter is None else {
            "name": base_filter["name"], "params": dict(base_filter.get("params", {}))}
        for key, value in zip(keys, values):
            if key.startswith("filter."):
                assert flt is not None  # checked above: filter.* keys need a filter
                flt["params"][key[len("filter."):]] = value
            else:
                params[key] = value
        combos.append(Combo(params, flt))
    return combos


def fold_ranges(index: pd.DatetimeIndex, timeframe: str, train_days: int,
                test_days: int) -> list[tuple[int, int, int, int]]:
    """[(train_start, train_end, test_start, test_end)] as candle indices, test_start = train_end.
    Segments by number of candles: train_days and test_days are converted to timeframe candles."""
    step = timeframe_to_ms(timeframe)
    for name, days in (("train_days", train_days), ("test_days", test_days)):
        if isinstance(days, bool) or not isinstance(days, int) or days < 1:
            raise ValueError(f"{name} must be an integer >= 1, got {days!r}")
    train_len = max(2, train_days * 86_400_000 // step)
    test_len = max(1, test_days * 86_400_000 // step)
    n = len(index)
    folds = []
    start = 0
    while start + train_len + test_len <= n:
        folds.append((start, start + train_len, start + train_len, start + train_len + test_len))
        start += test_len
    if not folds:
        raise ValueError(f"Not enough data: at least {train_len + test_len} candles are needed, got {n}")
    return folds


def _stitch(sims: list, ranges: list[tuple[int, int]], series: str, capital: float) -> pd.Series:
    """Stitches segments of different runs into one curve, starting from capital."""
    values, times = [capital], []
    for sim, (s, e) in zip(sims, ranges):
        curve = getattr(sim, series)
        base = sim.initial_capital if s == 0 else curve.iloc[s - 1]
        chunk = curve.iloc[s:e].to_numpy() / base * values[-1]
        values.extend(chunk)
        times.extend(curve.index[s:e])
    return pd.Series(values[1:], index=pd.DatetimeIndex(times))


def _curve_stats(curve: pd.Series, capital: float, timeframe: str) -> dict:
    arr = np.concatenate([[capital], curve.to_numpy()])
    total = arr[-1] / arr[0] - 1
    years = len(curve) * timeframe_to_ms(timeframe) / YEAR_MS
    return {
        "return_pct": total * 100,
        "cagr_pct": ((1 + total) ** (1 / years) - 1) * 100 if years > 0 and total > -1 else -100.0,
        "max_dd_pct": max_drawdown_pct(arr),
        "sharpe": sharpe_ratio(arr, YEAR_MS / timeframe_to_ms(timeframe)),
    }


def run_walkforward(candles: pd.DataFrame, strategy: str, base_params: dict,
                    base_filter: dict | None, grid: dict, *, timeframe: str,
                    initial_capital: float, fee_rate: float, slippage_rate: float,
                    train_days: int, test_days: int, metric: str = "sharpe",
                    load_daily=None, sizing: dict | None = None) -> WalkForwardResult:
    """sizing - position size layer (decision #35): the same for all grid combinations
    (not part of the grid), target weight = signal x layer weight."""
    if metric not in METRICS:
        raise ValueError(f"metric must be one of {METRICS}, got {metric!r}")
    from bot.filters import compute_filter

    sizing_weights, threshold = None, 0.0
    if sizing:
        from bot.sizing import compute_sizing
        sizing_weights, threshold = compute_sizing(sizing, candles, timeframe)  # once

    def run(combo: Combo):
        signals = compute_signals(strategy, candles, combo.params)
        if combo.filter:
            signals = signals * compute_filter(combo.filter, candles, timeframe, load_daily)
        target = signals if sizing_weights is None else signals.astype(float) * sizing_weights
        return simulate(candles, target, initial_capital=initial_capital,
                        fee_rate=fee_rate, slippage_rate=slippage_rate,
                        rebalance_threshold=threshold)

    combos = expand_grid(base_params, base_filter, grid)
    baseline = Combo(dict(base_params), None if base_filter is None else
                     {"name": base_filter["name"], "params": dict(base_filter.get("params", {}))})
    sims = [run(c) for c in combos]
    baseline_sim = next((s for c, s in zip(combos, sims) if c.key() == baseline.key()), None)
    if baseline_sim is None:
        baseline_sim = run(baseline)

    folds = fold_ranges(candles.index, timeframe, train_days, test_days)
    rows, chosen_sims, test_ranges = [], [], []
    for tr_s, tr_e, te_s, te_e in folds:
        scores = [segment_metrics(sim, tr_s, tr_e, timeframe)[metric] for sim in sims]
        best = int(np.argmax(scores))  # on a tie, the first combination in the grid
        chosen = segment_metrics(sims[best], te_s, te_e, timeframe)
        base_m = segment_metrics(baseline_sim, te_s, te_e, timeframe)
        rows.append({
            "train_start": candles.index[tr_s], "train_end": candles.index[tr_e - 1],
            "test_start": candles.index[te_s], "test_end": candles.index[te_e - 1],
            "chosen": combos[best].key(), "train_score": scores[best],
            "chosen_return_pct": chosen["return_pct"], "baseline_return_pct": base_m["return_pct"],
            "buy_hold_pct": chosen["buy_hold_pct"],
            "chosen_max_dd_pct": chosen["max_dd_pct"], "baseline_max_dd_pct": base_m["max_dd_pct"],
        })
        chosen_sims.append(sims[best])
        test_ranges.append((te_s, te_e))

    curves = {
        "chosen": _stitch(chosen_sims, test_ranges, "equity", initial_capital),
        "baseline": _stitch([baseline_sim] * len(test_ranges), test_ranges, "equity", initial_capital),
        "buy_hold": _stitch([baseline_sim] * len(test_ranges), test_ranges, "buy_hold", initial_capital),
    }
    table = pd.DataFrame(rows)
    summary = {
        "folds": len(folds),
        "combos": len(combos),
        "period_start": table["test_start"].iloc[0],
        "period_end": table["test_end"].iloc[-1],
        **{f"{name}_{k}": v for name, curve in curves.items()
           for k, v in _curve_stats(curve, initial_capital, timeframe).items()},
        "chosen_beat_baseline_folds_pct":
            float((table["chosen_return_pct"] > table["baseline_return_pct"]).mean() * 100),
        "baseline_beat_bh_folds_pct":
            float((table["baseline_return_pct"] > table["buy_hold_pct"]).mean() * 100),
    }
    counts = table["chosen"].value_counts().to_dict()
    return WalkForwardResult(folds=table, summary=summary, curves=curves, choice_counts=counts)


# ---------- journal ----------

WF_FIELDS = [
    "run_time", "git_commit", "strategy", "params", "grid", "symbol", "timeframe", "data_source",
    "train_days", "test_days", "metric", "folds", "combos", "period_start", "period_end",
    "chosen_return_pct", "chosen_cagr_pct", "chosen_max_dd_pct", "chosen_sharpe",
    "baseline_return_pct", "baseline_cagr_pct", "baseline_max_dd_pct", "baseline_sharpe",
    "buy_hold_return_pct", "buy_hold_cagr_pct", "buy_hold_max_dd_pct", "buy_hold_sharpe",
    "chosen_beat_baseline_folds_pct", "baseline_beat_bh_folds_pct",
]


def save_walkforward(result: WalkForwardResult, meta: dict, *, results_dir=None,
                     reports_dir=None, plot: bool = True):
    """A row in results/walkforward.csv + a reports/runs/<...>_wf/ folder (folds.csv, params.json,
    equity.png). meta: strategy, params, grid, symbol, timeframe, data_source, train_days,
    test_days, metric."""
    import csv
    import json
    from datetime import datetime
    from pathlib import Path

    from bot import runs

    results_dir = Path(results_dir or runs.RESULTS_DIR)
    reports_dir = Path(reports_dir or runs.REPORTS_DIR)
    log = results_dir / "walkforward.csv"
    if log.exists():
        with open(log, encoding="utf-8", newline="") as f:
            if next(csv.reader(f), None) != WF_FIELDS:
                raise ValueError(f"Columns of {log} do not match the expected ones. The journal was not changed.")

    now = datetime.now(UTC)
    s = result.summary
    row = {
        "run_time": now.strftime("%Y-%m-%d %H:%M:%S"),
        "git_commit": runs.git_commit(),
        "strategy": meta["strategy"],
        "params": json.dumps(meta["params"], sort_keys=True),
        "grid": json.dumps(meta["grid"], sort_keys=True),
        "symbol": meta["symbol"], "timeframe": meta["timeframe"],
        "data_source": meta["data_source"], "train_days": meta["train_days"],
        "test_days": meta["test_days"], "metric": meta["metric"],
        "folds": s["folds"], "combos": s["combos"],
        "period_start": f"{s['period_start']:%Y-%m-%d}", "period_end": f"{s['period_end']:%Y-%m-%d}",
        **{k: round(float(s[k]), 4) for k in WF_FIELDS[15:]},
    }
    results_dir.mkdir(parents=True, exist_ok=True)
    new_file = not log.exists()
    with open(log, "a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=WF_FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerow(row)

    base = reports_dir / (f"{now:%Y%m%d_%H%M%S}_{meta['strategy']}_"
                          f"{meta['symbol'].replace('/', '-')}_{meta['timeframe']}_wf")
    run_dir, suffix = base, 1
    while run_dir.exists():
        suffix += 1
        run_dir = Path(f"{base}_{suffix}")
    run_dir.mkdir(parents=True)
    result.folds.to_csv(run_dir / "folds.csv", index=False)
    (run_dir / "params.json").write_text(
        json.dumps({**meta, **row, "choice_counts": result.choice_counts},
                   ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    if plot:
        _plot(result, meta, run_dir / "equity.png")
    return run_dir


def _plot(result: WalkForwardResult, meta: dict, path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(12, 6))
    labels = {"chosen": "Walk-forward (parameters are selected)",
              "baseline": "Fixed parameters from the config", "buy_hold": "Buy & hold"}
    for name, curve in result.curves.items():
        ax.plot(curve.index, curve.to_numpy(), label=labels[name], lw=1.2)
    for t in result.folds["test_start"]:
        ax.axvline(t, color="gray", lw=0.4, alpha=0.4)
    ax.set_yscale("log")
    ax.set_title(f"Walk-forward: {meta['strategy']} | {meta['symbol']} {meta['timeframe']} | "
                 f"{meta['data_source']} | train {meta['train_days']} days, step {meta['test_days']} days")
    ax.set_ylabel("Capital, USDT (log scale)")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
