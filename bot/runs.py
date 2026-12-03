"""Backtest run journal (decision #15).

- results/backtests.csv - one row per part (full/train/test) of every run.
  Append only, nothing is deleted. Stored in git.
- reports/runs/<run_id>/ - run details: params.json, trades.csv, years.csv,
  equity.png. Not in git, can be recreated from params.json and the commit.
- results/summary.md - summary "strategy x coin x timeframe" over the latest runs.
"""

import csv
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from bot.config import PROJECT_ROOT

RESULTS_DIR = PROJECT_ROOT / "results"
REPORTS_DIR = PROJECT_ROOT / "reports" / "runs"

FIELDS = [
    "run_id", "run_time", "git_commit", "strategy", "params", "symbol", "timeframe",
    "data_source", "start", "end", "segment", "seg_start", "seg_end", "candles",
    "initial_capital", "fee_rate", "slippage_rate", "train_ratio",
    "return_pct", "cagr_pct", "buy_hold_pct", "max_dd_pct", "bh_max_dd_pct",
    "sharpe", "bh_sharpe", "n_trades", "win_rate_pct", "exposure_pct",
]
SEGMENTS = ("full", "train", "test")


def git_commit() -> str:
    """Short hash of the current commit; '-dirty' if there are uncommitted changes."""
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=PROJECT_ROOT,
                             capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "bot", "configs"],
                               cwd=PROJECT_ROOT, capture_output=True, text=True,
                               check=True).stdout.strip()
        return f"{sha}-dirty" if dirty else sha
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def make_run_id(strategy: str, symbol: str, timeframe: str, data_source: str,
                now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    return f"{now:%Y%m%d_%H%M%S}_{strategy}_{symbol.replace('/', '-')}_{timeframe}_{data_source}"


def _fmt_time(ts) -> str:
    return pd.Timestamp(ts).strftime("%Y-%m-%d %H:%M")


def _round(value, digits=4):
    return round(float(value), digits)


def save_run(result, meta: dict, *, results_dir: Path | None = None,
             reports_dir: Path | None = None, plot: bool = True) -> Path:
    """Saves a run: rows in backtests.csv and a details folder. Returns the folder.

    meta: strategy, params, symbol, timeframe, data_source, start, end,
          initial_capital, fee_rate, slippage_rate, train_ratio.
    """
    results_dir = Path(results_dir or RESULTS_DIR)
    reports_dir = Path(reports_dir or REPORTS_DIR)
    _check_header(results_dir / "backtests.csv")  # before creating the folder, to leave no junk
    run_time = datetime.now(UTC)
    run_id = make_run_id(meta["strategy"], meta["symbol"], meta["timeframe"],
                         meta["data_source"], run_time)
    run_dir = reports_dir / run_id
    suffix = 1
    while run_dir.exists():  # two runs within one second
        suffix += 1
        run_dir = reports_dir / f"{run_id}_{suffix}"
    run_id = run_dir.name
    run_dir.mkdir(parents=True)
    commit = git_commit()

    # journal rows
    rows = []
    for segment in SEGMENTS:
        m = result.segments[segment]
        rows.append({
            "run_id": run_id,
            "run_time": run_time.strftime("%Y-%m-%d %H:%M:%S"),
            "git_commit": commit,
            "strategy": meta["strategy"],
            "params": json.dumps(meta["params"], sort_keys=True),
            "symbol": meta["symbol"],
            "timeframe": meta["timeframe"],
            "data_source": meta["data_source"],
            "start": meta["start"] or "",
            "end": meta["end"] or "",
            "segment": segment,
            "seg_start": _fmt_time(m["start"]),
            "seg_end": _fmt_time(m["end"]),
            "candles": m["candles"],
            "initial_capital": meta["initial_capital"],
            "fee_rate": meta["fee_rate"],
            "slippage_rate": meta["slippage_rate"],
            "train_ratio": meta["train_ratio"],
            **{k: _round(m[k]) for k in ("return_pct", "cagr_pct", "buy_hold_pct", "max_dd_pct",
                                         "bh_max_dd_pct", "sharpe", "bh_sharpe",
                                         "win_rate_pct", "exposure_pct")},
            "n_trades": m["n_trades"],
        })
    append_rows(results_dir / "backtests.csv", rows)

    # details
    params = {**meta, "run_id": run_id, "git_commit": commit,
              "split_time": _fmt_time(result.split_time),
              "open_trade": _serializable(result.simulation.open_trade)}
    (run_dir / "params.json").write_text(json.dumps(params, ensure_ascii=False, indent=2),
                                         encoding="utf-8")
    result.simulation.trades.to_csv(run_dir / "trades.csv", index=False)
    pd.DataFrame(result.years).to_csv(run_dir / "years.csv", index=False)
    if plot:
        plot_equity(result, meta, run_dir / "equity.png")
    return run_dir


def _check_header(path: Path) -> None:
    if not path.exists():
        return
    with open(path, encoding="utf-8", newline="") as f:
        header = next(csv.reader(f), None)
    if header != FIELDS:
        raise ValueError(f"Columns of {path} do not match the expected ones. The journal was not changed.")


def append_rows(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new_file = not path.exists()
    _check_header(path)
    with open(path, "a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerows(rows)


def _serializable(trade):
    if trade is None:
        return None
    return {k: (_fmt_time(v) if isinstance(v, pd.Timestamp) else v) for k, v in trade.items()}


def plot_equity(result, meta: dict, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    sim = result.simulation
    fig, ax = plt.subplots(figsize=(12, 6))
    ax.plot(sim.equity.index, sim.equity.to_numpy(), label="Strategy", linewidth=1.2)
    ax.plot(sim.buy_hold.index, sim.buy_hold.to_numpy(), label="Buy & hold",
            linewidth=1.0, alpha=0.7)
    ax.axvline(result.split_time, color="gray", linestyle="--", linewidth=1)
    ax.text(result.split_time, ax.get_ylim()[1], "  test part", va="top", color="gray")
    ax.set_yscale("log")
    ax.set_ylabel(f"Capital, USDT (log scale), start {meta['initial_capital']}")
    ax.set_title(f"{meta['strategy']} {meta.get('label', '')} | {meta['symbol']} "
                 f"{meta['timeframe']} | {meta['data_source']}")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


# ---------- summary ----------

def build_summary(results_dir: Path | None = None) -> str:
    """Markdown table of the latest run of each combination (test part)."""
    results_dir = Path(results_dir or RESULTS_DIR)
    path = results_dir / "backtests.csv"
    if not path.exists():
        return "# Backtest summary\n\nNo runs yet. Run: python -m bot backtest\n"

    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    test = df[df["segment"] == "test"].copy()
    test = test.sort_values("run_time").groupby(
        ["strategy", "params", "symbol", "timeframe", "data_source", "start", "end"],
        as_index=False).last()

    lines = [
        "# Backtest summary",
        "",
        "Generated by `python -m bot report` from `results/backtests.csv` (do not edit by hand).",
        "In a cell: strategy return on the **test part** / buy & hold over the same period,",
        "in parentheses - the strategy's maximum drawdown. The latest run of each combination is used.",
        "",
    ]
    timeframe_order = {"1m": 0, "5m": 1, "15m": 2, "30m": 3, "1h": 4, "2h": 5, "4h": 6,
                       "6h": 7, "12h": 8, "1d": 9, "1w": 10}
    for (source, start, end), group in test.groupby(["data_source", "start", "end"]):
        period = f"from {start or 'start of data'} to {end or 'today'}"
        lines += [f"## Data {source}, {period}", ""]
        columns = sorted({(r.symbol, r.timeframe) for r in group.itertuples()},
                         key=lambda c: (c[0], timeframe_order.get(c[1], 99)))
        header = "| Strategy | Parameters | " + " | ".join(f"{s.split('/')[0]} {t}" for s, t in columns) + " |"
        lines += [header, "|" + "---|" * (len(columns) + 2)]
        for (strategy, params), rows in group.groupby(["strategy", "params"]):
            cells = []
            for symbol, timeframe in columns:
                match = rows[(rows["symbol"] == symbol) & (rows["timeframe"] == timeframe)]
                if match.empty:
                    cells.append("—")
                    continue
                r = match.iloc[0]
                ret, bh, dd = float(r["return_pct"]), float(r["buy_hold_pct"]), float(r["max_dd_pct"])
                mark = "✅" if ret > bh else "❌"
                cells.append(f"{mark} {ret:+.0f}% / {bh:+.0f}% ({dd:.0f}%)")
            short_params = ", ".join(_short_param(k, v) for k, v in json.loads(params).items())
            lines.append(f"| {strategy} | {short_params} | " + " | ".join(cells) + " |")
        lines.append("")
    lines.append("✅ - the strategy beat buy & hold on the test part, ❌ - it did not.")
    return "\n".join(lines) + "\n"


def _short_param(key: str, value) -> str:
    """fast=20; filter - compact: ma_regime(period=200, reference_symbol=BTC/USDT)."""
    if key in ("filter", "sizing") and isinstance(value, dict):
        inner = ", ".join(f"{k}={v}" for k, v in sorted(value.get("params", {}).items()))
        return f"{value.get('name')}({inner})"
    if key == "stress" and isinstance(value, dict):
        return "STRESS(" + ", ".join(f"{k}={v:g}" for k, v in sorted(value.items())) + ")"
    return f"{key}={value}"


def write_summary(results_dir: Path | None = None) -> Path:
    results_dir = Path(results_dir or RESULTS_DIR)
    results_dir.mkdir(parents=True, exist_ok=True)
    path = results_dir / "summary.md"
    path.write_text(build_summary(results_dir), encoding="utf-8")
    return path
