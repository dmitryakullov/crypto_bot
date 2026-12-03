"""Transferring champion parameters between coins: we fit ema_cross + ma_regime on coin X
(grid ema_cross_ma200, 36 variants, best Sharpe over the whole history of X, 4h) and test on BTC and ETH.

Run from the project root (candles needed: python -m bot download and download --validation):
    .\\.venv\\Scripts\\python.exe -X utf8 docs/research/param_transfer.py
Conclusions are in docs/research/param_transfer.md. The backtest journal is not written.
"""

import sys
import warnings
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot.backtest import run_backtest  # noqa: E402
from bot.config import load_config, strategy_id  # noqa: E402
from bot.data import load_candles  # noqa: E402
from bot.walkforward import expand_grid  # noqa: E402

warnings.filterwarnings("ignore")
TF = "4h"
SOURCE = "binance"
# champion parameters (decision #22) — for comparison
CHAMPION = {"BTC/USDT": "fast=20 slow=150 filter.period=150 filter.reference_symbol=BTC/USDT",
            "ETH/USDT": "fast=10 slow=150 filter.period=200 filter.reference_symbol=BTC/USDT"}


def short(key: str) -> str:
    return key.replace(" filter.reference_symbol=BTC/USDT", "").replace("filter.period", "MA")


def main() -> None:
    cfg = load_config(ROOT / "configs" / "default.json")
    bt = cfg["backtest"]
    kw = dict(initial_capital=bt["initial_capital"], fee_rate=bt["fee_rate"],
              slippage_rate=bt["slippage_rate"], train_ratio=bt["train_ratio"])
    base = next(s for s in cfg["strategies"] if strategy_id(s) == "ema_cross_ma200")
    combos = expand_grid(base["params"], base["filter"], base["grid"])
    keys = [c.key() for c in combos]
    daily = {}

    def load_daily(sym):
        if sym not in daily:
            daily[sym] = load_candles(SOURCE, sym, "1d")
        return daily[sym]

    coins = ["BTC/USDT", "ETH/USDT"] + cfg["validation_symbols"]
    res = {}
    for coin in coins:
        candles = load_candles(SOURCE, coin, TF, cfg["history"]["start"], None)
        res[coin] = [run_backtest(candles, "ema_cross", c.params, timeframe=TF, filter=c.filter,
                                  load_daily=load_daily, **kw).segments for c in combos]

    def metric(coin, part, name):
        return np.array([seg[part][name] for seg in res[coin]])

    best = {coin: int(np.argmax(metric(coin, "full", "sharpe"))) for coin in coins}

    for target in ("BTC/USDT", "ETH/USDT"):
        t = target.split("/")[0]
        full_sh, test_sh = metric(target, "full", "sharpe"), metric(target, "test", "sharpe")
        full_dd = metric(target, "full", "max_dd_pct")
        seg0 = res[target][0]
        ci = keys.index(CHAMPION[target])
        print(f"\n===== Test on {t} {TF} (fitted on another coin) =====")
        print(f"  B&H {t}: full Sh {seg0['full']['bh_sharpe']:.2f} DD {seg0['full']['bh_max_dd_pct']:.0f}%; "
              f"test Sh {seg0['test']['bh_sharpe']:.2f}")
        print(f"  all 36 variants: full Sh median {np.median(full_sh):.2f} "
              f"[{full_sh.min():.2f} … {full_sh.max():.2f}], test median {np.median(test_sh):.2f}")
        print(f"  champion: full Sh {full_sh[ci]:.2f} DD {full_dd[ci]:.0f}%, test Sh {test_sh[ci]:.2f}")
        print(f"  {'fit on':10}{'variant chosen':28}{'full Sh':>8}{'DD':>7}{'test Sh':>11}{'rank/36':>8}")
        picked_full, picked_test = [], []
        for src in coins:
            if src == target:
                continue
            b = best[src]
            rank = int((full_sh > full_sh[b]).sum()) + 1
            picked_full.append(full_sh[b])
            picked_test.append(test_sh[b])
            print(f"  {src.split('/')[0]:10}{short(keys[b]):28}{full_sh[b]:>8.2f}{full_dd[b]:>6.0f}%"
                  f"{test_sh[b]:>11.2f}{rank:>8}")
        pf, pt = np.array(picked_full), np.array(picked_test)
        print(f"  TOTAL: full Sh median {np.median(pf):.2f} (better than the grid median in "
              f"{np.mean(pf > np.median(full_sh)):.0%} of cases), test median {np.median(pt):.2f}")

    print("\nWhich variant each coin chose (best Sharpe on its own history):")
    for key, n in Counter(short(keys[best[c]]) for c in coins).most_common():
        print(f"  {n:>2} × {key}")


if __name__ == "__main__":
    main()
