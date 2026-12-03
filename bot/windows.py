"""Check on random windows (decision #18).

We take one run of the strategy over the whole history and look at many random
CONTINUOUS segments of equal length (for example, 1 year each): what the return
of the strategy and of buy & hold is in each window. This shows how much the result depends
on a lucky start date.

The windows overlap, so 200 windows are not 200 independent checks: this is an estimate
of robustness, not an exact probability.

Analysis journal: results/windows.csv (one row per analysis, append only).
"""

import csv
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from bot.backtest import segment_metrics, split_index
from bot.data import timeframe_to_ms

WINDOW_FIELDS = [
    "run_time", "git_commit", "strategy", "params", "symbol", "timeframe", "data_source",
    "part", "window_days", "count", "seed", "range_start", "range_end",
    "beat_bh_pct", "positive_pct", "median_return_pct", "median_bh_pct",
    "worst_return_pct", "worst_bh_pct", "best_return_pct", "best_bh_pct",
    "median_dd_pct", "median_bh_dd_pct", "worst_dd_pct", "worst_bh_dd_pct",
]


def window_length(window_days: int, timeframe: str) -> int:
    """Number of candles in a window of the given length in days."""
    if isinstance(window_days, bool) or not isinstance(window_days, int) or window_days < 1:
        raise ValueError(f"window_days must be an integer >= 1, got {window_days!r}")
    return max(1, int(window_days * 86_400_000 // timeframe_to_ms(timeframe)))


def part_range(n: int, part: str, train_ratio: float) -> tuple[int, int]:
    """Candle range the windows are drawn from: all - the whole history, test - the test part."""
    if part == "all":
        return 0, n
    if part == "test":
        return split_index(n, train_ratio), n
    raise ValueError(f"part must be 'all' or 'test', got {part!r}")


def random_windows(range_start: int, range_end: int, length: int, count: int,
                   seed: int) -> list[tuple[int, int]]:
    """count random windows [s, s+length) inside [range_start, range_end). Repeatable by seed."""
    if count < 1:
        raise ValueError("count must be >= 1")
    last_start = range_end - length
    if last_start < range_start:
        raise ValueError(f"The window ({length} candles) is longer than the range ({range_end - range_start} candles)")
    rng = np.random.default_rng(seed)
    starts = rng.integers(range_start, last_start + 1, size=count)
    return [(int(s), int(s) + length) for s in starts]


def window_table(sim, windows: list[tuple[int, int]], timeframe: str) -> pd.DataFrame:
    rows = []
    for start, end in windows:
        m = segment_metrics(sim, start, end, timeframe)
        rows.append({"start": m["start"], "end": m["end"],
                     "return_pct": m["return_pct"], "buy_hold_pct": m["buy_hold_pct"],
                     "max_dd_pct": m["max_dd_pct"], "bh_max_dd_pct": m["bh_max_dd_pct"]})
    return pd.DataFrame(rows)


def summarize(table: pd.DataFrame) -> dict:
    if table.empty:
        raise ValueError("No windows to summarize")
    r, b = table["return_pct"], table["buy_hold_pct"]
    return {
        "beat_bh_pct": float((r > b).mean() * 100),
        "positive_pct": float((r > 0).mean() * 100),
        "median_return_pct": float(r.median()),
        "median_bh_pct": float(b.median()),
        "worst_return_pct": float(r.min()),
        "worst_bh_pct": float(b.min()),
        "best_return_pct": float(r.max()),
        "best_bh_pct": float(b.max()),
        "median_dd_pct": float(table["max_dd_pct"].median()),
        "median_bh_dd_pct": float(table["bh_max_dd_pct"].median()),
        "worst_dd_pct": float(table["max_dd_pct"].min()),
        "worst_bh_dd_pct": float(table["bh_max_dd_pct"].min()),
    }


def save_windows(summary: dict, table: pd.DataFrame, meta: dict, *,
                 results_dir: Path | None = None, reports_dir: Path | None = None) -> Path:
    """Appends a row to results/windows.csv and saves all windows to reports/runs/<...>_windows/."""
    from bot import runs

    results_dir = Path(results_dir or runs.RESULTS_DIR)
    reports_dir = Path(reports_dir or runs.REPORTS_DIR)
    log = results_dir / "windows.csv"
    if log.exists():
        with open(log, encoding="utf-8", newline="") as f:
            if next(csv.reader(f), None) != WINDOW_FIELDS:
                raise ValueError(f"Columns of {log} do not match the expected ones. The journal was not changed.")

    now = datetime.now(UTC)
    row = {
        "run_time": now.strftime("%Y-%m-%d %H:%M:%S"),
        "git_commit": runs.git_commit(),
        "strategy": meta["strategy"],
        "params": json.dumps(meta["params"], sort_keys=True),
        "symbol": meta["symbol"], "timeframe": meta["timeframe"],
        "data_source": meta["data_source"], "part": meta["part"],
        "window_days": meta["window_days"], "count": meta["count"], "seed": meta["seed"],
        "range_start": meta["range_start"], "range_end": meta["range_end"],
        **{k: round(v, 4) for k, v in summary.items()},
    }
    results_dir.mkdir(parents=True, exist_ok=True)
    new_file = not log.exists()
    with open(log, "a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=WINDOW_FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerow(row)

    run_dir = reports_dir / (f"{now:%Y%m%d_%H%M%S}_{meta['strategy']}_"
                             f"{meta['symbol'].replace('/', '-')}_{meta['timeframe']}_windows")
    suffix = 1
    base = run_dir
    while run_dir.exists():
        suffix += 1
        run_dir = Path(f"{base}_{suffix}")
    run_dir.mkdir(parents=True)
    table.to_csv(run_dir / "windows.csv", index=False)
    (run_dir / "params.json").write_text(json.dumps({**meta, **row}, ensure_ascii=False, indent=2,
                                                    default=str), encoding="utf-8")
    return run_dir
