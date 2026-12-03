"""Strategy correlation with the champion and a 50/50 blend (step 5a in docs/testing_flow.md, decision #39).

Question: will the strategy help IN A BLEND with the champion? For that it must both
earn on its own (Sharpe > 0) and err at different moments (low correlation with the champion).

- Everything is computed from DAILY returns of the equity curves (account value at the last candle of the day).
- "Champion" is a bot from runtime.bots (`champion` by default): all its pairs with equal capital shares,
  daily returns of the pairs are averaged (like daily rebalancing; the bot does not
  actually rebalance, this is an approximation).
- The 50/50 blend = the mean of the daily returns of the champion and the strategy.
- Parts: the whole common period and the test part (the last 1 - train_ratio of the common days).
"""

import numpy as np
import pandas as pd

PARTS = ("full", "test")

COMBO_FIELDS = [
    "run_time", "git_commit", "strategy", "params", "symbol", "timeframe", "data_source", "bot",
    "part", "start", "end", "days", "sharpe", "max_dd_pct", "corr", "champ_sharpe",
    "champ_max_dd_pct", "mix_sharpe", "mix_max_dd_pct",
]


def daily_returns(equity: pd.Series) -> pd.Series:
    """Daily returns from the account value at the last candle of each day (UTC)."""
    if len(equity) < 2:
        raise ValueError("combo: the equity curve has fewer than 2 points")
    days = equity.resample("1D").last().dropna()
    return days.pct_change().dropna()


def sharpe(returns: pd.Series) -> float:
    """Annualized Sharpe of daily returns (365 days, no risk-free rate)."""
    if len(returns) < 2:
        return 0.0
    std = returns.std(ddof=1)
    if std == 0 or np.isnan(std):
        return 0.0
    return float(returns.mean() / std * np.sqrt(365))


def max_drawdown_pct(returns: pd.Series) -> float:
    """Maximum drawdown of the curve (1 + r).cumprod() in %, negative or 0."""
    if returns.empty:
        return 0.0
    curve = np.concatenate([[1.0], (1 + returns.to_numpy()).cumprod()])
    peak = np.maximum.accumulate(curve)
    return float((curve / peak - 1).min() * 100)


def average_returns(parts: list[pd.Series]) -> pd.Series:
    """Equal shares: the mean of daily returns over the common days."""
    if not parts:
        raise ValueError("combo: no pairs for the champion")
    frame = pd.concat(parts, axis=1, join="inner")
    if frame.empty:
        raise ValueError("combo: the champion pairs have no common days")
    return frame.mean(axis=1)


def compare(champion: pd.Series, strategy: pd.Series, *, train_ratio: float) -> dict:
    """Metrics of the strategy, the champion and the 50/50 blend over common days: {"full": {...}, "test": {...}}."""
    if not 0 < train_ratio < 1:
        raise ValueError(f"combo: train_ratio must be in (0, 1), got {train_ratio!r}")
    frame = pd.concat({"champ": champion, "strat": strategy}, axis=1, join="inner").dropna()
    if len(frame) < 3:
        raise ValueError("combo: the strategy and the champion have fewer than 3 common days")
    split = min(max(int(len(frame) * train_ratio), 1), len(frame) - 2)
    out = {}
    for part, data in (("full", frame), ("test", frame.iloc[split:])):
        mix = (data["champ"] + data["strat"]) / 2
        corr = data["champ"].corr(data["strat"])
        out[part] = {
            "start": data.index[0], "end": data.index[-1], "days": len(data),
            "sharpe": sharpe(data["strat"]), "max_dd_pct": max_drawdown_pct(data["strat"]),
            "corr": 0.0 if np.isnan(corr) else float(corr),
            "champ_sharpe": sharpe(data["champ"]), "champ_max_dd_pct": max_drawdown_pct(data["champ"]),
            "mix_sharpe": sharpe(mix), "mix_max_dd_pct": max_drawdown_pct(mix),
        }
    return out


def is_candidate(result: dict, *, max_corr: float = 0.3) -> bool:
    """Blend candidate (step 5a): Sharpe > 0 over the whole period, correlation < max_corr over the whole
    period, and the blend beats the champion alone by Sharpe BOTH over the whole period AND on the test part."""
    full, test = result["full"], result["test"]
    return (full["sharpe"] > 0 and full["corr"] < max_corr
            and full["mix_sharpe"] > full["champ_sharpe"]
            and test["mix_sharpe"] > test["champ_sharpe"])


def save_combo(rows: list[dict], *, results_dir=None) -> None:
    """Appends rows to results/combos.csv (the header is checked)."""
    import csv
    from pathlib import Path

    from bot import runs as runs_module

    results_dir = Path(results_dir or runs_module.RESULTS_DIR)
    log = results_dir / "combos.csv"
    if log.exists():
        with open(log, encoding="utf-8", newline="") as f:
            if next(csv.reader(f), None) != COMBO_FIELDS:
                raise ValueError(f"Columns of {log} do not match the expected ones. The journal was not changed.")
    results_dir.mkdir(parents=True, exist_ok=True)
    new_file = not log.exists()
    with open(log, "a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COMBO_FIELDS)
        if new_file:
            writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in COMBO_FIELDS})
