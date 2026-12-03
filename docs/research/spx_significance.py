"""How well is the champion strategy's superiority over buy & hold proven on the S&P 500 (1928–2026):
block bootstrap (blocks of about a quarter, the same days for both) and a breakdown by 20-year periods.
Strategy: ema_cross 20/150 + ma_regime filter MA150 on the S&P itself, 1d candles, fee 0.1% + 0.05%.

Run from the project root (first docs/research/long_history_fetch.py):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/spx_significance.py
Conclusions are in docs/research/long_history.md, section "How well is this proven". The backtest journal is not written.
"""

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot.backtest import run_backtest  # noqa: E402
from bot.data import load_candles  # noqa: E402

warnings.filterwarnings("ignore")
BLOCK, N, SEED = 63, 2000, 42  # ~a quarter of trading days, number of samples, seed


def main() -> None:
    spx = load_candles("yahoo", "SPX/USD", "1d", "1928-01-01", None)
    flt = {"name": "ma_regime", "params": {"period": 150, "reference_symbol": "SPX/USD"}}
    sim = run_backtest(spx, "ema_cross", {"fast": 20, "slow": 150}, timeframe="1d", filter=flt,
                       load_daily=lambda s: load_candles("yahoo", s, "1d"), initial_capital=1000,
                       fee_rate=0.001, slippage_rate=0.0005, train_ratio=0.7).simulation
    rs = sim.equity.pct_change().dropna().to_numpy()
    rb = spx["close"].pct_change().reindex(sim.equity.index).dropna().to_numpy()
    n = min(len(rs), len(rb))
    rs, rb = rs[-n:], rb[-n:]
    ppy = n / ((spx.index[-1] - spx.index[0]).days / 365.25)

    def stats(a):
        curve = np.cumprod(1 + a)
        return (a.mean() / a.std() * np.sqrt(ppy),
                (curve[-1] ** (1 / (len(a) / ppy)) - 1) * 100,
                (curve / np.maximum.accumulate(curve) - 1).min() * 100)

    s, b = stats(rs), stats(rb)
    print(f"Actual 1928–2026: strategy Sharpe {s[0]:.2f}, annual {s[1]:+.1f}%, drawdown {s[2]:.0f}% | "
          f"B&H Sharpe {b[0]:.2f}, annual {b[1]:+.1f}%, drawdown {b[2]:.0f}%")
    print(f"correlation of daily returns of strategy and B&H: {np.corrcoef(rs, rb)[0, 1]:+.2f}")

    rng = np.random.default_rng(SEED)
    diffs = []
    for _ in range(N):
        idx = np.concatenate([np.arange(st, st + BLOCK)
                              for st in rng.integers(0, n - BLOCK, n // BLOCK + 1)])[:n]
        sa, sb = stats(rs[idx]), stats(rb[idx])  # the same blocks for both
        diffs.append([sa[i] - sb[i] for i in range(3)])
    diffs = np.array(diffs)
    for i, name in enumerate(("Sharpe strategy − B&H", "annual return, pp",
                              "drawdown, pp (plus = smaller)")):
        d = diffs[:, i]
        print(f"{name:32} median {np.median(d):+.2f}  [5% … 95%: {np.percentile(d, 5):+.2f} … "
              f"{np.percentile(d, 95):+.2f}]  share \"strategy better\": {(d > 0).mean():.0%}")

    eq = pd.Series(np.cumprod(1 + rs), index=sim.equity.index[-n:])
    bh = pd.Series(np.cumprod(1 + rb), index=eq.index)
    print("\nBy 20-year periods (Sharpe, annual, drawdown: strategy / B&H):")
    for a in range(1928, 2027, 20):
        e1, b1 = eq.loc[str(a):str(a + 19)], bh.loc[str(a):str(a + 19)]
        if len(e1) < 500:
            continue
        x, y = stats(e1.pct_change().dropna().to_numpy()), stats(b1.pct_change().dropna().to_numpy())
        print(f"  {a}–{min(a + 19, 2026)}: Sharpe {x[0]:.2f} / {y[0]:.2f}, annual {x[1]:+.1f}% / {y[1]:+.1f}%, "
              f"drawdown {x[2]:.0f}% / {y[2]:.0f}%")


if __name__ == "__main__":
    main()
